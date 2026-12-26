"""The issue bridge carries an issue's `automerge` opt-in to the PR it opens.

The dispatcher labels the ISSUE before any PR exists; the guarded merger in
agents-81 acts only on a PR labelled `automerge`. Without the carry, a PR born
from an opted-in issue could never merge itself (iamkayleb/splitwise, 2026-12-26).
These tests run the shipped step script under node with a fake GitHub client.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / ".github/workflows/reusable-agents-issue-bridge.yml"

HARNESS = r"""
const Module = require('module');
const realLoad = Module._load;
Module._load = function (request, ...rest) {
  if (request.endsWith('github-api-with-retry.js')) {
    return { createTokenAwareRetry: async ({ github }) => ({ github, withRetry: (fn) => fn() }) };
  }
  return realLoad.call(this, request, ...rest);
};
const input = JSON.parse(process.argv[2]);
const calls = [];
const github = { rest: { issues: {
  addLabels: async (args) => { calls.push(['add', args.issue_number, args.labels]); return {}; },
  listLabelsOnIssue: async (args) => {
    calls.push(['list', args.issue_number]);
    if (input.listFails) throw new Error('boom');
    return { data: input.issueLabels.map((name) => ({ name })) };
  },
} } };
const core = { info() {}, warning: (m) => calls.push(['warning', m]), setFailed: (m) => calls.push(['failed', m]) };
const context = { repo: { owner: 'o', repo: 'r' } };
process.env.PR = '70';
process.env.AGENT = 'claude';
process.env.ISSUE_NUMBER = input.issue;
const script = require('fs').readFileSync(process.argv[3], 'utf8');
const fn = new Function('github', 'core', 'context', 'require', 'process',
  `return (async () => {\n${script}\n})();`);
fn(github, core, context, require, process).then(() => {
  console.log(JSON.stringify(calls));
}).catch((e) => { console.error(e); process.exit(1); });
"""


def _step_script() -> str:
    workflow = yaml.safe_load(BRIDGE.read_text(encoding="utf-8"))
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == "Label PR with agent":
                return step["with"]["script"]
    raise AssertionError("Label PR with agent step not found")


def _run(tmp_path: Path, **input_: object) -> list:
    if not shutil.which("node"):
        pytest.skip("node is required to run the bridge step script")
    script = tmp_path / "step.js"
    script.write_text(_step_script(), encoding="utf-8")
    harness = tmp_path / "harness.js"
    harness.write_text(HARNESS, encoding="utf-8")
    out = subprocess.run(
        ["node", str(harness), json.dumps(input_), str(script)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_issue_with_automerge_labels_the_pr(tmp_path: Path) -> None:
    calls = _run(tmp_path, issue="65", issueLabels=["agent:claude", "automerge"])
    assert ["add", 70, ["agent:claude"]] in calls
    assert ["add", 70, ["automerge"]] in calls


def test_issue_without_automerge_leaves_the_pr_alone(tmp_path: Path) -> None:
    calls = _run(tmp_path, issue="65", issueLabels=["agent:claude", "status: ready"])
    assert ["add", 70, ["automerge"]] not in calls
    assert ["add", 70, ["agent:claude"]] in calls


def test_label_read_failure_warns_and_never_blocks(tmp_path: Path) -> None:
    calls = _run(tmp_path, issue="65", issueLabels=[], listFails=True)
    assert ["add", 70, ["agent:claude"]] in calls
    assert any(c[0] == "warning" and "automerge" in c[1] for c in calls)
    assert not any(c[0] == "failed" for c in calls)


def test_no_issue_number_skips_the_carry(tmp_path: Path) -> None:
    calls = _run(tmp_path, issue="", issueLabels=["automerge"])
    assert not any(c[0] == "list" for c in calls)
