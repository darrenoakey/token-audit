import json
import shutil
import subprocess
from pathlib import Path

from live_skim import check_rows, component_build, lifecycle, platform_key, shared_paths

SCRIPT = Path(__file__).resolve().parents[1] / "live-skim"
LIVE_ROOT = Path.home() / "daz-agentic"
MERGED_PR = "2164"
MERGE_SHA = "136b280163e7988f8614f04861fb8db2bda3a6c1"


def run(*arguments):
    return subprocess.run([str(SCRIPT), *arguments], cwd=SCRIPT.parent, capture_output=True, text=True, check=False)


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
