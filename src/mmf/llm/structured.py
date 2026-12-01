"""The single entry point for model calls: prompt -> JSON -> pydantic -> validators -> retry.

Every call is logged (request, raw response, parse/validation errors) to `log_dir`, and a
`LLMCallRecord` is returned alongside the parsed object for the run manifest.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from mmf.llm.base import LLMClient
from mmf.llm.prompts import Prompt
from mmf.schemas.run import LLMCallRecord

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

Validator = Callable[[T], list[str]]
# Salvage: given the last parsed output and its validator problems, return (pruned output, dropped item labels).
Salvage = Callable[[T, list[str]], tuple[T, list[str]]]
"""Returns a list of human-readable problems; empty list means the object is accepted."""


_VALIDATE: ContextVar[bool] = ContextVar("mmf_validate", default=True)


@contextmanager
def validators_off() -> Iterator[None]:
    """The validators-off ablation (protocol condition L-): inside this block `generate` accepts the first answer
    that parses against its JSON schema. No semantic validator, no salvage, no retry for content. The grammar and
    the deterministic checks outside `generate` (ingestion audit, empty-stage stops) still apply."""
    token = _VALIDATE.set(False)
    try:
        yield
    finally:
        _VALIDATE.reset(token)


def validating() -> bool:
    return _VALIDATE.get()


class GenerationFailedError(RuntimeError):
    def __init__(self, stage: str, problems: list[str], attempts: int, record: LLMCallRecord | None = None) -> None:
        super().__init__(f"{stage}: no valid output after {attempts} attempts; last problems: {problems}")
        self.stage, self.problems, self.attempts, self.record = stage, problems, attempts, record


class StageInputError(RuntimeError):
    """A stage's input is unusable (e.g. Component A extracted no variables). Raised instead of letting an
    empty input flow downstream, where a model would fill the gap with something ungrounded."""

    def __init__(self, stage: str, problems: list[str]) -> None:
        super().__init__(f"{stage}: {'; '.join(problems)}")
        self.stage, self.problems = stage, problems


def generate(
    client: LLMClient,
    prompt: Prompt,
    user_text: str,
    output_model: type[T],
    *,
    stage: str,
    seed: int,
    temperature: float,
    validators: list[Validator[T]] | None = None,
    max_retries: int = 3,
    log_dir: Path | None = None,
    salvage: Salvage[T] | None = None,
    history: list[dict[str, str]] | None = None,
) -> tuple[T, LLMCallRecord]:
    """Generate, validate, and re-prompt with the problems up to `max_retries` times.

    If `salvage` is given and the final attempt still fails validation, the offending items are
    pruned by `salvage`; the pruned output is accepted only if it then passes every validator, and
    the dropped items are recorded in the transcript and the call record (`dropped`). Retained
    items are therefore always validator-clean; nothing is silently repaired.

    `history` (earlier turns of the conversation, e.g. a reasoning turn) is sent before every attempt and logged.
    """
    validators = validators or []
    if not _VALIDATE.get():
        validators, salvage = [], None
    schema = output_model.model_json_schema()
    log_path = _log_path(log_dir, stage)
    transcript: list[dict[str, object]] = []
    user = user_text
    problems: list[str] = []

    for attempt in range(1, max_retries + 2):
        if history:
            resp = client.complete_json(
                prompt.system, user, schema, seed=seed, temperature=temperature, history=history
            )
        else:  # clients written before two-turn calls take no `history`
            resp = client.complete_json(prompt.system, user, schema, seed=seed, temperature=temperature)
        entry: dict[str, object] = {
            "attempt": attempt,
            "user": user,
            "response": resp.text,
            "usage": resp.usage,
        }
        if resp.truncated:
            # A runaway generation (e.g. thousands of claims) is cut at the output cap instead of running for days.
            obj = None
            problems = [
                "output was cut off at the output-length limit; return a much shorter answer: keep only the "
                "most important items and do not repeat or enumerate exhaustively"
            ]
        else:
            try:
                obj = output_model.model_validate_json(resp.text)
                problems = [p for v in validators for p in v(obj)]
            except (ValidationError, json.JSONDecodeError) as e:
                obj = None
                problems = [f"output did not parse as {output_model.__name__}: {e}"]
        entry["problems"] = problems
        dropped: list[str] = []
        if obj is not None and problems and salvage is not None and attempt == max_retries + 1:
            pruned, dropped = salvage(obj, problems)
            remaining = [p for v in validators for p in v(pruned)]
            if dropped and not remaining:
                obj, problems = pruned, []
                entry["salvaged"] = dropped
                log.warning(
                    "%s attempt %d accepted after dropping %d item(s): %s", stage, attempt, len(dropped), dropped
                )
        transcript.append(entry)
        if log_path:
            log_path.write_text(
                json.dumps(
                    {
                        "stage": stage,
                        "prompt": prompt.name,
                        "system": prompt.system,
                        **({"history": history} if history else {}),
                        "transcript": transcript,
                    },
                    indent=2,
                )
            )
        if obj is not None and not problems:
            record = _record(stage, prompt, client, seed, temperature, attempt, True, log_path, dropped)
            return obj, record
        log.warning("%s attempt %d rejected: %s", stage, attempt, problems[:3])
        user = (
            user_text
            + "\n\nYour previous answer was rejected for these reasons; fix ALL of them:\n- "
            + "\n- ".join(problems)
        )
        # Earlier problems too: shown only the latest, the model fixes one and reintroduces another (2026-11-11,
        # smoke D: unused outcome subtypes and an unused derived variable alternated across all four attempts).
        earlier = [p for p in dict.fromkeys(p for e in transcript[:-1] for p in e["problems"]) if p not in problems]  # type: ignore[attr-defined]
        if earlier:
            user += "\n\nEarlier answers were also rejected for these reasons; do not reintroduce them:\n- " + (
                "\n- ".join(earlier)
            )

    record = _record(stage, prompt, client, seed, temperature, max_retries + 1, False, log_path)
    raise GenerationFailedError(stage, problems, max_retries + 1, record)


def reason(
    client: LLMClient,
    prompt: Prompt,
    user_text: str,
    *,
    stage: str,
    seed: int,
    temperature: float,
    log_dir: Path | None = None,
) -> tuple[str, LLMCallRecord]:
    """The free-text reasoning turn of a two-turn call. A reply cut off at the output cap is kept: it is context
    for the JSON turn, which is validated on its own."""
    resp = client.complete_text(prompt.system, user_text, seed=seed, temperature=temperature)
    log_path = _log_path(log_dir, stage)
    if log_path:
        log_path.write_text(
            json.dumps(
                {
                    "stage": stage,
                    "prompt": prompt.name,
                    "system": prompt.system,
                    "transcript": [
                        {"attempt": 1, "user": user_text, "response": resp.text, "usage": resp.usage, "problems": []}
                    ],
                    "truncated": resp.truncated,
                },
                indent=2,
            )
        )
    if not resp.text.strip():
        raise GenerationFailedError(stage, ["empty reasoning"], 1)
    return resp.text, _record(stage, prompt, client, seed, temperature, 1, True, log_path)


def _log_path(log_dir: Path | None, stage: str) -> Path | None:
    if log_dir is None:
        return None
    log_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    return log_dir / f"{ts}_{stage}.json"


def _record(
    stage: str,
    prompt: Prompt,
    client: LLMClient,
    seed: int,
    temperature: float,
    attempts: int,
    ok: bool,
    log_path: Path | None,
    dropped: list[str] | None = None,
) -> LLMCallRecord:
    return LLMCallRecord(
        stage=stage,
        prompt_name=prompt.name,
        prompt_sha256=prompt.sha256,
        model=client.model,
        model_digest=client.model_digest(),
        seed=seed,
        temperature=temperature,
        attempts=attempts,
        ok=ok,
        log_file=str(log_path) if log_path else "",
        dropped=dropped or [],
    )


def make_client(
    backend: str,
    model: str,
    *,
    ollama_host: str,
    num_ctx: int,
    max_output_tokens: int = 8192,
    allow_cloud: bool = False,
    api_key: str | None = None,
    api_base_url: str | None = None,
    effort: str | None = None,
) -> LLMClient:
    if backend == "ollama":
        from mmf.llm.ollama import OllamaClient

        return OllamaClient(model, host=ollama_host, num_ctx=num_ctx, max_output_tokens=max_output_tokens)
    if backend == "openai_compatible":
        if not allow_cloud:
            raise PermissionError(
                "backend 'openai_compatible' sends documents to an external service; set allow_cloud: true "
                "in the run config (institutional credentials only) to proceed"
            )
        from mmf.llm.openai import OpenAICompatibleClient

        return OpenAICompatibleClient(
            model, api_key=api_key, base_url=api_base_url, max_output_tokens=max_output_tokens
        )
    if backend == "claude_code":
        if not allow_cloud:
            raise PermissionError(
                "backend 'claude_code' sends documents to Anthropic through the logged-in Claude Code seat; set "
                "allow_cloud: true in the run config (institutional seat only) to proceed"
            )
        from mmf.llm.claude_code import ClaudeCodeClient

        return ClaudeCodeClient(model, effort=effort)
    raise ValueError(f"unknown backend {backend!r}")
