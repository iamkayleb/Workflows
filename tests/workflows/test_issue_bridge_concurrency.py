"""The issue bridge queues per ISSUE, so a burst of labels on different issues all run.

Called from a consumer's intake workflow, `github.workflow` and `github.ref` are identical for every
issue event. A group made of those alone put every issue in one queue with cancel-in-progress, so
two issues labelled a second apart lost the first one's bridge run (iamkayleb/splitwise#33).
"""

from __future__ import annotations

from pathlib import Path

import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[2]
    / ".github"
    / "workflows"
    / "reusable-agents-issue-bridge.yml"
)


def _concurrency() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["concurrency"]


def test_group_names_the_issue_from_input_and_from_the_event() -> None:
    group = _concurrency()["group"]
    # workflow_dispatch passes the issue as an input; an issue event carries it in the payload.
    assert "inputs.issue_number" in group, group
    assert "github.event.issue.number" in group, group


def test_group_is_not_only_workflow_and_ref() -> None:
    group = _concurrency()["group"].replace(" ", "")
    assert group != "${{github.workflow}}-${{github.ref}}", group


def test_same_issue_still_replaces_its_older_run() -> None:
    assert _concurrency()["cancel-in-progress"] is True
