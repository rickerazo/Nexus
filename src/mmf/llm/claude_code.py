"""Claude through the Claude Code CLI in headless mode (`claude -p`), on the logged-in Claude Code seat.

Requires `allow_cloud: true` in the run config: prompts, papers and codebook text are sent to Anthropic. Only an
institutional seat may be used (Ricardo's Seattle Children's seat was approved for MMF on 2026-11-30).

Each call is one CLI process with no tools, no MCP servers, no slash commands, no settings files and no saved session,
run in an empty working directory so no CLAUDE.md or memory reaches the model. `ANTHROPIC_API_KEY` and
`ANTHROPIC_AUTH_TOKEN` are removed from the child's environment so the call cannot fall back to an API key.

The CLI takes no seed or temperature: answers are not seed-reproducible. Reruns are reproducible from the call logs
and stage caches (zero model calls), not by calling the model again.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mmf.llm.base import LLMResponse

log = logging.getLogger(__name__)

VSCODE_GLOB = "anthropic.claude-code-*/resources/native-binary/claude"
STRIPPED_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
# Seconds to wait before each retry of a rate-limited or overloaded call.
BACKOFF = (30, 60, 120, 300, 600, 900)
TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504, 529}
TRANSIENT_WORDS = ("rate limit", "rate_limit", "overloaded", "usage limit", "timed out", "timeout", "try again")


class ClaudeCodeError(RuntimeError):
    def __init__(self, message: str, transient: bool) -> None:
        super().__init__(message)
        self.transient = transient


def _version_key(p: Path) -> tuple[int, ...]:
    ver = p.parents[2].name.removeprefix("anthropic.claude-code-").split("-")[0]
    return tuple(int(x) for x in ver.split(".") if x.isdigit())


def find_cli(home: Path | None = None) -> str:
    """`MMF_CLAUDE_BIN`, else `claude` on PATH, else the newest binary bundled with the VS Code extension."""
    if os.environ.get("MMF_CLAUDE_BIN"):
        return os.environ["MMF_CLAUDE_BIN"]
    on_path = shutil.which("claude")
    if on_path:
        return on_path
    ext = (home or Path.home()) / ".vscode" / "extensions"
    found = sorted(ext.glob(VSCODE_GLOB), key=_version_key) if ext.is_dir() else []
    if found:
        return str(found[-1])
    raise RuntimeError(
        "backend 'claude_code' needs the Claude Code CLI: install it, put `claude` on PATH, or set MMF_CLAUDE_BIN"
    )


def history_text(history: list[dict[str, str]] | None, user: str) -> str:
    """The CLI takes one user message: earlier turns are written into it, labelled."""
    if not history:
        return user
    parts = ["Earlier turns of this conversation:"]
    for turn in history:
        who = "Your earlier answer" if turn["role"] == "assistant" else "Earlier message"
        parts.append(f"<<< {who} >>>\n{turn['content']}")
    parts.append("<<< Current message >>>\n" + user)
    return "\n\n".join(parts)


class ClaudeCodeClient:
    backend = "claude_code"

    def __init__(
        self,
        model: str,
        cli: str | None = None,
        effort: str | None = None,
        timeout_s: int = 1800,
        backoff: tuple[int, ...] = BACKOFF,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self.cli = cli or find_cli()
        self.effort = effort
        self.timeout_s = timeout_s
        self.backoff = backoff
        self._sleep = sleep
        self._workdir = tempfile.mkdtemp(prefix="mmf_claude_")
        self._served: str | None = None
        self._version: str | None = None

    def cli_version(self) -> str:
        if self._version is None:
            out = subprocess.run([self.cli, "--version"], capture_output=True, text=True, timeout=60, check=False)
            self._version = out.stdout.strip() or "unknown"
        return self._version

    def model_digest(self) -> str | None:
        """The model that actually answered (e.g. claude-opus-5-5) and the CLI version; None before the first call."""
        return f"{self._served} via Claude Code {self.cli_version()}" if self._served else None

    def complete_json(
        self,
        system: str,
        user: str,
        json_schema: dict[str, Any],
        *,
        seed: int,
        temperature: float,
        history: list[dict[str, str]] | None = None,
    ) -> LLMResponse:
        return self._call(system, history_text(history, user), json_schema)

    def complete_text(self, system: str, user: str, *, seed: int, temperature: float) -> LLMResponse:
        return self._call(system, user, None)

    def args(self, system_file: str, json_schema: dict[str, Any] | None) -> list[str]:
        a = [
            self.cli,
            "-p",
            "--output-format",
            "json",
            "--model",
            self.model,
            "--system-prompt-file",
            system_file,
            "--tools",
            "",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
            "--setting-sources",
            "",
        ]
        if self.effort:
            a += ["--effort", self.effort]
        if json_schema is not None:
            a += ["--json-schema", json.dumps(json_schema)]
        return a

    def _call(self, system: str, user: str, json_schema: dict[str, Any] | None) -> LLMResponse:
        waits = [0, *self.backoff]
        for i, wait in enumerate(waits):
            if wait:
                log.warning("claude_code: transient error; retry %d of %d in %ds", i, len(self.backoff), wait)
                self._sleep(wait)
            try:
                return self._once(system, user, json_schema)
            except ClaudeCodeError as e:
                if not e.transient or i == len(waits) - 1:
                    raise
                log.warning("claude_code: %s", e)
        raise AssertionError("unreachable")

    def _once(self, system: str, user: str, json_schema: dict[str, Any] | None) -> LLMResponse:
        env = {k: v for k, v in os.environ.items() if k not in STRIPPED_ENV}
        with tempfile.NamedTemporaryFile("w", suffix=".md", dir=self._workdir, delete=False) as f:
            f.write(system)
        try:
            proc = subprocess.run(
                self.args(f.name, json_schema),
                input=user,
                capture_output=True,
                text=True,
                cwd=self._workdir,
                env=env,
                timeout=self.timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired as e:
            raise ClaudeCodeError(f"no answer within {self.timeout_s}s", transient=True) from e
        finally:
            Path(f.name).unlink(missing_ok=True)
        return self.parse(proc.returncode, proc.stdout, proc.stderr, json_schema is not None)

    def parse(self, rc: int, stdout: str, stderr: str, structured: bool) -> LLMResponse:
        try:
            out = json.loads(stdout)
        except json.JSONDecodeError:
            msg = (stderr or stdout).strip()[:500] or f"exit code {rc}, no output"
            raise ClaudeCodeError(msg, transient=any(w in msg.lower() for w in TRANSIENT_WORDS)) from None
        if out.get("is_error") or rc != 0:
            status = out.get("api_error_status")
            msg = f"status {status}: {str(out.get('result') or stderr).strip()[:500]}"
            transient = status in TRANSIENT_STATUS or any(w in msg.lower() for w in TRANSIENT_WORDS)
            raise ClaudeCodeError(msg, transient=transient)
        # The CLI may also call a small model for housekeeping; the answering model wrote the most output tokens.
        by_model = out.get("modelUsage") or {}
        self._served = max(by_model, key=lambda m: by_model[m].get("outputTokens", 0)) if by_model else self.model
        if structured and out.get("structured_output") is not None:
            text = json.dumps(out["structured_output"])
        else:
            text = out.get("result") or ""
        usage = dict(out.get("usage") or {})
        usage = {
            "prompt_tokens": usage.get("input_tokens", 0)
            + usage.get("cache_read_input_tokens", 0)
            + usage.get("cache_creation_input_tokens", 0),
            "completion_tokens": usage.get("output_tokens"),
            "duration_ms": out.get("duration_ms"),
            "served_model": self._served,
            "cost_usd_list_price": out.get("total_cost_usd"),
        }
        return LLMResponse(
            text=text,
            model=self.model,
            model_digest=self.model_digest(),
            usage=usage,
            truncated=out.get("stop_reason") == "max_tokens",
        )
