import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.i01_delta

ROOT = Path(__file__).resolve().parents[2]
LOCK_FILES = ("requirements.txt", "requirements-dev.txt")


@pytest.mark.parametrize("filename", LOCK_FILES)
def test_all_lock_entries_have_versions_and_hashes_I01_T70(filename):
    lines = (ROOT / "backend" / filename).read_text().splitlines()
    blocks = "\n".join(line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#"))
    entries = blocks.replace("\\\n", " ").splitlines()
    assert entries
    for entry in entries:
        assert re.fullmatch(
            r"[\w.-]+(?:\[[\w.,-]+\])?==[\w.+!-]+(?:\s+--hash=sha256:[0-9a-f]{64})+",
            entry,
        ), entry


def test_env_example_secret_field_is_blank_I01_T75():
    lines = (ROOT / ".env.example").read_text().splitlines()
    assert [line for line in lines if line.startswith("APP_SECRET_KEY=")] == ["APP_SECRET_KEY="]


@pytest.mark.parametrize("filename", LOCK_FILES)
def test_clean_reinstall_with_hashes_I01_T72(filename, tmp_path):
    env_path = tmp_path / "environment"
    subprocess.run([sys.executable, "-m", "venv", env_path], check=True, timeout=30)
    python = env_path / "bin/python"
    result = subprocess.run(
        [python, "-m", "pip", "--disable-pip-version-check", "install", "--require-hashes",
         "--no-cache-dir", "--retries", "0", "-r", ROOT / "backend" / filename],
        capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr


def test_audit_locked_dependencies_I01_T70(tmp_path):
    audit = os.environ.get("LLMP3_PIP_AUDIT") or shutil.which("pip-audit")
    if not audit:
        pytest.skip("pip-audit is unavailable")
    result = subprocess.run(
        [audit, "--requirement", ROOT / "backend/requirements-dev.txt", "--require-hashes",
         "--no-deps", "--format", "json", "--progress-spinner", "off", "--cache-dir", tmp_path],
        capture_output=True, text=True, timeout=120,
    )
    if not result.stdout:
        pytest.fail(f"pip-audit could not produce a result: {result.stderr}")
    dependencies = json.loads(result.stdout)["dependencies"]
    assert dependencies
    assert all("skip_reason" not in dependency for dependency in dependencies), dependencies
    findings = [(dependency["name"], dependency["version"], vulnerability["id"], vulnerability["fix_versions"])
                for dependency in dependencies for vulnerability in dependency["vulns"]]
    assert result.returncode == 0 and not findings, findings
