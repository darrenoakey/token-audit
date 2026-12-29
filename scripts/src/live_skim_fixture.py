import json
import shutil
import subprocess
from pathlib import Path

from live_skim import WATCH_DEADLINE

SCRIPT = Path(__file__).resolve().parents[1] / "live-skim"
MERGED_PR = "2164"
LIVE_ROOT = Path.home() / "daz-agentic"
# What the daemon's 20 s watch limit leaves for interpreter startup and worker cleanup.
WATCH_SLACK = 20 - WATCH_DEADLINE


def run(*arguments, env=None):
    return subprocess.run(
        [str(SCRIPT), *arguments], cwd=SCRIPT.parent, capture_output=True, text=True, check=False, env=env
    )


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
