#!/usr/bin/env python3
"""Verify a daz change from pull request to serving release in one bounded report.

Exit 0: LIVE or INSTALLED. Exit 1: NOT VERIFIED (a check failed or evidence contradicts). Exit 2: PENDING (the
change is still moving through checks, merge, publish or install), which is what `sleep --watch` should poll.
Poll with --verdict, and use the same command with --deadline 16 instead as the peek that shows the causes.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import select
import shlex
import signal
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEFAULT_COMPONENTS = ("agentd3", "praxis", "nanny")
DEFAULT_REPO = "darrenoakey/daz-agentic"
SHA = re.compile(r"[0-9a-f]{40}")
CHECK_PASSED = {"SUCCESS", "NEUTRAL", "SKIPPED"}
MAX_CHECK_ROWS = 8
MAX_FILE_NAMES = 8
# The daemon kills a sleep watch or peek after 20 s (nativetools.WatchTimeout), which would lose the verdict.
# The other 4 s are for starting Python, which took over 1 s on a busy host, and for ending the worker.
WATCH_DEADLINE = 16
# Without --deadline: above the sum of every command limit, so it only ends a check that is truly stuck.
REPORT_DEADLINE = 120
# Evidence commands stop this long before the check itself is killed, so the report can still name them.
REPORT_MARGIN = 1
CI_SKIM = Path.home() / "bin" / "gh-ci-skim"


def brief(value, limit=140):
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[:limit] + "…"


def command_json(command, timeout):
    """Keep structured output even when a command uses nonzero to report a negative verdict."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return None, f"no answer within {timeout:.0f} s"
    except OSError as exc:
        return None, brief(exc)
    try:
        value = json.loads(result.stdout)
    except ValueError:
        value = None
    detail = brief(result.stderr) or f"exit {result.returncode}, no valid JSON"
    return value, detail if result.returncode or value is None else ""


class Commands:
    """Runs evidence commands side by side, each within its own limit and all before `end` (monotonic time)."""

    def __init__(self, end):
        self.end = end
        self.pool = ThreadPoolExecutor(max_workers=8)

    def run(self, command, timeout):
        timeout = min(timeout, self.end - time.monotonic())
        if timeout <= 0:
            return None, "not run: the deadline had passed"
        return command_json(command, timeout)

    def start(self, command, timeout):
        return self.pool.submit(self.run, command, timeout)


def kill_group(group):
    try:
        os.killpg(group, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass  # nothing left in it but, at most, the exited worker (macOS answers EPERM for that)


def run_check(check, output, end):
    """Send what `check` finds to the supervisor, then wait to be killed; never returns.

    The commands may have left children. The supervisor could be killed before it cleans up, so this process, whose
    lifeline watcher is then the only one left to kill the group, must not exit first, however the check ends.
    """

    def send(kind, value):
        with open(output, "w", closefd=False) as pipe:
            pipe.write(json.dumps([kind, value]) + "\n")

    try:
        check(lambda report: send("report", report), end)
        send("end", "")
    except BaseException as exc:  # noqa: BLE001 - reported to the caller as a failed check
        send("end", f"the check crashed: {type(exc).__name__}: {brief(exc)}")
    finally:
        while True:
            signal.pause()


def reports_from(check, seconds):
    """Run `check(send, end)` in its own process group; return (last report it sent, why it is incomplete or "").

    A blocked file read cannot be interrupted from inside its process, and killing a command leaves that command's
    children, so the whole check is a group that this process kills on every way out. If this process is itself
    killed, as the daemon does to a cancelled watch, the lifeline pipe closes and the worker kills the group; the
    worker therefore never exits by itself.
    Only a descendant that moves itself to another process group escapes; none of the evidence commands do.
    """
    deadline = time.monotonic() + seconds
    lifeline, alive = os.pipe()
    results, output = os.pipe()
    worker = os.fork()
    if worker == 0:
        try:
            os.setpgid(0, 0)
            os.close(alive)
            os.close(results)
            # Hold none of the caller's streams: a worker that cannot die must not keep the watch's output open.
            null = os.open(os.devnull, os.O_RDWR)
            for stream in (0, 1, 2):
                os.dup2(null, stream)
            threading.Thread(target=lambda: (os.read(lifeline, 1), kill_group(0)), daemon=True).start()
            run_check(check, output, deadline - REPORT_MARGIN)
        finally:
            os._exit(1)  # only reached when the setup failed, before any command was started
    os.close(lifeline)
    os.close(output)
    received, reason = b"", f"the check was stopped at its {seconds:g} s deadline"
    try:
        while (left := deadline - time.monotonic()) > 0:
            if not select.select([results], [], [], left)[0]:
                break
            chunk = os.read(results, 65536)
            if not chunk:
                reason = "the check ended without a result"
                break
            received += chunk
            if received.endswith(b"\n") and json.loads(received.splitlines()[-1])[0] == "end":
                reason = json.loads(received.splitlines()[-1])[1]
                break
    finally:
        # The worker is not reaped yet, so its group id cannot have been reused.
        kill_group(worker)
        for _ in range(20):  # a process stuck in the kernel must not hold this one
            if os.waitpid(worker, os.WNOHANG)[0]:
                break
            time.sleep(0.025)
    messages = [json.loads(line) for line in received.splitlines(keepends=True) if line.endswith(b"\n")]
    return next((value for kind, value in reversed(messages) if kind == "report"), None), reason


def check_rows(rollup):
    """Latest result per workflow check from a `gh pr view` statusCheckRollup, as bounded plain rows."""
    latest = {}
    for item in rollup if isinstance(rollup, list) else []:
        if not isinstance(item, dict):
            continue
        name = brief(item.get("name") or item.get("context"), 60)
        key = (str(item.get("workflowName") or ""), name)
        stamp = str(item.get("startedAt") or "")
        if key not in latest or stamp >= latest[key][0]:
            latest[key] = (stamp, item)
    rows = []
    for (workflow, name), (_, item) in sorted(latest.items()):
        if "status" in item:
            done = str(item.get("status")).upper() == "COMPLETED"
            detail = str(item.get("conclusion") if done else item.get("status")).lower()
            state = (
                ("passed" if str(item.get("conclusion")).upper() in CHECK_PASSED else "failed") if done else "running"
            )
        else:
            detail = str(item.get("state")).lower()
            state = {"SUCCESS": "passed", "FAILURE": "failed", "ERROR": "failed"}.get(
                str(item.get("state")).upper(), "running"
            )
        run = re.search(r"/actions/runs/(\d+)", str(item.get("detailsUrl") or item.get("targetUrl") or ""))
        label = f"{workflow} / {name}" if workflow and workflow != name else name
        rows.append(
            {"name": brief(label, 90), "state": state, "detail": brief(detail, 24), "run": run and run.group(1)}
        )
    return rows


def tested_head_rows(call, pull, issues):
    """Checks for a merged PR whose final head ran none: CI rebased and pushed it before merging.

    gh-ci-skim owns which runs count; an unreadable or check-less answer is an issue, never a silent pass.
    """
    data, error = call.result()
    checks = data.get("checks") if isinstance(data, dict) else None
    if error and not checks:
        issues.append(f"PR {pull} checks unverified: {error}")
        return []
    if not checks:
        issues.append(f"PR {pull} has no check run on its head or any earlier pushed head")
        return []
    states = {"success": "passed", "failure": "failed", "pending": "running"}
    return [
        {
            "name": brief(check["workflow"], 90),
            "state": states.get(check["verdict"], "failed"),
            "detail": brief(f"{check['conclusion']} on {check['sha'][:7]}", 24),
            "run": str(check["run"]),
        }
        for check in checks
    ]


def lifecycle(state, checks):
    """Return (issues, pending) for a pull request in `state` with its latest `checks`."""
    failed = [row for row in checks if row["state"] == "failed"]
    running = [row for row in checks if row["state"] == "running"]
    issues = [f"check failed: {row['name']} ({row['detail']})" for row in failed]
    pending = []
    if state == "OPEN":
        if running:
            pending.append(f"checks running: {len(running)} of {len(checks)} not finished")
        elif not failed:
            pending.append(
                "PR open; all checks passed, merge not done" if checks else "PR open; no checks reported yet"
            )
    elif state == "MERGED":
        if running:
            pending.append(
                f"merged; {len(running)} of {len(checks)} workflow checks still running (publish not finished)"
            )
    else:
        issues.append(f"PR is {state or 'in an unknown state'} and not merged")
    return issues, pending


def manifest_snapshot(root):
    target = (root / "current").readlink()
    expected = root / "generations"
    generation = (root / "current").resolve(strict=True)
    if generation.parent != expected or not generation.name.isdecimal():
        raise ValueError(f"current does not point to an installed generation: {target}")
    raw = (root / "manifest.json").read_bytes()
    data = json.loads(raw)
    if raw != (generation / "manifest.json").read_bytes():
        raise ValueError("root manifest and current generation manifest disagree")
    if (
        not isinstance(data, dict)
        or type(data.get("version")) is not int
        or generation.name != str(data["version"])
        or not SHA.fullmatch(str(data.get("commit")))
        or not isinstance(data.get("components"), dict)
    ):
        raise ValueError("manifest does not identify the current generation, commit and components")
    return data, target, raw


def ancestry_calls(commands, repo, sha, installed_commit):
    """Start asking GitHub whether `sha` is in main and in the installed release."""
    calls = {}
    for label, target in (("main", "main"), ("installed_release", installed_commit)):
        endpoint = f"repos/{repo}/compare/{sha}...{target}?per_page=1"
        row = {"target": target, "drill": shlex.join(["gh", "api", endpoint, "--jq", ".status"])}
        query = ["gh", "api", endpoint, "--jq", "{status, merge_base_commit}"]
        calls[label] = (row, None if sha == target else commands.start(query, 10))
    return calls


def change_evidence(commands, repo, pull, sha, installed_commit, issues, pending):
    change, ancestry = {}, None
    if pull:
        command = [
            "gh",
            "pr",
            "view",
            str(pull),
            "-R",
            repo,
            "--json",
            "state,baseRefName,mergeCommit,statusCheckRollup,files,additions,deletions",
        ]
        data, error = commands.run(command, 10)
        row = {"number": pull, "drill": f"gh-ci-skim -R {repo} pr {pull}"}
        change["pr"] = row
        if error or not isinstance(data, dict):
            issues.append(f"PR {pull} unverified: {error or 'unexpected response'}")
        else:
            row["state"] = brief(data.get("state"), 24)
            row["checks"] = check_rows(data.get("statusCheckRollup"))
            merge = data.get("mergeCommit")
            revision = merge.get("oid") if isinstance(merge, dict) else None
            if row["state"] == "MERGED" and not row["checks"]:
                call = commands.start([str(CI_SKIM), "-R", repo, "pr", str(pull), "--json"], 30)
                on_main = data.get("baseRefName") == "main" and SHA.fullmatch(str(revision))
                if sha or on_main:  # that call is the slow one, so do not wait for it first
                    ancestry = ancestry_calls(commands, repo, sha or revision, installed_commit)
                row["checks"] = tested_head_rows(call, pull, issues)
            files = [item.get("path") for item in data.get("files") or [] if isinstance(item, dict)]
            row["diff"] = {
                "files": len(files),
                "additions": data.get("additions"),
                "deletions": data.get("deletions"),
                "paths": files[:MAX_FILE_NAMES],
            }
            found, waiting = lifecycle(row["state"], row["checks"])
            issues.extend(found)
            pending.extend(waiting)
            if row["state"] != "MERGED" or data.get("baseRefName") != "main" or not SHA.fullmatch(str(revision)):
                if row["state"] == "MERGED":
                    issues.append(f"PR {pull} does not have a verified merge commit on main (state {row['state']})")
            else:
                row["merge_commit"] = revision
                if sha and sha != revision:
                    issues.append(f"requested SHA differs from PR {pull}'s merge commit")
                sha = sha or revision
    if not sha:
        return change
    change["sha"] = sha
    for label, (row, call) in (ancestry or ancestry_calls(commands, repo, sha, installed_commit)).items():
        change[label] = row
        if call is None:
            row["ancestor"] = True
            continue
        data, error = call.result()
        base = data.get("merge_base_commit") if isinstance(data, dict) else None
        if error or not isinstance(base, dict) or not SHA.fullmatch(str(base.get("sha"))):
            issues.append(f"{label} ancestry unverified: {error or 'unexpected compare response'}")
            continue
        row["ancestor"] = base["sha"] == sha and data.get("status") in ("ahead", "identical")
        if not row["ancestor"]:
            if (
                label == "installed_release"
                and change.get("main", {}).get("ancestor")
                and change.get("pr", {}).get("state") == "MERGED"
            ):
                pending.append("merged on main; the installed release does not contain it yet")
            else:
                issues.append(f"change is not in {label}")
    return change


def platform_key():
    machine = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64"}.get(platform.machine(), platform.machine())
    return f"{platform.system().lower()}-{machine}"


def component_build(component, key):
    """The build identity of the binary this release installs on platform `key`.

    A release carries an unchanged component forward, so its source_sha moves
    with the release while the binary, and the build it serves, stays older.
    """
    try:
        build = component["platforms"][key]["record"]["build_sha"]
    except (KeyError, TypeError):
        return None
    return build if isinstance(build, str) and re.fullmatch(r"[0-9a-f]{7,40}", build) else None


def health_command(root):
    return [str(root / "current/daz/bin/daz"), "dazup", "health", "--root", str(root), "--json"]


def health_evidence(root, call, builds, version, issues):
    command = health_command(root)
    data, error = call.result()
    health = {"drill": shlex.join(command), "components": {}}
    if not isinstance(data, list):
        issues.append(f"dazup health unverified: {error or 'unexpected response'}")
        return health
    rows = {}
    for row in data:
        if not isinstance(row, dict) or not isinstance(row.get("component"), str) or row["component"] in rows:
            issues.append("dazup health returned invalid or duplicate component rows")
            return health
        rows[row["component"]] = row
    health["other_failures"] = sum(
        row.get("declared") is True and row.get("ok") is not True and row.get("disabled") is not True
        for name, row in rows.items()
        if name not in builds
    )
    if error:
        health["command_note"] = error
        if not health["other_failures"]:
            issues.append(f"dazup health exited unsuccessfully: {error}")
    for name, expected_sha in builds.items():
        row = rows.get(name, {})
        build = row.get("build_sha")
        # dazup validates readiness and its installed-config build identity; also bind
        # the answer to this manifest snapshot (some builds advertise a short SHA).
        healthy = (
            row.get("declared") is True
            and row.get("disabled") is not True
            and row.get("ok") is True
            and row.get("version") == version
            and isinstance(build, str)
            and re.fullmatch(r"[0-9a-f]{7,40}", build)
            and expected_sha is not None
            and (build.startswith(expected_sha) or expected_sha.startswith(build))
        )
        evidence = {
            "ok": bool(healthy),
            "address": brief(row.get("healthz")),
            "version": row.get("version") if type(row.get("version")) is int else None,
            "build_sha": brief(build, 40),
        }
        if not healthy:
            detail = row.get("problems")
            reason = row.get("inactive_reason") or (detail[0] if isinstance(detail, list) and detail else None)
            evidence["reason"] = brief(reason) or "missing health evidence or version/build does not match the manifest"
            issues.append(f"{name} serving unverified: {evidence['reason']}")
        health["components"][name] = evidence
    return health


def shared_paths(paths):
    """Name files once: the directory every listed path shares is stated a single time."""
    common = os.path.commonpath([os.path.dirname(path) for path in paths]) if len(paths) > 1 else ""
    if not common:
        return f": {', '.join(paths)}"
    return f" under {common}/: {', '.join(path[len(common) + 1 :] for path in paths)}"


def render(report):
    release = report.get("release")
    if release:
        print(f"release: v{release['version']} {release['commit'][:12]} ({release['generation']})")
    change = report.get("change", {})
    if "pr" in change:
        row = change["pr"]
        print(
            f"PR #{row['number']}: {row.get('state') or 'unknown'} {row.get('merge_commit', '')[:12]} ({row['drill']})"
        )
    diff = change.get("pr", {}).get("diff")
    if diff and diff["files"]:
        more = diff["files"] - len(diff["paths"])
        suffix = (
            f", +{more} more (gh pr diff {change['pr']['number']} -R {report['repo']} --name-only)" if more > 0 else ""
        )
        head = f"  files {diff['files']} +{diff['additions']} -{diff['deletions']}"
        print(f"{head}{shared_paths(diff['paths'])}{suffix}")
    checks = change.get("pr", {}).get("checks", [])
    for row in checks[:MAX_CHECK_ROWS]:
        line = f"  check {row['name']}: {row['state']} ({row['detail']})"
        if row["state"] == "failed" and row["run"]:
            line += f" drill: gh-ci-skim -R {report['repo']} run {row['run']}"
        print(line)
    if len(checks) > MAX_CHECK_ROWS:
        print(
            f"  ... {len(checks) - MAX_CHECK_ROWS} more checks (drill: gh-ci-skim -R {report['repo']} pr {change['pr']['number']})"
        )
    for label in ("main", "installed_release"):
        if label in change:
            row = change[label]
            verdict = {True: "yes", False: "no", None: "unknown"}[row.get("ancestor")]
            print(f"{change['sha'][:12]} in {label}: {verdict} (drill: {row['drill']})")
    health = report.get("health", {})
    for name, sha in report.get("installed", {}).items():
        row = health.get("components", {}).get(name)
        line = f"{name}: installed {sha[:12] if sha else '?'}"
        build = report.get("builds", {}).get(name)
        if sha and build and not sha.startswith(build):
            line += f" (binary built at {build[:12]})"
        if row:
            line += f"; serving {'ok' if row['ok'] else 'unverified'} v{row['version']} {row['build_sha'][:12]} {row['address']}"
        print(line)
    if health:
        count = health.get("other_failures", 0)
        suffix = f"; {count} unhealthy outside requested scope" if count else ""
        print(f"health drill: {health['drill']}{suffix}")
    for issue in report["issues"] + report["pending"]:
        print(f"- {issue}")
    print(report["verdict"])


def gather(args, names, send, end):
    """Collect all evidence into one report, sending it as it grows; `end` bounds the evidence commands."""
    commands = Commands(end)
    root = args.root.expanduser().resolve()
    report = {"repo": args.repo, "issues": [], "pending": []}
    send(report)
    issues, pending = report["issues"], report["pending"]
    try:
        manifest, target, raw = manifest_snapshot(root)
    except (OSError, ValueError) as exc:
        issues.append(f"cannot verify installation: {brief(exc)}")
    else:
        report["release"] = {
            "version": manifest["version"],
            "commit": manifest["commit"],
            "generation": brief(target),
        }
        installed, builds = {}, {}
        for name in names:
            component = manifest["components"].get(name)
            source = component.get("source_sha") if isinstance(component, dict) else None
            installed[name] = source if SHA.fullmatch(str(source)) else None
            if installed[name] is None:
                issues.append(f"{name} has no source identity in the installed manifest")
                continue
            builds[name] = component_build(component, platform_key())
            if builds[name] is None:
                issues.append(f"{name} has no {platform_key()} build identity in the installed manifest")
        report["installed"] = installed
        report["builds"] = builds
        health = None if args.no_probe else commands.start(health_command(root), 30)
        change_issues = []
        if args.pr or args.sha:
            report["change"] = change_evidence(
                commands, args.repo, args.pr, args.sha, manifest["commit"], change_issues, pending
            )
        if health:
            report["health"] = health_evidence(root, health, builds, manifest["version"], issues)
        issues.extend(change_issues)
        send(report)  # keeps what was found if the last look at the files blocks
        try:
            _, after_target, after_raw = manifest_snapshot(root)
            if (target, raw) != (after_target, after_raw):
                issues.append("installation changed during this check; repeat after it settles")
        except (OSError, ValueError) as exc:
            issues.append(f"installation changed or became unreadable: {brief(exc)}")
    send(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--component", action="append", help="repeat for each component; default agentd3, praxis, nanny"
    )
    parser.add_argument("--pr", type=int, help="require this PR's merge commit on main and in the installed release")
    parser.add_argument(
        "--sha", type=str.lower, help="require this full commit SHA on main and in the installed release"
    )
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub repository (default: %(default)s)")
    parser.add_argument("--root", type=Path, default=Path.home() / "daz-agentic")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="print the same bounded evidence as JSON")
    output.add_argument(
        "--verdict",
        action="store_true",
        help="print only LIVE, INSTALLED, PENDING or NOT VERIFIED, for a watch; run without it to see the causes",
    )
    parser.add_argument(
        "--deadline",
        type=float,
        metavar="SECONDS",
        help=f"stop the check after this time; evidence still missing then is NOT VERIFIED (--verdict: {WATCH_DEADLINE})",
    )
    parser.add_argument("--no-probe", action="store_true", help="only prove installation, not serving")
    args = parser.parse_args()
    names = tuple(dict.fromkeys(args.component or DEFAULT_COMPONENTS))
    if len(names) > 8 or any(not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", name) for name in names):
        parser.error("use at most eight valid component names")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,99}/[a-zA-Z0-9_.-]{1,99}", args.repo):
        parser.error("--repo must be OWNER/REPO")
    if (args.sha and not SHA.fullmatch(args.sha)) or (args.pr is not None and args.pr <= 0):
        parser.error("use a full commit SHA and a positive PR number")
    if args.deadline is not None and not 2 <= args.deadline <= (WATCH_DEADLINE if args.verdict else 300):
        parser.error(f"--deadline must be from 2 to 300 seconds, at most {WATCH_DEADLINE} with --verdict")
    seconds = args.deadline or (WATCH_DEADLINE if args.verdict else REPORT_DEADLINE)
    report, incomplete = reports_from(lambda send, end: gather(args, names, send, end), seconds)
    report = report or {"repo": args.repo, "issues": [], "pending": []}
    issues, pending = report["issues"], report["pending"]
    if incomplete:
        issues.append(
            f"evidence incomplete: {incomplete}"
            + ("" if "release" in report else f"; the installed release under {args.root} was not read")
        )
    if issues:
        report["verdict"] = "NOT VERIFIED: see evidence above"
    elif pending:
        report["verdict"] = "PENDING: not live yet; repeat this command through the sleep tool's watch"
    elif args.no_probe:
        report["verdict"] = "INSTALLED: serving not checked"
    else:
        report["verdict"] = "LIVE: requested components serve the installed release"
    if args.verdict:
        print(report["verdict"].partition(":")[0])
    elif args.json:
        print(json.dumps(report, separators=(",", ":")))
    else:
        render(report)
    return 1 if issues else 2 if pending else 0


if __name__ == "__main__":
    raise SystemExit(main())
