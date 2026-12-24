"""Every agent runner's conflict round finds the PR's base branch when the sweep dispatched it.

A keepalive round started by the sweep (workflow_dispatch) carries no pull_request event and no
base_ref input, and actions/checkout creates no origin/HEAD, so the conflict step's first three
sources are all empty; it used to stop with "could not determine base branch" and the agent never
ran (splitwise #36, 2026-12-24). These tests run each runner's real step in a scratch repository in
exactly that state.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
AGENTS = ["claude", "codex", "cursor", "gemini", "muse"]


def _conflict_step(agent: str) -> dict:
    data = yaml.safe_load((WORKFLOWS / f"reusable-{agent}-run.yml").read_text(encoding="utf-8"))
    for job in data["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == "Surface merge conflicts":
                return step
    raise AssertionError(f"{agent}: no 'Surface merge conflicts' step")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def _conflicting_checkout(tmp: Path) -> Path:
    """A clone whose PR branch conflicts with origin's `trunk`, and which has no origin/HEAD."""
    origin = tmp / "origin.git"
    seed = tmp / "seed"
    _git(tmp, "init", "-q", "--bare", "-b", "trunk", str(origin))
    _git(tmp, "init", "-q", "-b", "trunk", str(seed))
    for key, value in (("user.name", "t"), ("user.email", "t@example.com")):
        _git(seed, "config", key, value)
    (seed / "groups.ts").write_text("export const a = 1;\n")
    _git(seed, "add", ".")
    _git(seed, "commit", "-q", "-m", "base")
    _git(seed, "checkout", "-q", "-b", "agent/issue-1")
    (seed / "groups.ts").write_text("export const a = 1;\nexport const deleteGroup = 1;\n")
    _git(seed, "commit", "-qam", "pr")
    _git(seed, "checkout", "-q", "trunk")
    (seed / "groups.ts").write_text("export const a = 1;\nexport const renameGroup = 1;\n")
    _git(seed, "commit", "-qam", "main moved")
    _git(seed, "push", "-q", str(origin), "trunk", "agent/issue-1")
    work = tmp / "work"
    _git(tmp, "clone", "-q", "-b", "agent/issue-1", str(origin), str(work))
    _git(work, "remote", "set-head", "origin", "-d")  # actions/checkout leaves no origin/HEAD
    return work


def _fake_gh(bin_dir: Path, base: str) -> None:
    gh = bin_dir / "gh"
    gh.write_text(
        '#!/bin/sh\ncase "$*" in *"/pulls/7"*) echo "' + base + '"; exit 0;; esac\nexit 1\n'
    )
    gh.chmod(0o755)


def _run(step: dict, work: Path, bin_dir: Path, env_extra: dict) -> subprocess.CompletedProcess:
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(work.parent),
        "GITHUB_REPOSITORY": "acme/app",
        "WORKFLOW_BASE_REF": "",
        **env_extra,
    }
    return subprocess.run(
        ["bash", "-c", step["run"]], cwd=work, env=env, capture_output=True, text=True
    )


@pytest.mark.parametrize("agent", AGENTS)
def test_step_declares_the_pr_number_and_default_branch_fallbacks(agent: str) -> None:
    env = _conflict_step(agent)["env"]
    assert "inputs.pr_number" in env["CONFLICT_PR_NUMBER"], env
    assert "github.event.repository.default_branch" in env["CONFLICT_DEFAULT_BRANCH"], env
    assert "GH_TOKEN" in env, env


@pytest.mark.parametrize("agent", AGENTS)
def test_sweep_dispatched_round_reads_the_base_from_the_pr(agent: str, tmp_path: Path) -> None:
    work = _conflicting_checkout(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _fake_gh(bin_dir, "trunk")
    result = _run(
        _conflict_step(agent),
        work,
        bin_dir,
        {"CONFLICT_PR_NUMBER": "7", "CONFLICT_DEFAULT_BRANCH": ""},
    )
    assert result.returncode == 0, result.stderr
    assert "Using base branch 'trunk'" in result.stdout
    assert "Merge conflicts detected" in result.stdout


@pytest.mark.parametrize("agent", AGENTS)
def test_unreadable_pr_falls_back_to_the_default_branch(agent: str, tmp_path: Path) -> None:
    work = _conflicting_checkout(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _fake_gh(bin_dir, "trunk")
    result = _run(
        _conflict_step(agent),
        work,
        bin_dir,
        {"CONFLICT_PR_NUMBER": "99", "CONFLICT_DEFAULT_BRANCH": "trunk"},
    )
    assert result.returncode == 0, result.stderr
    assert "Using base branch 'trunk'" in result.stdout
