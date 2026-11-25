"""Provenance for one pipeline run."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field


class InputRecord(BaseModel):
    path: str
    sha256: str
    role: str = Field(description="manuscript | codebook")


class Session(BaseModel):
    """The code and tuning one invocation ran with. A run directory usually spans several invocations."""

    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    mmf_version: str
    git_commit: str = Field(default="", description="Commit of the MMF source tree; empty outside a git checkout.")
    git_dirty: bool = Field(default=False, description="True if tracked source files had uncommitted changes.")
    tuning_sha256: str = ""


class LLMCallRecord(BaseModel):
    stage: str
    prompt_name: str
    prompt_sha256: str
    model: str
    model_digest: str | None
    seed: int
    temperature: float
    attempts: int
    ok: bool
    log_file: str
    dropped: list[str] = Field(
        default_factory=list,
        description="Items removed on the final attempt because they failed a validator (salvage); empty if none.",
    )
    normalized: list[str] = Field(
        default_factory=list,
        description="Deterministic corrections applied to accepted output (e.g. unused outcome subtypes cleared).",
    )


class RunManifest(BaseModel):
    run_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    mmf_version: str
    config_sha256: str
    backend: str
    allow_cloud: bool = False
    model: str
    seed: int
    temperature: float
    inputs: list[InputRecord] = Field(default_factory=list)
    calls: list[LLMCallRecord] = Field(default_factory=list)
    tuning_source: str = Field(default="", description="The tuning folder of the run (or 'package defaults').")
    tuning_sha256: str = Field(default="", description="sha256 of the run's tuning (tuning.json in the run dir).")
    validators: bool = Field(
        default=True, description="False = the validators-off ablation (L-): answers were accepted on first parse."
    )
    sessions: list[Session] = Field(
        default_factory=list, description="One entry each time the code version or the tuning of the run changed."
    )
    stage_hashes: dict[str, str] = Field(default_factory=dict, description="stage -> sha256 of its inputs (cache key).")
    warnings: list[str] = Field(
        default_factory=list, description="Non-fatal quality warnings (e.g. no study design extracted)."
    )
