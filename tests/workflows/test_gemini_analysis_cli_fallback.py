"""Gemini runner task-completion analysis: Codex first, then the Claude subscription CLI."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/reusable-gemini-run.yml"


def _selection_script() -> tuple[str, dict]:
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = [step for job in doc["jobs"].values() for step in job.get("steps", [])]
    step = next(s for s in steps if s.get("id") == "llm_analysis")
    run = step["run"]
    assert run.count("SESSION_LOG=") == 1
    # Everything before the session log is the CLI choice; the rest needs a real PR.
    return run.split("SESSION_LOG=", 1)[0], step["env"]


def _fake(bin_dir: Path, name: str, body: str = "exit 0") -> None:
    path = bin_dir / name
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def _run(tmp_path: Path, *, codex: bool, auth: bool, token: str, claude: bool, npm_ok: bool):
    script, env_decl = _selection_script()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("mkdir", "cat"):
        os.symlink(shutil.which(tool), bin_dir / tool)
    if codex:
        _fake(bin_dir, "codex")
    if claude:
        _fake(bin_dir, "claude")
    prefix_bin = tmp_path / "runner" / "agent-cli" / "claude-analysis" / "bin"
    install = f'mkdir -p "{prefix_bin}" && printf "#!/bin/sh\\nexit 0\\n" > "{prefix_bin}/claude" && chmod 755 "{prefix_bin}/claude"'
    _fake(bin_dir, "npm", install if npm_ok else "exit 1")
    _fake(bin_dir, "chmod", f'exec {shutil.which("chmod")} "$@"')
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    if auth:
        (home / ".codex" / "auth.json").write_text('{"tokens": {}}')
    output = tmp_path / "out"
    output.write_text("")
    env = {
        "PATH": str(bin_dir),
        "HOME": str(home),
        "RUNNER_TEMP": str(tmp_path / "runner"),
        "GITHUB_OUTPUT": str(output),
        "WORKFLOWS_ANALYSIS_CLI": env_decl["WORKFLOWS_ANALYSIS_CLI"],
        "CLAUDE_CLI_VERSION": str(env_decl["CLAUDE_CLI_VERSION"]),
        "CLAUDE_CODE_OAUTH_TOKEN": token,
    }
    script += '\nprintf "chosen=%s\\n" "$WORKFLOWS_ANALYSIS_CLI"\n'
    result = subprocess.run(
        [shutil.which("bash"), "-c", script],
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    return result, output.read_text()


def test_codex_stays_first_when_it_is_signed_in(tmp_path):
    result, out = _run(tmp_path, codex=True, auth=True, token="t", claude=True, npm_ok=True)
    assert result.returncode == 0, result.stderr
    assert "chosen=codex" in result.stdout
    assert "llm-analysis-run=false" not in out


def test_claude_is_used_when_codex_is_absent_and_the_token_is_set(tmp_path):
    result, out = _run(tmp_path, codex=False, auth=False, token="t", claude=True, npm_ok=False)
    assert result.returncode == 0, result.stderr
    assert "chosen=claude" in result.stdout
    assert "llm-analysis-run=false" not in out


def test_the_claude_cli_is_installed_when_missing(tmp_path):
    result, out = _run(tmp_path, codex=False, auth=False, token="t", claude=False, npm_ok=True)
    assert result.returncode == 0, result.stderr
    assert "chosen=claude" in result.stdout


@pytest.mark.parametrize(
    ("token", "npm_ok", "notice"),
    [
        ("", True, "Subscription analysis unavailable; no API fallback"),
        ("t", False, "Claude CLI install failed"),
    ],
)
def test_without_a_usable_cli_the_analysis_is_skipped(tmp_path, token, npm_ok, notice):
    result, out = _run(tmp_path, codex=False, auth=False, token=token, claude=False, npm_ok=npm_ok)
    assert result.returncode == 0, result.stderr
    assert notice in result.stdout
    assert "llm-analysis-run=false" in out
    assert "chosen=" not in result.stdout


def test_codex_without_a_sign_in_falls_back_to_claude(tmp_path):
    result, _ = _run(tmp_path, codex=True, auth=False, token="t", claude=True, npm_ok=False)
    assert "chosen=claude" in result.stdout


def test_the_token_reaches_only_the_analysis_step():
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = [step for job in doc["jobs"].values() for step in job.get("steps", [])]
    holders = [
        s.get("id") or s.get("name")
        for s in steps
        if "CLAUDE_CODE_OAUTH_TOKEN" in str(s.get("env", {}))
    ]
    assert holders == ["llm_analysis"]
