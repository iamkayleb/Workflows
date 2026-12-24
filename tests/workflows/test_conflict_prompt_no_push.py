"""The conflict prompt never tells the agent to push.

The runner's commit-and-push step pushes with the Workflows app token, which lets the PR's checks
run. On splitwise #36 (2026-12-24) the agent followed the prompt's "just push the merge commit" and
pushed from its own session with the job's GITHUB_TOKEN; GitHub then held all seven checks at
`action_required` and the PR stalled.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = [
    ROOT / ".github" / "codex" / "prompts" / "fix_merge_conflicts.md",
    ROOT
    / "templates"
    / "consumer-repo"
    / ".github"
    / "codex"
    / "prompts"
    / "fix_merge_conflicts.md",
]


@pytest.mark.parametrize("path", PROMPTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_prompt_forbids_pushing(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert "Do not run `git push`" in text
    # No instruction to push, in prose or as a command, anywhere else.
    remaining = text.replace("Do not run `git push`", "")
    assert not re.search(r"(?im)^\s*git push\b", remaining)
    assert not re.search(r"(?i)\bjust push\b|\bthen push\b|\bpush the merge\b", remaining)


def test_template_copy_matches_the_source() -> None:
    source, template = (p.read_text(encoding="utf-8") for p in PROMPTS)
    assert source == template
