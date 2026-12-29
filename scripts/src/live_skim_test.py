import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from live_skim import WATCH_DEADLINE, check_rows, component_build, lifecycle, platform_key, shared_paths

SCRIPT = Path(__file__).resolve().parents[1] / "live-skim"
LIVE_ROOT = Path.home() / "daz-agentic"
MERGED_PR = "2164"
# What the daemon's 20 s watch limit leaves for starting Python and ending the worker.
WATCH_SLACK = 20 - WATCH_DEADLINE
MERGE_SHA = "136b280163e7988f8614f04861fb8db2bda3a6c1"


def run(*arguments, env=None):
    return subprocess.run(
        [str(SCRIPT), *arguments], cwd=SCRIPT.parent, capture_output=True, text=True, check=False, env=env
    )


def test_live_merged_change_has_bounded_evidence_and_serves_the_installed_release():
    result = run("--pr", MERGED_PR, "--component", "agentd3", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(result.stdout) < 4000
    evidence = json.loads(result.stdout)
    assert evidence["verdict"].startswith("LIVE:")
    assert evidence["change"]["pr"]["merge_commit"] == MERGE_SHA
    assert evidence["change"]["main"]["ancestor"] is True
    assert evidence["change"]["installed_release"]["ancestor"] is True
    agentd3 = evidence["health"]["components"]["agentd3"]
    assert agentd3["ok"] is True
    assert agentd3["version"] == evidence["release"]["version"]
    assert agentd3["build_sha"].startswith(evidence["builds"]["agentd3"])
    manifest = json.loads((LIVE_ROOT / "manifest.json").read_text())
    record = manifest["components"]["agentd3"]["platforms"][platform_key()]["record"]
    assert evidence["builds"]["agentd3"] == record["build_sha"]


def test_carried_forward_component_expects_its_binary_build_not_the_release_source():
    component = {"source_sha": "b" * 40, "platforms": {"darwin-arm64": {"record": {"build_sha": "3" * 7}}}}
    assert component_build(component, "darwin-arm64") == "3" * 7
    assert component_build(component, "linux-amd64") is None
    assert component_build({"source_sha": "b" * 40}, "darwin-arm64") is None


def test_install_only_does_not_claim_serving():
    result = run("--no-probe")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "INSTALLED: serving not checked" in result.stdout
    assert "LIVE:" not in result.stdout


def test_unknown_revision_is_not_reported_live():
    result = run("--sha", "0" * 40, "--no-probe", "--json")
    evidence = json.loads(result.stdout)
    assert result.returncode == 1
    assert evidence["verdict"].startswith("NOT VERIFIED:")
    assert evidence["change"]["main"].get("ancestor") is not True
    assert evidence["change"]["installed_release"].get("ancestor") is not True
    assert evidence["issues"]


def test_different_manifest_snapshot_fails_closed(tmp_path):
    current = (LIVE_ROOT / "current").resolve()
    generation = tmp_path / "generations" / current.name
    generation.mkdir(parents=True)
    shutil.copyfile(current / "manifest.json", generation / "manifest.json")
    (tmp_path / "current").symlink_to(generation)
    (tmp_path / "manifest.json").write_bytes((generation / "manifest.json").read_bytes() + b"\n")
    result = run("--root", str(tmp_path), "--no-probe")
    assert result.returncode == 1
    assert "root manifest and current generation manifest disagree" in result.stdout
    assert "INSTALLED:" not in result.stdout


def test_missing_component_is_explicit_failure():
    result = run("--component", "not-an-installed-component", "--no-probe")
    assert result.returncode == 1
    assert "not-an-installed-component has no source identity" in result.stdout


def test_invalid_commit_is_usage_error():
    result = run("--sha", "main")
    assert result.returncode == 2
    assert "full commit SHA" in result.stderr


def run_check(name, workflow, status, conclusion, started, run="49688647580"):
    return {
        "__typename": "CheckRun",
        "name": name,
        "workflowName": workflow,
        "status": status,
        "conclusion": conclusion,
        "startedAt": started,
        "detailsUrl": f"https://github.com/darrenoakey/daz-agentic/actions/runs/{run}/job/1",
    }


def test_running_checks_make_an_open_pr_pending_not_failed():
    rows = check_rows(
        [
            run_check(
                "build, test, merge, publish", "build-test-merge-publish", "IN_PROGRESS", "", "2026-12-16T01:00:03Z"
            ),
            run_check("public build and test", "public-pr-build", "COMPLETED", "SUCCESS", "2026-12-16T01:00:04Z", "2"),
        ]
    )
    assert [row["state"] for row in rows] == ["running", "passed"]
    issues, pending = lifecycle("OPEN", rows)
    assert issues == [] and pending == ["checks running: 1 of 2 not finished"]


def test_failed_check_is_an_issue_with_its_run_id_and_wins_over_pending():
    rows = check_rows([run_check("tests", "ci", "COMPLETED", "FAILURE", "2026-12-16T01:00:03Z", "77")])
    assert rows == [{"name": "ci / tests", "state": "failed", "detail": "failure", "run": "77"}]
    issues, pending = lifecycle("OPEN", rows)
    assert issues == ["check failed: ci / tests (failure)"] and pending == []


def test_rerun_replaces_the_earlier_failed_attempt_of_the_same_check():
    rows = check_rows(
        [
            run_check("tests", "ci", "COMPLETED", "FAILURE", "2026-12-16T01:00:03Z", "1"),
            run_check("tests", "ci", "COMPLETED", "SUCCESS", "2026-12-16T01:30:00Z", "2"),
        ]
    )
    assert [(row["state"], row["run"]) for row in rows] == [("passed", "2")]


def test_status_contexts_and_empty_rollups_are_not_reported_passed():
    rows = check_rows([{"__typename": "StatusContext", "context": "legacy", "state": "PENDING", "targetUrl": ""}])
    assert [row["state"] for row in rows] == ["running"]
    assert lifecycle("OPEN", [])[1] == ["PR open; no checks reported yet"]
    assert lifecycle("OPEN", check_rows(None))[0] == []


def test_merged_pr_with_publish_still_running_is_pending_and_closed_pr_fails():
    running = check_rows([run_check("publish", "bmp", "QUEUED", "", "2026-12-16T01:00:03Z")])
    assert lifecycle("MERGED", running)[1] == ["merged; 1 of 1 workflow checks still running (publish not finished)"]
    assert lifecycle("CLOSED", [])[0] == ["PR is CLOSED and not merged"]


def test_live_merged_pr_reports_its_passed_checks():
    result = run("--pr", MERGED_PR, "--component", "agentd3", "--json")
    checks = json.loads(result.stdout)["change"]["pr"]["checks"]
    assert checks and all(row["state"] == "passed" for row in checks), result.stdout
    assert len(result.stdout) < 4000


def test_live_closed_unmerged_pr_is_not_verified_and_names_the_state():
    result = run("--pr", "2203", "--no-probe")
    assert result.returncode == 1
    assert "PR is CLOSED and not merged" in result.stdout
    assert "NOT VERIFIED:" in result.stdout


def test_merged_pr_whose_rebased_head_ran_no_jobs_reports_the_checks_that_did_run():
    # CI rebased PR 2298 from d34a2fb and pushed the tested candidate: GitHub lists no check on the final head.
    result = run("--pr", "2298", "--no-probe", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    pr = json.loads(result.stdout)["change"]["pr"]
    assert [(row["name"], row["state"], row["detail"]) for row in pr["checks"]] == [
        ("build-test-merge-publish", "passed", "success on d34a2fb"),
        ("public-pr-build", "passed", "success on d34a2fb"),
    ]
    assert pr["diff"]["files"] == 6 and pr["diff"]["additions"] == 46 and pr["diff"]["deletions"] == 60


def test_changed_files_name_their_shared_directory_once():
    assert shared_paths(["a/b/c.go", "a/b/d/e.go"]) == " under a/b/: c.go, d/e.go"
    assert shared_paths(["a.go", "b/c.go"]) == ": a.go, b/c.go"
    assert shared_paths(["a/b.go"]) == ": a/b.go"


def scratch_root(tmp_path, health):
    """The two newest real releases, the older one committed, whose health command is the shell text `health`."""
    built = (path.parent.name for path in (LIVE_ROOT / "generations").glob("*/manifest.json"))
    before, after = sorted(filter(str.isdecimal, built), key=int)[-2:]
    for name in (before, after):
        (tmp_path / "generations" / name).mkdir(parents=True)
        source = LIVE_ROOT / "generations" / name / "manifest.json"
        shutil.copyfile(source, tmp_path / "generations" / name / "manifest.json")
    (tmp_path / "current").symlink_to(f"generations/{before}")
    shutil.copyfile(tmp_path / "generations" / before / "manifest.json", tmp_path / "manifest.json")
    executable(tmp_path / "generations" / before / "daz" / "bin" / "daz", health.format(root=tmp_path, after=after))
    return before, after


def executable(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{text}\n")
    path.chmod(0o755)


def write_journal(root, before, after, **changes):
    record = {"from_version": int(before), "to_version": int(after), "step": "activated"} | changes
    (root / "state").mkdir(exist_ok=True)
    (root / "state" / "journal.json").write_text(json.dumps(record))


def test_verdict_prints_only_the_verdict_with_the_report_exit_code():
    live = run("--pr", MERGED_PR, "--component", "agentd3", "--verdict")
    assert (live.returncode, live.stdout, live.stderr) == (0, "LIVE\n", "")
    installed = run("--no-probe", "--verdict")
    assert (installed.returncode, installed.stdout) == (0, "INSTALLED\n")
    failed = run("--component", "not-an-installed-component", "--no-probe", "--verdict")
    assert (failed.returncode, failed.stdout) == (1, "NOT VERIFIED\n")


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"step": []},
        {"step": {}},
        {"reverting": 0, "failure": []},
        {"to_generation": {"version": 999, "manifest_sha256": "0" * 64, "source": "0" * 40, "physical_dir": "999"}},
    ],
)
def test_a_manifest_mismatch_is_not_verified_whatever_the_install_journal_says(tmp_path, changes):
    before, after = scratch_root(tmp_path, "echo '[]'")
    (tmp_path / "current").unlink()
    (tmp_path / "current").symlink_to(f"generations/{after}")
    write_journal(tmp_path, before, after, **changes)
    verdict = run("--root", str(tmp_path), "--no-probe", "--verdict")
    assert (verdict.returncode, verdict.stdout, verdict.stderr) == (1, "NOT VERIFIED\n", "")
    report = run("--root", str(tmp_path), "--no-probe")
    assert report.returncode == 1 and "root manifest and current generation manifest disagree" in report.stdout


def test_a_health_failure_stays_a_failure_when_the_install_switches_during_the_check(tmp_path):
    # The health command switches `current` as dazup does, then is the real health check of this scratch root.
    switch = 'ln -sfn generations/{after} "{root}/current"\n'
    before, after = scratch_root(tmp_path, f'{switch}exec "{LIVE_ROOT}/current/daz/bin/daz" "$@"')
    write_journal(tmp_path, before, after)
    result = run("--root", str(tmp_path), "--component", "agentd3", "--json")
    evidence = json.loads(result.stdout)
    assert result.returncode == 1 and evidence["verdict"].startswith("NOT VERIFIED:")
    assert evidence["pending"] == []
    assert any("agentd3 serving unverified" in issue or "dazup health" in issue for issue in evidence["issues"])
    assert any("installation changed or became unreadable" in issue for issue in evidence["issues"])


def test_verdict_answers_before_the_watch_limit_when_every_command_hangs(tmp_path):
    scratch_root(tmp_path, "sleep 60")
    executable(tmp_path / "bin" / "gh", "sleep 60")
    env = os.environ | {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}
    started = time.monotonic()
    result = run("--root", str(tmp_path), "--component", "agentd3", "--pr", MERGED_PR, "--verdict", env=env)
    assert time.monotonic() - started < WATCH_DEADLINE + WATCH_SLACK
    assert (result.returncode, result.stdout) == (1, "NOT VERIFIED\n")


def test_deadline_report_keeps_a_real_failure_beside_the_command_that_ran_out_of_time(tmp_path):
    scratch_root(tmp_path, "sleep 60")
    started = time.monotonic()
    result = run("--root", str(tmp_path), "--component", "agentd3", "--pr", "2203", "--deadline", "8")
    assert time.monotonic() - started < 8 + WATCH_SLACK
    assert result.returncode == 1
    assert "PR is CLOSED and not merged" in result.stdout
    assert "dazup health unverified: no answer within 7 s" in result.stdout


def test_commands_after_the_deadline_are_named_as_not_run(tmp_path):
    scratch_root(tmp_path, "echo '[]'")
    executable(tmp_path / "bin" / "gh", "sleep 60")
    env = os.environ | {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}
    result = run("--root", str(tmp_path), "--no-probe", "--pr", "2203", "--sha", "a" * 40, "--deadline", "2", env=env)
    assert result.returncode == 1
    assert "PR 2203 unverified: no answer within 1 s" in result.stdout
    assert "main ancestry unverified: not run: the deadline had passed" in result.stdout


def test_deadline_and_output_options_are_validated():
    for arguments in (
        ("--verdict", "--json"),
        ("--deadline", "0"),
        ("--deadline", "nan"),
        ("--verdict", "--deadline", "17"),
    ):
        assert run(*arguments).returncode == 2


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
    time.sleep(2)
    children = subprocess.run(["pgrep", "-P", str(watch.pid)], capture_output=True, text=True, check=True).stdout
    pids = [int(pid) for pid in children.split()]
    if not block_manifest:
        pids.append(int((tmp_path / "child").read_text()))
    os.killpg(watch.pid, signal.SIGKILL)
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
    for _ in range(60):
        state = subprocess.run(["ps", "-o", "state=", "-p", worker], capture_output=True, text=True, check=False).stdout
        if state.startswith("Z"):
            break
        time.sleep(0.05)
    os.killpg(watch.pid, signal.SIGKILL)
    watch.communicate(timeout=2)
    survivors = [pid for pid in (child, int(worker)) if not gone(pid)]
    assert not survivors, f"worker state {state!r}"
