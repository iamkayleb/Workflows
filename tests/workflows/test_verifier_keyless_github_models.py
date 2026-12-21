"""The verifier's opt-in keyless judge (repository variable VERIFIER_GITHUB_MODELS_MODEL).

A consumer with neither paid judge key resolves no reviewed slot, so every
evaluate run ended UNVERIFIABLE_INPUT. The opt-in names GitHub Models and the
model explicitly for that repository only; these tests run the real step script
with a stand-in ``python`` and read the arguments the evaluator would receive.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import yaml

WORKFLOW = Path(".github/workflows/reusable-agents-verifier.yml")
STOP = "export EVALUATION_EXIT_CODE"


def _step_script() -> str:
    data = yaml.safe_load(WORKFLOW.read_text())
    steps = [
        step
        for job in data["jobs"].values()
        for step in job.get("steps", [])
        if step.get("name") == "Run LLM evaluation"
    ]
    assert len(steps) == 1
    run = steps[0]["run"]
    assert run.count(STOP) == 1
    head = run.split(STOP)[0]
    # GitHub expressions are rendered before bash runs; these ones are labels only.
    return re.sub(r"\$\{\{[^}]*\}\}", "", head)


def _evaluator_args(tmp_path: Path, **env: str) -> tuple[list[str], str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    record = tmp_path / "args.txt"
    fake = bin_dir / "python"
    fake.write_text(f'#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a"; done > "{record}"\n')
    fake.chmod(0o755)
    context = tmp_path / "context.md"
    context.write_text("context\n")
    base = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "VERIFIER_CONTEXT_PATH": str(context),
        "VERIFIER_DIFF_PATH": "",
        "VERIFIER_MODEL": "",
        "VERIFIER_PROVIDER": "auto",
        "OPENAI_API_KEY": "",
        "CLAUDE_API_STRANSKE": "",
        "VERIFIER_GITHUB_MODELS_MODEL": "",
    }
    base.update(env)
    result = subprocess.run(
        ["bash", "-c", _step_script()],
        cwd=tmp_path,
        env=base,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return record.read_text().splitlines(), result.stdout


def _flag(args: list[str], name: str) -> str | None:
    return args[args.index(name) + 1] if name in args else None


def test_opted_in_keyless_repo_names_github_models_and_the_model(tmp_path: Path) -> None:
    args, stdout = _evaluator_args(tmp_path, VERIFIER_GITHUB_MODELS_MODEL="openai/gpt-5")
    assert _flag(args, "--provider") == "github-models"
    assert _flag(args, "--model") == "openai/gpt-5"
    assert "Keyless verifier judge" in stdout


def test_without_the_opt_in_nothing_changes(tmp_path: Path) -> None:
    args, _ = _evaluator_args(tmp_path)
    assert "--provider" not in args
    assert "--model" not in args


def test_a_paid_key_keeps_the_reviewed_slot_order(tmp_path: Path) -> None:
    for key in ("OPENAI_API_KEY", "CLAUDE_API_STRANSKE"):
        run_dir = tmp_path / key
        run_dir.mkdir()
        args, _ = _evaluator_args(
            run_dir, VERIFIER_GITHUB_MODELS_MODEL="openai/gpt-5", **{key: "set"}
        )
        assert "--provider" not in args, key
        assert "--model" not in args, key


def test_a_callers_own_model_or_provider_wins(tmp_path: Path) -> None:
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    args, _ = _evaluator_args(
        model_dir, VERIFIER_GITHUB_MODELS_MODEL="openai/gpt-5", VERIFIER_MODEL="chosen"
    )
    assert _flag(args, "--model") == "chosen"
    assert "--provider" not in args

    provider_dir = tmp_path / "provider"
    provider_dir.mkdir()
    args, _ = _evaluator_args(
        provider_dir, VERIFIER_GITHUB_MODELS_MODEL="openai/gpt-5", VERIFIER_PROVIDER="openai"
    )
    assert _flag(args, "--provider") == "openai"
    assert "--model" not in args


def test_a_caller_naming_github_models_and_a_model_gets_exactly_that(tmp_path: Path) -> None:
    args, _ = _evaluator_args(
        tmp_path, VERIFIER_PROVIDER="github-models", VERIFIER_MODEL="openai/gpt-5"
    )
    assert _flag(args, "--provider") == "github-models"
    assert _flag(args, "--model") == "openai/gpt-5"


def test_github_models_without_a_model_is_still_not_forwarded(tmp_path: Path) -> None:
    # No reviewed selection exists for GitHub Models, so the provider alone
    # would resolve no client; the evaluator keeps its ordinary auto path.
    args, _ = _evaluator_args(tmp_path, VERIFIER_PROVIDER="github-models")
    assert "--provider" not in args
