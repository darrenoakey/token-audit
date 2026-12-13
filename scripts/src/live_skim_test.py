import json
import shutil
import subprocess
from pathlib import Path

from live_skim import component_build, platform_key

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
