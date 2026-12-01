"""Run configuration and environment settings."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from mmf.tuning import Tuning, load_tuning

Backend = Literal["ollama", "openai_compatible", "claude_code"]
SourceRole = Literal["case", "denominator", "reference"]


class Settings(BaseSettings):
    """Host settings and (optional) cloud API credentials.

    Read ONLY from explicit environment variables prefixed MMF_; no key file is loaded
    automatically. Cloud credentials must belong to the project (institutional), never a
    personal account, and are used only when a RunConfig sets `allow_cloud: true`.
    """

    model_config = SettingsConfigDict(env_prefix="MMF_", extra="ignore")
    ollama_host: str = "http://localhost:11434"
    api_key: str | None = None
    api_base_url: str | None = None  # OpenAI-compatible endpoint (institutional gateway, Azure, etc.)


class SourceSpec(BaseModel):
    id: str = Field(description="Slug used in VariableRef.source_id.")
    path: Path
    title: str | None = None
    llm_extract: bool = Field(
        default=True,
        description="Run the LLM enrichment pass (pass 2). False = deterministic pass only; use for "
        "tabular codebooks where the deterministic parser is complete, or to save time.",
    )
    denominator: bool = Field(
        default=False,
        description="True if this source's records are the population at risk (e.g. one record per live birth), so "
        "a rate model can use the count of its records per stratum as the denominator.",
    )
    population: str | None = Field(
        default=None,
        description="Who the records cover (e.g. 'infant deaths only; no births'). Shown to Component C so it can "
        "tell which sources can supply incidence denominators.",
    )
    roles: list[SourceRole] = Field(
        default_factory=list,
        description="What the source can play in a design: 'case' (a case series: outcomes come only from case "
        "sources), 'denominator' (the population at risk), 'reference' (exposure prevalence in the general "
        "population; never an outcome). Empty = a lookup list, not a dataset. `denominator: true` implies "
        "'denominator'.",
    )
    unit: str | None = Field(default=None, description="What one record is (e.g. 'one live birth').")
    years: str | None = Field(default=None, description="Period covered, as documented by the investigator.")
    period: tuple[int, int] | None = Field(
        default=None,
        description="First and last calendar year of the data held. Years outside it never exclude an idea: C3 "
        "records them as years to acquire (`years_to_acquire`). None = unknown; nothing is recorded.",
    )
    geography: str | None = Field(default=None, description="Geographic detail available, including none.")
    linkage: str | None = Field(default=None, description="What the records can be linked to, if anything.")
    weight_variable: str | None = Field(
        default=None, description="Survey weight that every prevalence from this source must use (e.g. WTANAL)."
    )
    missing: str | None = Field(default=None, description="How missing and don't-know answers are coded and handled.")

    @model_validator(mode="after")
    def _denominator_role(self) -> SourceSpec:
        if self.denominator and "denominator" not in self.roles:
            self.roles = [*self.roles, "denominator"]
        self.denominator = "denominator" in self.roles
        return self


class LiteratureConfig(BaseModel):
    """Stage C-L, the literature check between C3 and C4: gaps the retrieved literature already answers are dropped
    before the shortlist. Off when the block is absent (earlier runs keep their cache keys)."""

    pubmed: bool = True
    europepmc: bool = True
    google: bool = Field(
        default=True,
        description="Google in a Chrome window you start with a debug port (see mmf/literature/google_chrome.py); "
        "needs `uv sync --extra browser`.",
    )
    google_port: int = 9222
    n_lit: int = Field(default=20, description="Records per PubMed or Europe PMC query.")
    n_web: int = Field(default=10, description="Results per Google search.")
    max_records: int = Field(default=60, description="Records shown to the model per gap (reviews first).")
    drop_answered: bool = Field(default=True, description="False: answered gaps stay, flagged (not recommended).")


class RunConfig(BaseModel):
    """Everything that determines a run's outputs. Its sha256 is part of the run id."""

    tuning: Path | None = Field(
        default=None,
        description="The project's tuning folder (goals, assumptions, designs, examples, checks, papers; see "
        "`mmf init`). None = the package defaults.",
    )
    ground_truth: list[Path] = Field(
        default_factory=list,
        description="Ground-truth papers (established findings) besides those in the tuning folder's "
        "papers/ground_truth/. Novelty and prior art are measured against them.",
    )
    future_directions: list[Path] = Field(
        default_factory=list,
        description="Papers whose open questions steer ideation (C1) and importance (C4), besides those in the "
        "tuning folder's papers/future_directions/. Never counted as prior art.",
    )
    manuscripts: list[Path] = Field(
        default_factory=list, description="Older name for `ground_truth`; read as ground-truth papers."
    )
    codebooks: list[SourceSpec]
    backend: Backend = "ollama"
    model: str = "qwen2.5:14b"
    allow_cloud: bool = Field(
        default=False,
        description="Must be true to use a non-local backend. Documents then leave the machine; "
        "only institutional credentials may be used and restricted documents must not be sent.",
    )
    effort: str | None = Field(
        default=None,
        description="claude_code backend only: the CLI's --effort level (low, medium, high, xhigh, max); "
        "None = the CLI default.",
    )
    seed: int = 0
    temperature: float = 0.0
    num_ctx: int = Field(default=32768, description="Context window to request from Ollama.")
    chunk_tokens: int = Field(default=12000, description="Max approx tokens per document chunk.")
    max_output_tokens: int = Field(
        default=8192,
        description="Hard cap on tokens generated per LLM call; a cut-off answer is rejected and re-prompted.",
    )
    max_retries: int = Field(default=3, description="Re-prompts after a validation failure.")
    c_mode: Literal["ideate", "legacy"] = Field(
        default="ideate",
        description="How `mmf run` finds gaps. 'ideate': C0-C5 (inventory, ideas by design, dedupe, grounding, "
        "scoring), then the investigator ticks gaps in review_C_shortlist.md and D runs on those. 'legacy': the "
        "one-call Component C (C_gaps.json, `n_gaps` gaps).",
    )
    n_gaps: int = 3
    b_max_vars_per_call: int = Field(
        default=600, description="Component B maps concepts against at most this many variables per LLM call."
    )
    b_sparse: bool = Field(
        default=True,
        description="B asks the model only for real mappings and writes the 'none' rows in code (most of B's output "
        "used to be 'none' rows). False = the model writes every (concept, source) row, as before 2026-11-25.",
    )
    b_max_mappings_per_call: int = Field(
        default=50,
        description="Component B asks for at most this many concept x source mappings per LLM call (~100 output "
        "tokens each), so a long concept list cannot hit max_output_tokens.",
    )
    validators: bool = Field(
        default=True,
        description="False = the validators-off ablation (protocol condition L-): every model answer is accepted on "
        "first parse, with no semantic validator, salvage or content retry. It also turns the B cross-check off. "
        "The JSON grammar and the ingestion audit stay on. Never use its output as a result.",
    )
    papers_only: list[str] = Field(
        default_factory=list,
        description="If set, only the papers with these file names are used (from the tuning folder and the "
        "config). For single-paper runs (the protocol's recovery metric).",
    )
    b_crosscheck: bool = Field(
        default=True,
        description="Run the embedding cross-check on Component B's mappings (flags only; never changes B). "
        "Set false for the validators-off (L-) ablation.",
    )
    embed_model: str = Field(default="mxbai-embed-large", description="Local Ollama embedding model for B's check.")
    b_check_top_k: int = Field(default=10, description="An LLM mapping agrees if its variable is in the top k.")
    b_check_miss_threshold: float = Field(
        default=0.65,
        description="Cosine similarity at or above which a 'none' mapping with a strong embedding candidate is "
        "flagged as a possible miss. Provisional; see docs/architecture.md for its calibration.",
    )
    c_inventory_block_vars: int = Field(
        default=150, description="C0 summarizes at most this many consecutive variables per call into domains."
    )
    c_ideation_model: str | None = Field(
        default=None, description="Local model for C1 idea generation only; null = `model`."
    )
    c_ideation_temperature: float = Field(
        default=0.9,
        description="C1 samples at this temperature (other stages use `temperature`); diversity is the point of C1.",
    )
    c_ideation_seeds: list[int] = Field(default=[0, 1, 2], description="One C1 call per (lens, seed).")
    c_ideas_per_call: int = Field(default=5, description="Ideas requested from each C1 call.")
    c_min_new_ideas: int = Field(
        default=2, description="Each C1 call must return at least this many ideas built on a domain no manuscript uses."
    )
    c_domain_match_threshold: float = Field(
        default=0.70,
        description="Cosine similarity at or above which a case-series domain and a population-reference domain are "
        "shown to C1 as a possible cross-role comparison. Provisional: chosen 2026-11-16 by inspecting the SUID "
        "inventory (55 pairs at 0.70; noise below about 0.65).",
    )
    c_dedupe_threshold: float = Field(
        default=0.93,
        description="C2: ideas whose question embeddings reach this cosine join one group. Provisional; calibrated "
        "on the SUID pool, where true repeats score 0.94-0.99 and the closest distinct pair 0.926 "
        "(docs/plans/2026-11-12-c-redesign.md).",
    )
    c_ground_vars_per_source: int = Field(
        default=15, description="C3: nearest variables offered per role-bearing source (embedding search)."
    )
    c_ground_vars_per_domain: int = Field(
        default=8, description="C3: nearest variables offered from each inventory domain the idea cites."
    )
    c_reason_temperature: float = Field(
        default=0.7, description="C3 reasoning turn (free text); the JSON turn uses `temperature`."
    )
    c_shortlist: int = Field(
        default=10, description="C4: gaps shortlisted for the investigator (the tuning's shortlist.size overrides it)."
    )
    c_min_importance: int = Field(default=3, description="C4: gaps rated below this importance (1-5) are filtered out.")
    c_shortlist_max_similarity: float = Field(
        default=0.85,
        description="C4: a gap is skipped if its statement is at least this similar to one already shortlisted. "
        "Provisional.",
    )
    c_reference_ideas: list[str] = Field(
        default_factory=list,
        description="Older place for the tuning folder's importance_anchors.md (ideas the investigator judged "
        "important, shown to the C4 importance rating for calibration). Set one or the other, not both.",
    )
    literature: LiteratureConfig | None = Field(
        default=None, description="The literature check (stage C-L); None = not run."
    )
    out_dir: Path = Path("runs")
    cache_dir: Path = Path(".cache/documents")

    @model_validator(mode="after")
    def _ablation(self) -> RunConfig:
        if not self.validators:
            self.b_crosscheck = False
        return self

    @classmethod
    def from_yaml(cls, path: Path | str) -> RunConfig:
        """Load a config. `extends: other.yaml` (a path relative to this file) loads that config first and
        overrides its top-level keys with this file's, so a variant states only what differs."""
        return cls.model_validate(_load_yaml(Path(path).resolve(), frozenset()))

    def sha256(self) -> str:
        return hashlib.sha256(self.model_dump_json(exclude={"out_dir", "cache_dir"}).encode()).hexdigest()

    def load_tuning(self) -> Tuning:
        """The tuning folder merged with the package defaults, checked against this config."""
        t = load_tuning(self.tuning)
        if t.anchors and self.c_reference_ideas:
            raise ValueError(
                "importance anchors are set both in the tuning folder (importance_anchors.md) and in the config "
                "(c_reference_ideas); keep one"
            )
        return t

    def papers(self, tuning: Tuning) -> tuple[list[Path], list[Path]]:
        """(ground truth, future directions): the tuning folder's papers first, then the config's, without repeats.
        Each paper's file stem names its A stage, so stems must be unique."""
        gt = list(dict.fromkeys([*tuning.ground_truth, *self.ground_truth, *self.manuscripts]))
        fd = [p for p in dict.fromkeys([*tuning.future_directions, *self.future_directions]) if p not in gt]
        if self.papers_only:
            missing = sorted(set(self.papers_only) - {p.name for p in [*gt, *fd]})
            if missing:
                raise ValueError(f"papers_only names files that are not among the papers: {missing}")
            gt = [p for p in gt if p.name in self.papers_only]
            fd = [p for p in fd if p.name in self.papers_only]
        stems = [paper_id(p) for p in [*gt, *fd]]
        clash = sorted({s for s in stems if stems.count(s) > 1})
        if clash:
            raise ValueError(f"papers share a name and would overwrite each other's A output: {clash}")
        return gt, fd


def _load_yaml(path: Path, seen: frozenset[Path]) -> dict[str, object]:
    if path in seen:
        raise ValueError(f"config {path}: `extends` forms a loop")
    data: dict[str, object] = yaml.safe_load(path.read_text()) or {}
    base = data.pop("extends", None)
    if base is None:
        return data
    return {**_load_yaml((path.parent / str(base)).resolve(), seen | {path}), **data}


def paper_id(path: Path) -> str:
    """The id of a paper's A stage and output file (A_<id>.json)."""
    return path.stem.replace(" ", "_")[:40]
