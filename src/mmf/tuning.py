"""The project's tuning folder: everything an investigator brings to a run that is not data or code.

A tuning folder holds the scientific primer, the investigator's goals and assumptions, the study designs C1 and C3
work through, the ideas judged important (C4 calibration), the wording examples shown in prompts, which optional
checks run, and the papers: ground truth (established findings; novelty and prior art are measured against them)
and future directions (open questions that steer ideation). `mmf init` writes a template; every file and key is
optional and falls back to the package defaults in `mmf/tuning_defaults/`.

Tuning values are filled into reserved prompt slots (`$tuning_*`, `$example_*`, `$check_*`, `$opt_*`) before a
prompt is hashed, so the prompt hash identifies the text the model actually saw, and a project whose tuning
reproduces an earlier prompt keeps that prompt's caches. The three source roles (case series, denominator,
population reference) and their checks are the method itself and stay in code (`mmf.components.roles`).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

ROLES = ("case", "denominator", "reference")
PAPER_SUFFIXES = {".pdf", ".docx", ".md", ".txt"}
DEFAULTS: Traversable = resources.files("mmf") / "tuning_defaults"
FILES = ("tuning.yaml", "primer.md", "goals.md", "assumptions.md", "importance_anchors.md", "designs.yaml")


class Examples(BaseModel):
    """Short phrases shown as examples inside prompts. Each one steers the model; editing one re-runs its stage."""

    concept: str = Field(description="A: a concept named in plain domain terms.")
    operationalization: str = Field(description="A: how a manuscript measured or derived a concept.")
    domain_summary: str = Field(description="C0: what one topic domain of a data dictionary records.")
    population_at_risk: str = Field(
        description="Old C: appended to 'the population at risk', e.g. ' (births)'; may be empty."
    )
    outcome_events: str = Field(description="Old C: the events a case-only source records, e.g. 'deaths'.")
    derived_concept: str = Field(description="Old C: a concept computed from several variables.")
    frameworks: str = Field(description="Old C: the manuscripts' own frameworks.")
    outcome_event: str = Field(description="D: the variable that records the event studied.")
    time_axis: str = Field(description="D: a variable giving the time axis.")
    derived_formula: str = Field(description="D: a quantity computed from several documented variables.")


class SchemaExamples(BaseModel):
    """Examples inside the field descriptions of D's Strategy schema (the model sees them with the JSON schema)."""

    outcome_definition: str = Field(description="How an outcome is defined from its variable, e.g. 'codes, levels'.")
    outcome_subtypes: str = Field(description="A list of outcome codes analysed separately, written as a list.")
    derived_concept: str = Field(description="A quantity computed from several documented variables.")
    derived_formula: str = Field(description="Its formula over variable names.")
    time_scale: str = Field(description="A time axis for time-to-event models.")


class Checks(BaseModel):
    """Optional design checks, enforced in code (C3) and stated in the prompts (C1, C3)."""

    survey_weight_required: bool = Field(
        default=True, description="A prevalence from a population reference must use its declared survey weight."
    )
    no_rate_wording_without_denominator: bool = Field(
        default=True, description="A design without a denominator source may not use rate words (`rate_words`)."
    )
    rate_words: list[str] = Field(default=["incidence", "risk", "risks"])
    years_not_a_limitation: bool = Field(
        default=False,
        description="The years a source holds are not a limitation (more can be acquired): a not-groundable "
        "verdict may not rest on them, and the prompts say so. Years outside a source's period are always "
        "recorded as years to acquire.",
    )

    def rate_pattern(self) -> re.Pattern[str]:
        return re.compile(r"\b(" + "|".join(re.escape(w) for w in self.rate_words) + r")\b", re.IGNORECASE)


# The checks as they were before the tuning folder existed (all on). Stage keys include the checks only when they
# differ from these, so runs made before the tuning folder keep their caches.
LEGACY_CHECKS = Checks(
    survey_weight_required=True, no_rate_wording_without_denominator=True, years_not_a_limitation=True
)


class ShortlistTuning(BaseModel):
    size: int | None = Field(default=None, description="Gaps shortlisted by C4; null = the config's c_shortlist.")
    pick: int = Field(default=5, description="How many the investigator picks from the shortlist (review file).")


class Design(BaseModel):
    """One C1/C3 study design: an instruction and the source roles it needs."""

    instruction: str
    needs: dict[str, int] = Field(default_factory=dict, description="role -> minimum number of sources")
    min_sources: int = 1

    @field_validator("needs")
    @classmethod
    def _roles(cls, v: dict[str, int]) -> dict[str, int]:
        bad = [r for r, n in v.items() if r not in ROLES or n < 0]
        if bad:
            raise ValueError(f"needs: roles must be {ROLES} with counts >= 0; got {bad}")
        return v


class Tuning(BaseModel):
    source: str = Field(default="package defaults", description="The folder this tuning was loaded from.")
    primer: str
    goals: str = ""
    assumptions: str = ""
    reviewer: str
    importance_scale: str
    examples: Examples
    schema_examples: SchemaExamples
    checks: Checks = Checks()
    shortlist: ShortlistTuning = ShortlistTuning()
    anchors: list[str] = Field(default_factory=list, description="Ideas the investigator judged important (C4).")
    designs: dict[str, Design]
    ground_truth: list[Path] = Field(default_factory=list)
    future_directions: list[Path] = Field(default_factory=list)

    def sha256(self) -> str:
        """Hash of everything that steers the model (not the folder or the paper paths; papers are inputs)."""
        dump = self.model_dump_json(exclude={"source", "ground_truth", "future_directions"})
        return hashlib.sha256(dump.encode()).hexdigest()

    def slots(self, directions: bool = False) -> dict[str, str]:
        """The values of the reserved prompt slots. `directions`: future-directions papers are in use."""
        c = self.checks
        investigator = ""
        if self.goals:
            investigator += f"\n\nThe investigator's goals for this research:\n{self.goals}"
        if self.assumptions:
            investigator += f"\n\nThe investigator's assumptions (take them as given):\n{self.assumptions}"
        out = {
            "tuning_primer": self.primer,
            "tuning_investigator": investigator,
            "tuning_investigator_rules": (
                f"\n- Take the investigator's assumptions as given:\n{self.assumptions}" if self.assumptions else ""
            ),
            "tuning_reviewer": self.reviewer,
            "tuning_importance_scale": self.importance_scale,
            "opt_directions": (
                "\n\nWhat the future-directions papers ask for (open questions, limitations, future work):\n$directions"
                if directions
                else ""
            ),
            "opt_fd_claims": (
                "\n\nClaims from the future-directions papers (they may support the idea; they are not prior art):"
                "\n$fd_claims"
                if directions
                else ""
            ),
        }
        out |= {f"example_{k}": v for k, v in self.examples.model_dump().items()}
        flags = {
            "weight": c.survey_weight_required,
            "years": c.years_not_a_limitation,
            "rate": c.no_rate_wording_without_denominator,
        }
        out |= {slot: on if flags[flag] else off for slot, (flag, on, off) in CHECK_TEXT.items()}
        return out


# slot -> (check, text when on, text when off). The "on" texts are the SUID wording from before the tuning folder.
CHECK_TEXT: dict[str, tuple[str, str, str]] = {
    "check_weight_ideas": ("weight", " (using their survey weight)", ""),
    "check_years_ideas": (
        "years",
        " Years a source does not hold yet can be acquired, so never avoid a question because of them.",
        "",
    ),
    "check_rate_ground": (
        "rate",
        " A design without a denominator source cannot estimate incidence, rates or risk: it compares proportions or "
        "odds among cases.",
        "",
    ),
    "check_years_ground": (
        "years",
        " The years listed for each source are the years held now; more years of every source can be acquired, so "
        "years not held are never a reason the question cannot be answered. Name the years that would have to be "
        "acquired.",
        " The years listed for each source are the years it covers.",
    ),
    "check_weight_ground": ("weight", " A prevalence from a population reference needs its survey weight.", ""),
    "check_years_verdict": ("years", " The years held never count against it.", ""),
    "check_years_answer": ("years", " The years held are never such a reason.", ""),
    "check_rate_answer": ("rate", " Use proportions or odds among cases unless a denominator source is used.", ""),
    "check_years_period": ("years", ", even beyond the years held (those will be acquired)", ""),
    "check_weight_answer": ("weight", ", including the survey weight of each population reference used", ""),
}

_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_PLACEHOLDER = re.compile(r"\$(?:[A-Za-z_{])")


def clean(text: str) -> str:
    """Drop <!-- guidance --> comments, normalise line ends and trim."""
    return _COMMENT.sub("", text.replace("\r\n", "\n")).strip()


def _read(folder: Path | None, name: str) -> str:
    if folder is not None and (folder / name).is_file():
        return (folder / name).read_text(encoding="utf-8")
    return (DEFAULTS / name).read_text(encoding="utf-8")


def _bullets(text: str) -> list[str]:
    return [line[2:].strip() for line in clean(text).splitlines() if line.startswith("- ") and line[2:].strip()]


def _papers(folder: Path | None, kind: str, order: list[str]) -> list[Path]:
    if folder is None or not (folder / "papers" / kind).is_dir():
        if order:
            raise ValueError(f"tuning.yaml lists papers.{kind} but there is no papers/{kind}/ folder")
        return []
    d = folder / "papers" / kind
    found = sorted(
        p.name
        for p in d.iterdir()
        if p.is_file() and p.suffix.lower() in PAPER_SUFFIXES and not p.name.startswith((".", "_"))
    )
    missing = [n for n in order if n not in found]
    if missing:
        raise ValueError(f"tuning.yaml papers.{kind} lists files not in {d}: {missing}")
    return [d / n for n in [*order, *(n for n in found if n not in order)]]


def _check_placeholders(obj: Any, where: str) -> None:
    if isinstance(obj, str):
        if _PLACEHOLDER.search(obj):
            raise ValueError(f"tuning {where}: '$' followed by a name is reserved for prompt placeholders")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _check_placeholders(v, f"{where}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _check_placeholders(v, f"{where}[{i}]")


def load_tuning(folder: Path | str | None = None) -> Tuning:
    """Load a tuning folder, falling back to the package defaults file by file and key by key."""
    path = Path(folder) if folder is not None else None
    if path is not None and not path.is_dir():
        raise ValueError(f"tuning folder {path} does not exist (create one with `mmf init`)")
    base = yaml.safe_load(_read(None, "tuning.yaml")) or {}
    own = (
        (yaml.safe_load((path / "tuning.yaml").read_text()) or {}) if path and (path / "tuning.yaml").is_file() else {}
    )
    unknown = set(own) - set(base) - {"papers"}
    if unknown:
        raise ValueError(f"tuning.yaml: unknown keys {sorted(unknown)}")
    merged = {k: ({**v, **own.get(k, {})} if isinstance(v, dict) else own.get(k, v)) for k, v in base.items()}
    papers = own.get("papers") or {}
    designs = yaml.safe_load(_read(path, "designs.yaml")) or {}
    data: dict[str, Any] = {
        **{k: (clean(v) if isinstance(v, str) else v) for k, v in merged.items()},
        "primer": clean(_read(path, "primer.md")),
        "goals": clean(_read(path, "goals.md")),
        "assumptions": clean(_read(path, "assumptions.md")),
        "anchors": _bullets(_read(path, "importance_anchors.md")),
        "designs": {
            k: {**v, "instruction": " ".join(str(v.get("instruction", "")).split())} for k, v in designs.items()
        },
    }
    _check_placeholders(data, "")
    if not data["designs"] or any(not d["instruction"] for d in data["designs"].values()):
        raise ValueError("designs.yaml: at least one design, each with a non-empty instruction")
    return Tuning(
        **data,
        source=str(path) if path else "package defaults",
        ground_truth=_papers(path, "ground_truth", list(papers.get("ground_truth") or [])),
        future_directions=_papers(path, "future_directions", list(papers.get("future_directions") or [])),
    )


_DEFAULT: Tuning | None = None


def default_tuning() -> Tuning:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = load_tuning(None)
    return _DEFAULT


_ACTIVE: ContextVar[tuple[Tuning, bool] | None] = ContextVar("mmf_tuning", default=None)


@contextmanager
def activated(tuning: Tuning, directions: bool = False) -> Iterator[None]:
    """Prompts loaded inside this block are filled from `tuning` (`mmf.llm.prompts.load_prompt`)."""
    token = _ACTIVE.set((tuning, directions))
    try:
        yield
    finally:
        _ACTIVE.reset(token)


def active() -> Tuning:
    cur = _ACTIVE.get()
    return cur[0] if cur else default_tuning()


def active_slots() -> dict[str, str]:
    cur = _ACTIVE.get()
    return cur[0].slots(cur[1]) if cur else default_tuning().slots()


def init_project(project: Path) -> list[Path]:
    """Write a tuning template, empty paper folders and a config skeleton. Never overwrites anything."""
    tuning = project / "tuning"
    targets = [tuning / n for n in (*FILES, "README.md")] + [project / "config.yaml"]
    existing = [p for p in targets if p.exists()]
    if existing:
        raise FileExistsError(f"refusing to overwrite: {', '.join(map(str, existing))}")
    written = []
    for name in (*FILES, "README.md"):
        tuning.mkdir(parents=True, exist_ok=True)
        (tuning / name).write_text((DEFAULTS / name).read_text(encoding="utf-8"), encoding="utf-8")
        written.append(tuning / name)
    for kind in ("ground_truth", "future_directions"):
        d = tuning / "papers" / kind
        d.mkdir(parents=True, exist_ok=True)
        (d / ".gitkeep").write_text("")
        written.append(d)
    config = (DEFAULTS / "config.template.yaml").read_text(encoding="utf-8").replace("PROJECT_DIR", str(project))
    (project / "config.yaml").write_text(config, encoding="utf-8")
    written.append(project / "config.yaml")
    return written
