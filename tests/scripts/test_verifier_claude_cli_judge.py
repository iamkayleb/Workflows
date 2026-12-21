"""The opt-in Claude CLI judge: evaluate mode's judge for a repository with no paid key."""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

import pytest
from scripts.langchain import pr_verifier as pv

TOKEN = "test-token-not-real"


@pytest.fixture
def opted_in(monkeypatch):
    for name in ("OPENAI_API_KEY", "CLAUDE_API_STRANSKE", "VERIFIER_EVIDENCE_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VERIFIER_CLAUDE_CLI_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", TOKEN)
    monkeypatch.setattr(pv, "_semantic_mode", lambda: False)
    monkeypatch.setattr(pv.ClaudeCliJudgeClient, "available", lambda self: True)


def test_the_judge_is_chosen_only_when_opted_in_keyed_and_installed(opted_in, monkeypatch):
    client, label = pv._claude_cli_judge(None, None)
    assert isinstance(client, pv.ClaudeCliJudgeClient)
    assert (client.model, label) == ("claude-sonnet-5-5", "claude-cli/claude-sonnet-5-5")

    monkeypatch.setattr(pv.ClaudeCliJudgeClient, "available", lambda self: False)
    assert pv._claude_cli_judge(None, None) is None, "no CLI installed"
    monkeypatch.setattr(pv.ClaudeCliJudgeClient, "available", lambda self: True)
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN")
    assert pv._claude_cli_judge(None, None) is None, "no token"
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", TOKEN)
    monkeypatch.setenv("VERIFIER_CLAUDE_CLI_MODEL", "")
    assert pv._claude_cli_judge(None, None) is None, "not opted in"


def test_a_named_choice_is_respected(opted_in):
    assert pv._claude_cli_judge(None, "openai") is None, "a named provider is never replaced"
    assert pv._claude_cli_judge("gpt-6.1-sol", None) is None, "a named model is never replaced"
    client, label = pv._claude_cli_judge("claude-opus-5-5", None)
    assert label == "claude-cli/claude-opus-5-5", "a named Claude model is used as asked"


def test_the_strict_paths_never_take_the_cli(opted_in, monkeypatch):
    monkeypatch.setenv("VERIFIER_EVIDENCE_PROFILE", "expanded")
    assert pv._claude_cli_judge(None, None) is None
    monkeypatch.delenv("VERIFIER_EVIDENCE_PROFILE")
    monkeypatch.setattr(pv, "_semantic_mode", lambda: True)
    assert pv._claude_cli_judge(None, None) is None


def test_the_cli_runs_read_only_with_a_minimal_environment(opted_in, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-leak")
    monkeypatch.setenv("GITHUB_TOKEN", "must-not-leak")
    seen = {}

    def fake_run(command, **kwargs):
        seen.update(command=command, env=kwargs["env"], input=kwargs["input"], cwd=kwargs["cwd"])
        body = {"result": 'Reviewing.\n{"verdict": "CONCERNS"}', "is_error": False}
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(body), stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    answer = pv.ClaudeCliJudgeClient(model="claude-sonnet-5-5").invoke("the prompt")
    assert answer.content == '{"verdict": "CONCERNS"}'
    command = seen["command"]
    assert command[:4] == ["claude", "-p", "--model", "claude-sonnet-5-5"]
    assert command[command.index("--tools") + 1] == "", "no tools"
    assert command[command.index("--setting-sources") + 1] == "", "no settings files"
    assert "--strict-mcp-config" in command and "--no-session-persistence" in command
    assert seen["input"] == "the prompt"
    assert set(seen["env"]) <= {
        "PATH",
        "HOME",
        "LANG",
        "LC_ALL",
        "TMPDIR",
        pv.ClaudeCliJudgeClient.key_env,
    }
    assert seen["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == TOKEN
    assert not os.path.exists(seen["cwd"]), "the scratch directory is removed afterwards"


@pytest.mark.parametrize(
    ("code", "stdout"),
    [
        (1, json.dumps({"is_error": True, "subtype": "error_during_execution", "result": ""})),
        (0, json.dumps({"is_error": True, "subtype": "error_max_turns", "result": "x"})),
        (2, "not json"),
    ],
)
def test_cli_errors_raise_without_the_token(opted_in, monkeypatch, code, stdout):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda command, **kw: subprocess.CompletedProcess(
            command, code, stdout=stdout, stderr=TOKEN
        ),
    )
    with pytest.raises(RuntimeError) as caught:
        pv.ClaudeCliJudgeClient(model="claude-sonnet-5-5").invoke("p")
    assert TOKEN not in str(caught.value)


def test_the_timeout_is_configurable(monkeypatch):
    monkeypatch.setenv("VERIFIER_CLAUDE_CLI_TIMEOUT", "900")
    assert pv.ClaudeCliJudgeClient(model="m").timeout == 900
    monkeypatch.setenv("VERIFIER_CLAUDE_CLI_TIMEOUT", "nonsense")
    assert pv.ClaudeCliJudgeClient(model="m").timeout == pv.ClaudeCliJudgeClient.default_timeout


def test_the_cli_client_is_admitted_on_the_standard_route(monkeypatch):
    monkeypatch.delenv("VERIFIER_EVIDENCE_PROFILE", raising=False)
    assert pv._legacy_capacity_route(pv.ClaudeCliJudgeClient(model="claude-sonnet-5-5"))
    monkeypatch.setenv("VERIFIER_EVIDENCE_PROFILE", "expanded")
    assert not pv._legacy_capacity_route(pv.ClaudeCliJudgeClient(model="claude-sonnet-5-5"))


def _fake_claude(tmp_path: Path, answer: str) -> Path:
    """A real executable named ``claude`` that records its argv and stdin, then answers."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    record = tmp_path / "record.json"
    script = bin_dir / "claude"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        f"open({str(record)!r}, 'w').write(json.dumps("
        "{'argv': sys.argv[1:], 'stdin': sys.stdin.read(), 'env': sorted(os.environ)}))\n"
        f"print(json.dumps({{'type': 'result', 'is_error': False, 'result': {answer!r}}}))\n"
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return bin_dir


def test_evaluate_pr_judges_with_the_cli_when_no_reviewed_judge_resolves(
    opted_in, monkeypatch, tmp_path
):
    monkeypatch.setattr(
        pv.ClaudeCliJudgeClient, "available", pv.ClaudeCliJudgeClient.__dict__["available"]
    )
    bin_dir = _fake_claude(tmp_path, 'Checked each criterion.\n{"verdict": "PASS"}')
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(pv, "_get_llm_client", lambda model=None, provider=None: None)

    result = pv.evaluate_pr("## Acceptance Criteria\n- [x] The page shows a balance.\n")

    record = json.loads((tmp_path / "record.json").read_text())
    assert record["argv"][:3] == ["-p", "--model", "claude-sonnet-5-5"]
    assert "Acceptance Criteria" in record["stdin"], "the review prompt reaches the CLI on stdin"
    assert "GITHUB_TOKEN" not in record["env"]
    assert result.used_llm is True
    assert result.provider_used == "claude-cli/claude-sonnet-5-5"
    assert result.error is None
    # Without a diff the coverage floor withholds PASS; that is the input check, not the judge.
    assert result.verdict in {"PASS", "UNVERIFIABLE_INPUT"}


def test_the_judges_answer_decides_the_verdict(opted_in, monkeypatch, tmp_path):
    monkeypatch.setattr(
        pv.ClaudeCliJudgeClient, "available", pv.ClaudeCliJudgeClient.__dict__["available"]
    )
    answer = '{"verdict": "FAIL", "concerns": ["The balance is never shown."]}'
    bin_dir = _fake_claude(tmp_path, answer)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(pv, "_get_llm_client", lambda model=None, provider=None: None)

    result = pv.evaluate_pr("## Acceptance Criteria\n- [x] The page shows a balance.\n")

    assert (result.verdict, result.used_llm) == ("FAIL", True)
    assert "The balance is never shown." in result.concerns


def test_without_the_opt_in_evaluate_pr_is_unchanged(monkeypatch):
    monkeypatch.delenv("VERIFIER_CLAUDE_CLI_MODEL", raising=False)
    monkeypatch.setattr(pv, "_get_llm_client", lambda model=None, provider=None: None)
    result = pv.evaluate_pr("## Acceptance Criteria\n- [x] The page shows a balance.\n")
    assert result.used_llm is False
    assert "LLM client unavailable" in (result.error or "")
