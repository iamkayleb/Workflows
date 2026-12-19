"""Step-order contract for the reusable Node CI workflow."""

from __future__ import annotations

from pathlib import Path

import yaml

WORKFLOW_PATH = Path(".github/workflows/reusable-11-ci-node.yml")


def _node_steps() -> list[dict]:
    workflow = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    job = next(j for j in workflow["jobs"].values() if "matrix" in (j.get("strategy") or {}))
    return job["steps"]


def test_pnpm_is_installed_before_setup_node_caches_it():
    """iamkayleb/splitwise#1: setup-node's pnpm cache runs `pnpm store path`.

    With pnpm installed only in the install step, the first pnpm consumer failed at
    "Setup Node" ("Unable to locate executable file: pnpm"). pnpm must be set up first,
    and only for pnpm consumers.
    """
    steps = _node_steps()
    names = [step.get("name") for step in steps]
    assert names.count("Setup pnpm") == 1
    pnpm = steps[names.index("Setup pnpm")]
    assert pnpm["uses"].startswith("pnpm/action-setup@")
    assert pnpm["if"] == "inputs['package-manager'] == 'pnpm'"
    assert names.index("Setup pnpm") < names.index("Setup Node")


def test_pnpm_if_present_precedes_the_script_name():
    """pnpm hands flags after the script name to the script: `pnpm run lint --if-present`
    runs `eslint . --if-present`, which fails, so every check fell through to its fallback
    command (iamkayleb/splitwise#1). The flag must come before the script name."""
    import re

    text = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert not re.findall(r"pnpm run [\w:-]+ --if-present", text)
    assert len(re.findall(r"pnpm run --if-present [\w:-]+", text)) >= 4
