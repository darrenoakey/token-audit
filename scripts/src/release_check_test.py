import subprocess
from pathlib import Path

import pytest

import release_check as release

ROOT = Path(__file__).resolve().parents[1]
LIVE_SKIM_TESTS = ["src/live_skim_deadline_test.py", "src/live_skim_process_test.py", "src/live_skim_test.py"]


@pytest.mark.parametrize(
    ("paths", "expected"),
    [
        ({"SKILL.md"}, ([], [])),
        ({"SKILL.md", "scripts/src/live_skim.py"}, (["src/live_skim.py"], LIVE_SKIM_TESTS)),
        ({"scripts/live-skim"}, ([], LIVE_SKIM_TESTS)),
        ({"scripts/source-skim"}, (["source-skim"], ["src/source_skim_test.py"])),
        ({"scripts/src/source_skim.py"}, (["src/source_skim.py"], ["src/source_skim_test.py"])),
        ({"scripts/run"}, (["run"], ["src/audit_test.py"])),
        (
            {"scripts/src/audit_api.py"},
            (
                ["src/audit_api.py"],
                [
                    "src/audit_analysis_test.py",
                    "src/audit_api_test.py",
                    "src/audit_test.py",
                    "src/audit_window_test.py",
                ],
            ),
        ),
        ({"scripts/src/audit_window_test.py"}, (["src/audit_window_test.py"], ["src/audit_window_test.py"])),
        ({"scripts/src/live_skim.py", "run"}, None),
        ({"scripts/src/release_check.py"}, None),
        ({"scripts/src/live_skim.py", "scripts/pyproject.toml"}, None),
        ({"scripts/src/new input.py"}, None),
        (None, None),
    ],
)
def test_selects_by_runtime_inputs_and_falls_back_for_shared_or_unknown_changes(paths, expected):
    assert release.check_targets(ROOT, paths) == expected


def test_unclassified_test_file_forces_default_discovery(tmp_path):
    for test in release.INPUTS.keys() | {"src/new_test.py"}:
        path = tmp_path / test
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    assert release.check_targets(tmp_path, {"SKILL.md"}) is None


def test_batches_keep_complete_discovery_and_do_not_duplicate_selected_tests():
    assert release.test_batches(ROOT, None) == [
        ["src/audit_test.py"],
        ["src/live_skim_test.py"],
        ["src/live_skim_deadline_test.py"],
        ["src/live_skim_process_test.py"],
        [f"--ignore={path}" for path in release.ISOLATED],
    ]
    assert release.test_batches(ROOT, ["src/live_skim_test.py", "src/audit_window_test.py"]) == [
        ["src/live_skim_test.py"],
        ["src/audit_window_test.py"],
    ]
    assert release.test_batches(ROOT, []) == []


def test_detached_check_uses_whole_last_green_diff_and_never_a_dirty_or_diverged_tree(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    def commit(message):
        git("add", "-A")
        git("commit", "-qm", message)
        return git("rev-parse", "HEAD")

    git("init", "-q")
    git("config", "user.name", "Release Check Test")
    git("config", "user.email", "test@localhost")
    (tmp_path / "old\npath").touch()
    base = commit("released")
    (tmp_path / "old\npath").rename(tmp_path / "new path")
    intermediate = commit("not yet released")
    (tmp_path / "more").touch()
    head = commit("candidate")
    git("update-ref", release.LAST_GREEN, base)
    assert release.changed_paths(tmp_path) is None  # Attached: manual check.
    git("checkout", "-q", "--detach", head)
    assert release.changed_paths(tmp_path) == {"old\npath", "new path", "more"}
    (tmp_path / "more").write_text("dirty")
    assert release.changed_paths(tmp_path) is None
    git("reset", "--hard", head)
    git("update-ref", release.LAST_GREEN, head)
    assert release.changed_paths(tmp_path) is None  # Empty diff.
    git("checkout", "-q", "--detach", intermediate)
    assert release.changed_paths(tmp_path) is None  # Stale/non-ancestor base.
    git("update-ref", "-d", release.LAST_GREEN)
    assert release.changed_paths(tmp_path) is None
