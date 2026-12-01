"""The literature check (stage CL): search results, the model's verdict, and what the run did with each gap."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

REVIEW_TYPES = ("meta-analysis", "systematic review", "review")


class LitRecord(BaseModel):
    """One search hit. `id` is stable across engines when the paper is the same: PMID, else DOI, else URL."""

    id: str = Field(description="pmid:<n>, doi:<doi>, or url:<url>.")
    engine: str
    title: str
    text: str = Field(default="", description="Abstract (PubMed, Europe PMC) or result snippet (Google).")
    url: str = ""
    year: str = ""
    journal: str = ""
    pmid: str | None = None
    doi: str | None = None
    pub_types: list[str] = Field(default_factory=list)

    @property
    def is_review(self) -> bool:
        types = " ".join(self.pub_types).lower()
        return any(t in types for t in REVIEW_TYPES[:2])

    def link(self) -> str:
        if self.pmid:
            return f"https://pubmed.ncbi.nlm.nih.gov/{self.pmid}/"
        if self.doi:
            return f"https://doi.org/{self.doi}"
        return self.url


class SearchSnapshot(BaseModel):
    """What one engine returned for one query, saved so a rerun reads the same evidence instead of searching."""

    engine: str
    query: str
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    total: int | None = Field(default=None, description="The engine's total hit count, if it reports one.")
    results: list[LitRecord] = Field(default_factory=list)
    note: str = ""


class Verdict(StrEnum):
    ANSWERED = "answered"
    PARTLY_ANSWERED = "partly_answered"
    OPEN = "open"


class LitQueries(BaseModel):
    """The model's search queries for one gap (C-L step 1)."""

    exposure_terms: list[str] = Field(description="Words that name the exposure or comparison, e.g. 'smoking'.")
    outcome_terms: list[str] = Field(description="Words that name the outcome, e.g. 'SUID', 'sudden infant death'.")
    pubmed: list[str] = Field(description="2-4 PubMed queries (PubMed syntax allowed: AND, OR, quotes, [tiab]).")
    web: list[str] = Field(description="2 plain-language web searches a curious non-specialist would type.")


class Evidence(BaseModel):
    record_id: str = Field(description="The id of a retrieved record, exactly as listed (pmid:..., doi:..., url:...).")
    quote: str = Field(description="Verbatim words from that record's title or text (no paraphrase).")
    bears_on: str = Field(description="What part of the question this record answers or addresses.")


class LitJudgement(BaseModel):
    """The model's reading of the retrieved records for one gap (C-L step 3)."""

    verdict: Verdict = Field(
        description="answered: the retrieved records already answer the question as posed (same exposure, outcome "
        "and population; a new study would mostly repeat them). partly_answered: the main association is known "
        "but the specific angle (subgroup, time axis, data source, design) is not. open: no retrieved record "
        "answers it."
    )
    evidence: list[Evidence] = Field(
        description="The records that answer or partly answer the question, with verbatim quotes; [] if open."
    )
    what_is_known: str = Field(description="One or two sentences: what the literature already establishes.")
    what_remains_open: str = Field(description="What the question would add beyond it; empty if answered.")


class GapLiterature(BaseModel):
    """The result of the literature check for one gap."""

    gap_id: str
    statement: str
    queries: LitQueries | None = None
    searched: list[str] = Field(default_factory=list, description="engine: query, for every search run.")
    n_records: int = 0
    n_reviews: int = Field(default=0, description="Retrieved meta-analyses and systematic reviews.")
    judgement: LitJudgement | None = None
    citations: list[LitRecord] = Field(default_factory=list, description="The records cited as evidence.")
    error: str = ""

    @property
    def verdict(self) -> Verdict | None:
        return self.judgement.verdict if self.judgement else None


class LiteratureCheck(BaseModel):
    engines: list[str]
    results: list[GapLiterature] = Field(default_factory=list)

    def dropped(self) -> list[GapLiterature]:
        return [r for r in self.results if r.verdict == Verdict.ANSWERED]

    def kept_ids(self) -> set[str]:
        return {r.gap_id for r in self.results if r.verdict != Verdict.ANSWERED}
