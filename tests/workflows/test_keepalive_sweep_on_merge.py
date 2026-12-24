"""The consumer keepalive sweep also runs when a PR merges.

A merge moves the default branch, which can leave an open agent PR conflicting with no event of
its own to wake its loop (splitwise #36, 2026-12-24); the hourly cron was the only remaining wake
and GitHub ran it once in about ten hours the day before.
"""

from __future__ import annotations

from pathlib import Path

import yaml

TEMPLATE = (
    Path(__file__).resolve().parents[2]
    / "templates"
    / "consumer-repo"
    / ".github"
    / "workflows"
    / "agents-keepalive-sweep.yml"
)
MERGED_ONLY = "github.event.pull_request.merged == true"


def _workflow() -> dict:
    return yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))


def _triggers(workflow: dict) -> dict:
    # PyYAML reads the bare key `on` as the boolean True.
    return workflow.get("on", workflow.get(True))


def test_a_closed_pr_triggers_the_sweep_and_the_clock_stays() -> None:
    triggers = _triggers(_workflow())
    assert triggers["pull_request"]["types"] == ["closed"]
    assert "schedule" in triggers and "workflow_dispatch" in triggers


def test_both_sweep_jobs_run_only_for_a_merged_pr() -> None:
    jobs = _workflow()["jobs"]
    # name_mode stays ungated on purpose (test_keepalive_sweep_nonconsolidated).
    for name in ("sweep_consolidated", "sweep_nonconsolidated"):
        condition = jobs[name]["if"]
        assert MERGED_ONLY in condition, (name, condition)


def test_sweep_jobs_wait_for_mergeability_after_a_merge() -> None:
    jobs = _workflow()["jobs"]
    for name in ("sweep_consolidated", "sweep_nonconsolidated"):
        first = jobs[name]["steps"][0]
        assert first.get("if") == "github.event_name == 'pull_request'", (name, first)
        assert "sleep" in first["run"], (name, first)


def test_claim_reclaim_never_runs_on_a_merge() -> None:
    condition = _workflow()["jobs"]["reclaim_stale_belt_claims"]["if"]
    assert "github.event_name != 'pull_request'" in condition, condition
