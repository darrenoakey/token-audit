import errno
import os
import signal
import subprocess
import sys
import time

import pytest

from live_skim import WATCH_DEADLINE
from live_skim_fixture import SCRIPT, WATCH_SLACK, run, scratch_root


def fifo_instead_of(path):
    path.unlink()
    os.mkfifo(path)


def gone(pid):
    """Whether process `pid` ends within two seconds."""
    for _ in range(40):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    os.kill(pid, signal.SIGKILL)
    return False


# A health command whose child outlives it, as a gh started by gh-ci-skim would.
LEAVES_A_CHILD = 'sleep 60 &\necho $! > "{root}/child"\n'


def test_a_blocked_manifest_read_is_stopped_at_the_deadline(tmp_path):
    scratch_root(tmp_path, "echo '[]'")
    fifo_instead_of(tmp_path / "manifest.json")
    started = time.monotonic()
    verdict = run("--root", str(tmp_path), "--no-probe", "--deadline", "2", "--verdict")
    assert time.monotonic() - started < 2 + WATCH_SLACK
    assert (verdict.returncode, verdict.stdout, verdict.stderr) == (1, "NOT VERIFIED\n", "")
    report = run("--root", str(tmp_path), "--no-probe", "--deadline", "2")
    assert report.returncode == 1 and "evidence incomplete: the check was stopped at its 2 s deadline" in report.stdout
    assert f"the installed release under {tmp_path} was not read" in report.stdout


def test_failures_already_found_survive_a_read_that_blocks_later(tmp_path):
    # The health command replaces the manifest, so only the second look at the installation blocks.
    scratch_root(tmp_path, 'rm "{root}/manifest.json"; mkfifo "{root}/manifest.json"; echo \'[]\'')
    result = run("--root", str(tmp_path), "--component", "agentd3", "--deadline", "4")
    assert result.returncode == 1
    assert "agentd3 serving unverified" in result.stdout and "evidence incomplete" in result.stdout


@pytest.mark.parametrize("ending", ["wait", "echo '[]'"])
def test_no_command_descendant_outlives_the_check(tmp_path, ending):
    scratch_root(tmp_path, LEAVES_A_CHILD + ending)
    result = run("--root", str(tmp_path), "--component", "agentd3", "--deadline", "3", "--verdict")
    assert (result.returncode, result.stdout) == (1, "NOT VERIFIED\n")
    assert gone(int((tmp_path / "child").read_text()))


@pytest.mark.parametrize("block_manifest", [False, True])
def test_killing_the_watch_as_the_daemon_does_ends_every_descendant(tmp_path, block_manifest):
    scratch_root(tmp_path, LEAVES_A_CHILD + "wait")
    if block_manifest:
        fifo_instead_of(tmp_path / "manifest.json")
    command = [str(SCRIPT), "--root", str(tmp_path), "--component", "agentd3", "--verdict"]
    watch = subprocess.Popen(command, stdout=subprocess.PIPE, text=True, start_new_session=True)
    manifest_writer = None
    child_file = tmp_path / "child"
    try:
        # A FIFO reader or the health child's PID proves the worker reached the
        # blocked operation. A fixed sleep races interpreter startup on a busy host.
        until = time.monotonic() + WATCH_DEADLINE
        while time.monotonic() < until and watch.poll() is None:
            if block_manifest:
                try:
                    manifest_writer = os.open(tmp_path / "manifest.json", os.O_WRONLY | os.O_NONBLOCK)
                except OSError as error:
                    if error.errno != errno.ENXIO:
                        raise
                else:
                    break
            elif child_file.exists() and child_file.read_text().strip():
                break
            time.sleep(0.025)
        else:
            pytest.fail("watch did not reach the blocked operation")
        children = subprocess.check_output(["pgrep", "-P", str(watch.pid)], text=True)
        pids = [int(pid) for pid in children.split()]
        if not block_manifest:
            pids.append(int(child_file.read_text()))
    finally:
        if watch.poll() is None:
            os.killpg(watch.pid, signal.SIGKILL)
        if manifest_writer is not None:
            os.close(manifest_writer)
        assert watch.communicate(timeout=2)[0] == ""
    survivors = [pid for pid in pids if not gone(pid)]
    assert pids and not survivors


# A check that starts a child, waits for the gate and then crashes, run by the real supervisor.
CRASHING_CHECK = """
import subprocess, sys
from pathlib import Path
from live_skim import reports_from
root = Path(sys.argv[1])
def check(send, end):
    child = subprocess.Popen(["sleep", "60"])
    (root / "child").write_text(str(child.pid))
    (root / "gate").read_text()
    raise RuntimeError("broken check")
print(reports_from(check, 16))
"""


@pytest.mark.parametrize("ending", ["finished", "crashed"])
def test_a_watch_killed_after_the_check_ended_but_before_cleanup_leaves_no_descendant(tmp_path, ending):
    # Stopping the supervisor holds it just before it cleans up, while the worker runs to its end.
    lines = ["sleep 60 >/dev/null 2>&1 &", 'echo $! > "{root}/child"', 'read go < "{root}/gate"', "echo '[]'"]
    scratch_root(tmp_path, "\n".join(lines))
    os.mkfifo(tmp_path / "gate")
    command = [str(SCRIPT), "--root", str(tmp_path), "--component", "agentd3", "--verdict"]
    if ending == "crashed":
        command = [sys.executable, "-B", "-c", CRASHING_CHECK, str(tmp_path)]
    env = os.environ | {"PYTHONPATH": str(SCRIPT.parent / "src")}
    watch = subprocess.Popen(command, stdout=subprocess.PIPE, text=True, start_new_session=True, env=env)
    child_file = tmp_path / "child"
    for _ in range(200):
        if child_file.exists() and child_file.read_text().strip():
            break
        time.sleep(0.05)
    child = int(child_file.read_text())
    worker = subprocess.run(["pgrep", "-P", str(watch.pid)], capture_output=True, text=True, check=True).stdout.strip()
    os.kill(watch.pid, signal.SIGSTOP)
    with (tmp_path / "gate").open("w") as opened:
        opened.write("go\n")
    # Long enough for the worker to reach its end; one that exits there has abandoned the child.
    state = ""
    until = time.monotonic() + 3
    while time.monotonic() < until:
        state = subprocess.run(["ps", "-o", "state=", "-p", worker], capture_output=True, text=True, check=False).stdout
        if state.startswith("Z"):
            break
        time.sleep(0.05)
    os.killpg(watch.pid, signal.SIGKILL)
    watch.communicate(timeout=2)
    survivors = [pid for pid in (child, int(worker)) if not gone(pid)]
    assert not survivors, f"worker state {state!r}"
