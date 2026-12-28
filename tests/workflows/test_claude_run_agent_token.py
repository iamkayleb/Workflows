"""The Claude step gives the agent the GitHub App token, not the built-in one.

Why: Claude sometimes runs ``git push`` itself. A push made with the built-in
Actions token puts every check on the new commit on hold ("action required")
until a person approves it, so keepalive waits on a Gate that never runs. That
held splitwise #107 for 6.5 hours. With the App token the agent's own push
starts checks exactly like the runner's push step does.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/reusable-claude-run.yml"


def _run_claude_step() -> dict:
    doc = yaml.safe_load(WORKFLOW.read_text())
    steps = [s for job in doc["jobs"].values() for s in job.get("steps", [])]
    matches = [s for s in steps if s.get("id") == "run_claude"]
    assert len(matches) == 1
    return matches[0]


def _token_block(script: str) -> str:
    start = script.index('if [ -n "${AGENT_GITHUB_TOKEN:-}" ]; then')
    end = script.index("fi\n", start) + len("fi\n")
    return script[start:end]


def test_agent_token_is_the_app_token_with_builtin_fallback():
    env = _run_claude_step()["env"]
    value = env["AGENT_GITHUB_TOKEN"]
    assert "steps.run_base.outputs.checkout_token" in value
    assert value.rstrip(" }").endswith("github.token")


def test_tokens_are_exported_once_before_claude_starts():
    script = _run_claude_step()["run"]
    needle = 'if [ -n "${AGENT_GITHUB_TOKEN:-}" ]; then'
    assert script.count(needle) == 1
    assert script.index(needle) < script.index('claude -p "$prompt_content"')


def test_exported_tokens_replace_the_builtin_ones():
    block = _token_block(_run_claude_step()["run"])
    env = dict(os.environ, GITHUB_TOKEN="builtin", GH_TOKEN="builtin", AGENT_GITHUB_TOKEN="app")
    out = subprocess.run(
        ["bash", "-c", block + 'printf "%s %s" "$GITHUB_TOKEN" "$GH_TOKEN"'],
        env=env, capture_output=True, text=True, check=True,
    ).stdout
    assert out == "app app"


def test_empty_agent_token_leaves_the_builtin_ones():
    block = _token_block(_run_claude_step()["run"])
    env = dict(os.environ, GITHUB_TOKEN="builtin", GH_TOKEN="builtin", AGENT_GITHUB_TOKEN="")
    out = subprocess.run(
        ["bash", "-c", block + 'printf "%s %s" "$GITHUB_TOKEN" "$GH_TOKEN"'],
        env=env, capture_output=True, text=True, check=True,
    ).stdout
    assert out == "builtin builtin"
