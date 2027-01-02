"""Exercise the installed launcher against real files and the actual file-skim binary."""

import re
import shlex
import subprocess
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "source-skim"


def run(*args, cwd=None):
    return subprocess.run([str(CLI), *args], cwd=cwd, capture_output=True, text=True, timeout=20, check=False)


def test_outline_finds_late_javascript_and_reads_one_exact_body(tmp_path):
    path = tmp_path / "large file.js"
    path.write_text(
        "".join(f"function early{i}() {{ return 'exclude me'; }}\n" for i in range(400))
        + "async function pickOwner() {\n  return 8129;\n}\n"
        + "function pickCache() {\n  return 761;\n}\n"
    )
    found = run("--read", "pickOwner", "--", "^.*function pick", path.name, cwd=tmp_path)
    assert found.returncode == 0, found.stderr
    assert "2 of 402 outline declarations" in found.stdout
    assert "401\tasync function pickOwner()" in found.stdout
    assert "404\tfunction pickCache()" in found.stdout
    assert "return 8129;" in found.stdout
    assert "return 761;" not in found.stdout and "exclude me" not in found.stdout
    assert len(found.stdout) <= 4000 and not found.stderr


def test_page_command_preserves_quoted_regex_and_path_with_no_skipped_lines(tmp_path):
    path = tmp_path / "-name with 'spaces'.go"
    path.write_text("package main\n" + "".join(f'func pick{i}() {{ println("\'") }}\n' for i in range(180)))
    query = r"^func pick.*'"
    args = [str(CLI), "--", query, path.name]
    lines = []
    while args:
        page = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True, timeout=20, check=False)
        assert page.returncode == 0, page.stderr
        assert "180 of 180 outline declarations" in page.stdout
        assert len(page.stdout) <= 4000
        lines.extend(int(match) for match in re.findall(r"^ *([0-9]+)\tfunc pick", page.stdout, re.MULTILINE))
        command = re.search(r"^\[Next declaration page: (.*)\]$", page.stdout, re.MULTILINE)
        args = shlex.split(command[1]) if command else []
        if args:
            assert args[-2:] == [query, path.name]
        assert len(lines) <= 180
    assert lines == list(range(2, 182))


def test_invalid_requests_are_not_empty_success(tmp_path):
    path = tmp_path / "sample.go"
    path.write_text("package sample\n\nfunc present() {}\n")
    missing = run("unknown", str(path))
    assert missing.returncode == 1 and "NO_MATCH" in missing.stdout and not missing.stderr
    for args, error in (
        (("--offset", "1", "present", str(path)), "outside 1"),
        (("[", str(path)), "unterminated"),
        (("present", str(tmp_path / "missing.go")), "No such file"),
        (("--read", "missing", "present", str(path)), "exact body unavailable"),
        (("present", str(tmp_path)), "regular source file"),
    ):
        failed = run(*args)
        assert failed.returncode == 2 and not failed.stdout and error in failed.stderr


def test_no_declarations_are_a_clean_no_match(tmp_path):
    path = tmp_path / "empty.go"
    path.write_text("package sample\n\n// No declarations.\n")
    absent = run("anything", str(path))
    assert absent.returncode == 1 and "no outline declaration matches" in absent.stdout and not absent.stderr


def test_truncated_body_preserves_native_omission_evidence(tmp_path):
    path = tmp_path / "large.go"
    path.write_text(
        "package main\n\nfunc big() {\n" + "\n".join(f'println("line {i:03}")' for i in range(300)) + "\n}\n"
    )
    limited = run("--read", "big", "func big", str(path))
    assert limited.returncode == 0, limited.stderr
    assert "OMITTED" in limited.stdout
    assert "drill:" in limited.stdout and str(path) in limited.stdout
    assert 'println("line 299")' not in limited.stdout
    assert len(limited.stdout) <= 4000
