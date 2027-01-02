"""Find declaration locations and optionally read an exact function in one bounded response."""

import argparse
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path

MAX_SOURCE = 8 * 1024 * 1024
MAX_OUTPUT = 4000
MAX_ROW = 240
BODY_BUDGET = 1700


def backend(*args: str) -> subprocess.CompletedProcess[str]:
    # Same deployed daz entry point as live-skim. The older ~/bin/file-skim
    # does not offer exact bodies, and the agent's PATH shim is transient.
    daz = Path.home() / "daz-agentic/current/daz/bin/daz"
    return subprocess.run(
        [str(daz), "file-skim", *args], capture_output=True, text=True, encoding="utf-8", timeout=15, check=False
    )


def outline(file: str) -> list[tuple[int, str]]:
    result = backend("--outline", "--max-chars", "0", "--max-line-chars", str(MAX_SOURCE), "--", file)
    no_match = f"NO_MATCH {file}: no outline declarations\n"
    if result.returncode == 1 and (result.stdout, result.stderr) in ((no_match, ""), ("", no_match)):
        return []
    header, _, rows = result.stdout.partition("\n")
    count = re.fullmatch(r"=== " + re.escape(file) + r" OUTLINE (?:1-\d+ of )?(\d+) (?:of |in )(\d+) lines ===", header)
    if result.returncode or result.stderr or not count:
        raise ValueError(f"file-skim did not return a complete outline: {detail(result)}")
    found = []
    for row in rows.rstrip("\n").split("\n"):
        match = re.fullmatch(r" *([0-9]+)\t(.*)", row)
        if not match:
            raise ValueError("file-skim outline row could not be read; no partial match count returned")
        number = int(match[1])
        if not (0 < number <= int(count[2])) or (found and number <= found[-1][0]):
            raise ValueError("file-skim outline locations are inconsistent")
        found.append((number, match[2]))
    if len(found) != int(count[1]):
        raise ValueError("file-skim outline was incomplete; no partial match count returned")
    return found


def detail(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stderr.strip() or result.stdout.strip() or f"exit {result.returncode}").split("\n", 1)[0][:240]


def source_stamp(path: Path) -> tuple[int, ...]:
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SOURCE:
        raise ValueError("expected a regular source file of at most 8 MiB")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def report(args: argparse.Namespace) -> tuple[int, str]:
    if args.offset < 0 or len(args.pattern) > 512 or len(args.file) > 512 or len(args.read or "") > 128:
        raise ValueError("expected a nonnegative offset, file and regex up to 512 characters, and selector up to 128")
    if not args.pattern or any(ord(c) < 32 for c in args.file + args.pattern + (args.read or "")):
        raise ValueError("expected a nonempty regex and no literal control characters in arguments")
    path = Path(args.file)
    stamp = source_stamp(path)
    query = re.compile(args.pattern)
    rows = outline(args.file)
    matches = [(n, text) for n, text in rows if query.search(text)]
    if source_stamp(path) != stamp:
        raise ValueError("source changed while reading the outline")
    if not matches:
        return 1, f"NO_MATCH {args.file}: no outline declaration matches {args.pattern!r}\n"
    if args.offset >= len(matches):
        raise ValueError(f"offset {args.offset} is outside {len(matches)} matching declarations")

    def next_page(offset: int) -> str:
        cmd = [str(Path(sys.argv[0]).resolve()), "--offset", str(offset)]
        # The exact body is already in this response. Paging only the outline
        # avoids paying for the same source a second time.
        return f"[Next declaration page: {shlex.join([*cmd, '--', args.pattern, args.file])}]\n"

    start = args.offset
    prefix = f"=== {args.file}: {len(matches)} of {len(rows)} outline declarations match {args.pattern!r} ===\n"
    body = ""
    if args.read:
        result = backend("--function", args.read, "--max-chars", str(BODY_BUDGET), "--", args.file)
        if result.returncode or result.stderr or not result.stdout:
            raise ValueError(f"exact body unavailable for {args.read!r}: {detail(result)}")
        if source_stamp(path) != stamp:
            raise ValueError("source changed between outline and body retrieval")
        body = "\n" + result.stdout

    def locations(end: int) -> str:
        return f"Showing {start + 1}-{end}; line numbers are source locations.\n"

    limit = MAX_OUTPUT - len(prefix) - len(body)
    shown = []
    used = 0
    best = start
    tail = ""
    for index in range(start, len(matches)):
        n, text = matches[index]
        clipped = f"{text[:MAX_ROW]} [long line; drill at {n}]" if len(text) > MAX_ROW else text
        row = f"{n:>6}\t{clipped}\n"
        used += len(row)
        end = index + 1
        if used + len(locations(end)) > limit:
            break
        shown.append(row)
        continuation = next_page(end) if end < len(matches) else ""
        if used + len(locations(end)) + len(continuation) <= limit:
            best, tail = end, continuation
    if best == start:
        raise ValueError(
            "body or command metadata leaves no room for a declaration page; shorten the path or regex, "
            "or omit --read and use the installed daz file-skim --function separately"
        )
    return 0, prefix + locations(best) + "".join(shown[: best - start]) + tail + body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "pattern", metavar="REGEX", help="Python regex matched against file-skim's lexical declaration rows"
    )
    parser.add_argument("file", metavar="FILE", help="one source file; only declaration rows are searched")
    parser.add_argument("--offset", type=int, default=0, help="zero-based offset into matching declarations")
    parser.add_argument(
        "--read",
        metavar="NAME",
        help="also retrieve one exact Go or JavaScript function via the installed daz file-skim",
    )
    try:
        status, text = report(parser.parse_args())
    except (OSError, subprocess.TimeoutExpired, ValueError, re.error) as error:
        print(f"source-skim: {str(error)[:400]}", file=sys.stderr)
        return 2
    print(text, end="")
    return status
