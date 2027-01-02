"""Select validation from the diff against the last successfully released tree."""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAST_GREEN = "refs/greenline/last-green"
DOCS = {"README.md", "SKILL.md", "banner.jpg", "scripts/README.md"}
# Explicit runtime inputs per pytest file, including indirect imports and CLI wrappers.
# New/unclassified inputs or collected test files fall back to the complete check.
LIVE_SKIM = {"src/live_skim.py", "live-skim", "src/live_skim_fixture.py"}
INPUTS = {
    "src/audit_analysis_test.py": {"src/audit_analysis.py", "src/audit_api.py"},
    "src/audit_api_test.py": {"src/audit_api.py"},
    "src/audit_test.py": {"src/audit.py", "src/audit_analysis.py", "src/audit_api.py", "run", "audit-conversations.sh"},
    "src/audit_window_test.py": {"src/audit_api.py"},
    "src/live_skim_test.py": LIVE_SKIM,
    "src/live_skim_deadline_test.py": LIVE_SKIM,
    "src/live_skim_process_test.py": LIVE_SKIM,
    "src/md_context_test.py": set(),
    "src/release_check_test.py": set(),
    "src/source_skim_test.py": {"src/source_skim.py", "source-skim"},
}
# These independent, I/O-heavy suites must not wait for one another. The remainder
# still uses default pytest discovery in a complete check, including new suites.
ISOLATED = (
    "src/audit_test.py",
    "src/live_skim_test.py",
    "src/live_skim_deadline_test.py",
    "src/live_skim_process_test.py",
)


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)


def changed_paths(root):
    # Greenline checks a committed, detached tree for submit and adopt. An
    # ordinary branch/local check is complete; so is one without a usable base.
    if git(root, "symbolic-ref", "-q", "HEAD").returncode != 1:
        return None
    if git(root, "diff", "--quiet", "HEAD", "--").returncode:
        return None
    if git(root, "merge-base", "--is-ancestor", LAST_GREEN, "HEAD").returncode:
        return None
    diff = git(root, "diff", "--name-only", "--no-renames", "-z", LAST_GREEN, "HEAD", "--")
    if diff.returncode or not diff.stdout:
        return None
    return set(os.fsdecode(diff.stdout[:-1]).split("\0"))


def check_targets(root, paths):
    discovered = {path.relative_to(root).as_posix() for path in (root / "src").rglob("*_test.py")}
    if paths is None or discovered != INPUTS.keys():
        return None
    sources = {path.removeprefix("scripts/") for path in paths - DOCS if path.startswith("scripts/")}
    if len(sources) != len(paths - DOCS):
        return None
    known = INPUTS.keys() | set().union(*INPUTS.values())
    if sources - known or any(not (root / path).is_file() for path in sources):
        return None
    lint = sorted(path for path in sources if path.endswith(".py") or path in {"run", "source-skim"})
    tests = sorted(test for test, inputs in INPUTS.items() if sources & (inputs | {test}))
    return lint, tests


def test_batches(root, tests):
    isolated = [path for path in ISOLATED if (root / path).is_file() and (tests is None or path in tests)]
    if tests is None:
        remainder = [f"--ignore={path}" for path in isolated]
    else:
        remainder = [path for path in tests if path not in isolated]
    batches = [[path] for path in isolated]
    if tests is None or remainder:
        batches.append(remainder)
    return batches


def check():
    targets = check_targets(ROOT, changed_paths(ROOT.parent))
    lint, tests = targets if targets is not None else (["src", "run", "source-skim"], None)
    scope = (
        "complete" if tests is None else ", ".join(tests) or "docs/assets only (deploy still checks the installed CLIs)"
    )
    print(f"Release validation: {scope}", flush=True)
    if lint:
        for operation in (("check",), ("format", "--check")):
            result = subprocess.run([sys.executable, "-m", "ruff", *operation, *lint], cwd=ROOT, check=False)
            if result.returncode:
                return result.returncode

    def run(batch):
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--durations=5", *batch],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        return batch, result

    batches = test_batches(ROOT, tests)
    with ThreadPoolExecutor(max_workers=len(ISOLATED) + 1) as pool:
        status = 0
        for batch, result in pool.map(run, batches):
            print(f"pytest {' '.join(batch) or '(default discovery)'}:", flush=True)
            sys.stdout.buffer.write(result.stdout)
            sys.stdout.buffer.flush()
            status = status or result.returncode
        return status
