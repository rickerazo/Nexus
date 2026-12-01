"""The claude_code backend, against a fake `claude` executable (no network, no account)."""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

import pytest

from mmf.llm.claude_code import ClaudeCodeClient, ClaudeCodeError, find_cli, history_text
from mmf.llm.structured import make_client

OK = {
    "type": "result",
    "is_error": False,
    "api_error_status": None,
    "stop_reason": "tool_use",
    "result": '{"n": 7}',
    "structured_output": {"n": 7},
    "usage": {"input_tokens": 2, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 0, "output_tokens": 9},
    "modelUsage": {"claude-haiku-5-5": {"outputTokens": 3}, "claude-opus-5-5": {"outputTokens": 9}},
    "total_cost_usd": 0.01,
    "duration_ms": 900,
}


def fake_cli(tmp_path: Path, answers: list[tuple[int, dict | str]]) -> Path:
    """A `claude` stand-in: prints the next queued answer, records argv, stdin, cwd and the API-key variable."""
    queue = tmp_path / "queue.json"
    queue.write_text(json.dumps(answers))
    script = tmp_path / "claude"
    script.write_text(
        f"""#!{sys.executable}
import json, os, sys
from pathlib import Path
if sys.argv[1:] == ["--version"]:
    print("9.9.9 (Claude Code)"); sys.exit(0)
q = Path({str(queue)!r}); answers = json.loads(q.read_text()); rc, out = answers.pop(0); q.write_text(json.dumps(answers))
argv = sys.argv[1:]
sysfile = argv[argv.index("--system-prompt-file") + 1]
log = Path({str(tmp_path / "calls.jsonl")!r})
with log.open("a") as f:
    f.write(json.dumps({{"argv": argv, "stdin": sys.stdin.read(), "cwd": os.getcwd(),
        "system": Path(sysfile).read_text(), "api_key": os.environ.get("ANTHROPIC_API_KEY")}}) + "\\n")
print(out if isinstance(out, str) else json.dumps(out)); sys.exit(rc)
"""
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


def calls(tmp_path: Path) -> list[dict]:
    return [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]


def test_structured_call(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "must-not-reach-the-cli")
    cli = fake_cli(tmp_path, [(0, OK)])
    c = ClaudeCodeClient("opus", cli=str(cli), effort="high")
    r = c.complete_json("SYS", "hello", {"type": "object"}, seed=0, temperature=0)
    assert json.loads(r.text) == {"n": 7} and not r.truncated
    assert r.usage["served_model"] == "claude-opus-5-5" and r.usage["prompt_tokens"] == 102
    assert c.model_digest() == "claude-opus-5-5 via Claude Code 9.9.9 (Claude Code)"
    (call,) = calls(tmp_path)
    argv = call["argv"]
    assert call["stdin"] == "hello" and call["system"] == "SYS" and call["api_key"] is None
    assert argv[argv.index("--model") + 1] == "opus" and argv[argv.index("--effort") + 1] == "high"
    assert argv[argv.index("--tools") + 1] == "" and argv[argv.index("--setting-sources") + 1] == ""
    assert json.loads(argv[argv.index("--json-schema") + 1]) == {"type": "object"}
    assert {"--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"} <= set(argv)
    assert not list(Path(call["cwd"]).iterdir()), "the working directory holds nothing the model could read"


def test_text_call_and_history(tmp_path):
    cli = fake_cli(tmp_path, [(0, {**OK, "structured_output": None, "result": "free text"})] * 2)
    c = ClaudeCodeClient("sonnet", cli=str(cli))
    assert c.complete_text("S", "u", seed=0, temperature=0).text == "free text"
    c.complete_json("S", "now", {}, seed=0, temperature=0, history=[{"role": "assistant", "content": "thought"}])
    first, second = calls(tmp_path)
    assert "--json-schema" not in first["argv"] and "--effort" not in first["argv"]
    assert second["stdin"] == history_text([{"role": "assistant", "content": "thought"}], "now")
    assert "thought" in second["stdin"] and second["stdin"].endswith("now")


def test_truncation_flag(tmp_path):
    cli = fake_cli(tmp_path, [(0, {**OK, "stop_reason": "max_tokens"})])
    assert ClaudeCodeClient("opus", cli=str(cli)).complete_json("S", "u", {}, seed=0, temperature=0).truncated


def test_transient_errors_back_off_then_succeed(tmp_path):
    limited = {**OK, "is_error": True, "api_error_status": 429, "result": "rate limited"}
    cli = fake_cli(tmp_path, [(1, limited), (1, "Error: API overloaded"), (0, OK)])
    waits: list[float] = []
    c = ClaudeCodeClient("opus", cli=str(cli), backoff=(1, 2, 3), sleep=waits.append)
    assert json.loads(c.complete_json("S", "u", {}, seed=0, temperature=0).text) == {"n": 7}
    assert waits == [1, 2]


def test_permanent_error_raises_at_once(tmp_path):
    cli = fake_cli(tmp_path, [(1, {**OK, "is_error": True, "api_error_status": 400, "result": "bad schema"})])
    waits: list[float] = []
    c = ClaudeCodeClient("opus", cli=str(cli), backoff=(1, 2), sleep=waits.append)
    with pytest.raises(ClaudeCodeError, match="bad schema"):
        c.complete_json("S", "u", {}, seed=0, temperature=0)
    assert waits == []


def test_transient_errors_give_up_after_backoff(tmp_path):
    cli = fake_cli(tmp_path, [(1, "rate limit reached")] * 3)
    c = ClaudeCodeClient("opus", cli=str(cli), backoff=(1, 1), sleep=lambda s: None)
    with pytest.raises(ClaudeCodeError, match="rate limit"):
        c.complete_json("S", "u", {}, seed=0, temperature=0)


def test_find_cli(tmp_path, monkeypatch):
    monkeypatch.delenv("MMF_CLAUDE_BIN", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    for ver in ("2.1.9", "2.1.10"):
        b = tmp_path / ".vscode/extensions" / f"anthropic.claude-code-{ver}-darwin-arm64/resources/native-binary"
        b.mkdir(parents=True)
        (b / "claude").write_text("")
    assert "2.1.10" in find_cli(home=tmp_path)
    monkeypatch.setenv("MMF_CLAUDE_BIN", "/x/claude")
    assert find_cli(home=tmp_path) == "/x/claude"
    with pytest.raises(RuntimeError, match="Claude Code CLI"):
        monkeypatch.delenv("MMF_CLAUDE_BIN")
        find_cli(home=tmp_path / "nowhere")


def test_claude_code_requires_opt_in():
    with pytest.raises(PermissionError, match="allow_cloud"):
        make_client("claude_code", "opus", ollama_host="x", num_ctx=1)
