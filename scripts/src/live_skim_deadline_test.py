import json
import os
import time

import pytest

from live_skim import WATCH_DEADLINE
from live_skim_fixture import LIVE_ROOT, MERGED_PR, WATCH_SLACK, executable, run, scratch_root, write_journal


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
