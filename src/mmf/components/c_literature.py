"""Stage C-L, the literature check: is a grounded gap already answered? Runs after C3 and before C4, so a question
the literature already answers is dropped before any human sees the shortlist.

1. The model writes search queries (validated: each names the exposure and the outcome); code adds the gap statement
   itself as a layperson's web search.
2. Code searches PubMed, Europe PMC and (optionally) Google in an attached Chrome. Every response is saved as a
   snapshot, so reruns read the same evidence.
3. The model reads the retrieved records and gives a verdict. Code checks that every cited record was retrieved and
   that every quote occurs verbatim in it; `answered` needs at least one verified quote.
4. `answered` gaps are dropped (listed with their evidence); the others go on to C4.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from mmf.components.c_ideas import _checkpointed
from mmf.literature import europepmc
from mmf.literature.snapshots import SnapshotStore
from mmf.llm.base import LLMClient
from mmf.llm.prompts import load_prompt
from mmf.schemas.literature import (
    GapLiterature,
    LiteratureCheck,
    LitJudgement,
    LitQueries,
    LitRecord,
    SearchSnapshot,
    Verdict,
)
from mmf.schemas.run import LLMCallRecord
from mmf.validate.grounding import normalize

log = logging.getLogger(__name__)

PROMPTS = ("c_lit_queries", "c_lit_judge")
# Part of the stage key: bump when the search, merge or verdict rules change.
LIT_LOGIC_VERSION = "2"  # 2 (2026-11-30): Europe PMC gets the PubMed queries without field tags
MIN_QUOTE_WORDS = 5
TEXT_CHARS = 1500  # per record, in the judge's input


def prompt_hashes() -> list[str]:
    return [load_prompt(name).sha256 for name in PROMPTS]


class Question(Protocol):
    """What the check needs from a gap; GroundedGap and KnowledgeGap both qualify (design is optional)."""

    id: str
    statement: str
    rationale: str


Searcher = Callable[[str, int], SearchSnapshot]


class LitQuestion(BaseModel):
    """A question to check on its own (`mmf litcheck`): an id, the statement and, if known, its rationale."""

    id: str
    statement: str
    rationale: str = ""
    design: str = ""


def load_questions(path: Path) -> list[LitQuestion]:
    """A JSON list of {id, statement, rationale?}, or a GapSet / Grounding / SelectedGaps file ({"gaps": [...]})."""
    data = json.loads(path.read_text())
    items = data["gaps"] if isinstance(data, dict) else data
    return [LitQuestion.model_validate({k: v for k, v in x.items() if k in LitQuestion.model_fields}) for x in items]


def summary_markdown(check: LiteratureCheck, title: str) -> str:
    counts = {v: sum(r.verdict == v for r in check.results) for v in Verdict}
    lines = [
        f"# {title}",
        "",
        f"{len(check.results)} questions: "
        + ", ".join(f"{n} {v}" for v, n in counts.items())
        + f", {sum(r.judgement is None for r in check.results)} not completed. Engines: {', '.join(check.engines)}.",
        "",
        "| Id | Verdict | Records (reviews) | Question |",
        "|---|---|---|---|",
    ]
    for r in check.results:
        lines.append(f"| {r.gap_id} | {r.verdict or 'not completed'} | {r.n_records} ({r.n_reviews}) | {r.statement} |")
    lines.append("")
    for r in check.results:
        lines += [f"## {r.gap_id}: {r.verdict or 'not completed'}", "", r.statement, ""]
        lines += [x.removeprefix("- ") if x.startswith("- Literature") else x for x in gap_lines(r)]
        if r.judgement is not None:
            for ev, c in zip(r.judgement.evidence, r.citations, strict=False):
                lines.append(f'  - "{ev.quote}" ({c.id}; {ev.bears_on})')
        lines += ["", "Searches: " + ("; ".join(r.searched) or "none"), ""]
    return "\n".join(lines)


# ---- 1. queries -------------------------------------------------------------------------------------------------


def _mentions(query: str, terms: list[str]) -> bool:
    q = query.lower()
    return any(t.strip().lower() in q for t in terms if t.strip())


def query_validator(q: LitQueries) -> list[str]:
    problems = []
    if not q.exposure_terms or not q.outcome_terms:
        problems.append("give at least one exposure term and one outcome term")
    if not 2 <= len(q.pubmed) <= 4:
        problems.append(f"give 2-4 PubMed queries (got {len(q.pubmed)})")
    if not 1 <= len(q.web) <= 3:
        problems.append(f"give 2 web searches (got {len(q.web)})")
    for kind, queries in (("PubMed", q.pubmed), ("web", q.web)):
        for s in queries:
            if not _mentions(s, q.exposure_terms):
                problems.append(f"{kind} query {s!r} contains none of the exposure terms {q.exposure_terms}")
            if not _mentions(s, q.outcome_terms):
                problems.append(f"{kind} query {s!r} contains none of the outcome terms {q.outcome_terms}")
    return problems


# ---- 2. retrieval -----------------------------------------------------------------------------------------------


def merge(snapshots: Sequence[SearchSnapshot]) -> list[LitRecord]:
    """Records of all searches, deduplicated by id, in round-robin rank order (each search's 1st hit, then each
    one's 2nd, ...), so no single search fills the judge's input. A duplicate keeps the longer text."""
    by_id: dict[str, LitRecord] = {}
    order: list[str] = []
    depth = max((len(s.results) for s in snapshots), default=0)
    for i in range(depth):
        for s in snapshots:
            if i >= len(s.results):
                continue
            r = s.results[i]
            if r.id not in by_id:
                by_id[r.id] = r
                order.append(r.id)
            elif len(r.text) > len(by_id[r.id].text):
                keep = by_id[r.id]
                by_id[r.id] = r.model_copy(update={"pub_types": sorted({*keep.pub_types, *r.pub_types})})
    return [by_id[i] for i in order]


def for_judge(records: list[LitRecord], limit: int) -> list[LitRecord]:
    """Meta-analyses and systematic reviews first, then the rest in merged order, at most `limit`."""
    reviews = [r for r in records if r.is_review]
    rest = [r for r in records if not r.is_review]
    return (reviews + rest)[:limit]


def records_text(records: list[LitRecord]) -> str:
    out = []
    for r in records:
        meta = "; ".join(x for x in (r.year, ", ".join(r.pub_types[:3]), r.engine) if x)
        text = r.text if len(r.text) <= TEXT_CHARS else r.text[:TEXT_CHARS] + " [...]"
        out.append(f"[{r.id}] ({meta}) {r.title}\n{text}".rstrip())
    return "\n\n".join(out)


def search(
    queries: LitQueries,
    statement: str,
    store: SnapshotStore,
    engines: dict[str, Searcher],
    n_lit: int,
    n_web: int,
) -> tuple[list[SearchSnapshot], list[str]]:
    """Run every query on its engines through the snapshot store. Literature queries go to pubmed and europepmc,
    web searches and the statement itself to google. Returns the snapshots and the errors."""
    plan: list[tuple[str, str, int]] = []
    for q in queries.pubmed:
        if "pubmed" in engines:
            plan.append(("pubmed", q, n_lit))
        if "europepmc" in engines:
            plan.append(("europepmc", europepmc.from_pubmed(q), n_lit))
    if "google" in engines:
        plan += [("google", q, n_web) for q in [*queries.web, statement]]
    snaps, errors = [], []
    for engine, q, n in plan:
        try:
            snaps.append(store.fetch(engine, q, n, engines[engine]))
        except Exception as e:  # network, rate limit, browser: recorded, the gap is flagged as incompletely checked
            log.warning("literature search failed (%s: %s): %s", engine, q, e)
            errors.append(f"{engine}: {q!r}: {type(e).__name__}: {e}")
    return snaps, errors


# ---- 3. judgement -----------------------------------------------------------------------------------------------


def judge_validator(records: dict[str, LitRecord]) -> Callable[[LitJudgement], list[str]]:
    def check(j: LitJudgement) -> list[str]:
        problems = []
        for ev in j.evidence:
            r = records.get(ev.record_id)
            if r is None:
                problems.append(f"record {ev.record_id!r} was not retrieved; cite ids exactly as listed")
                continue
            words = len(ev.quote.split())
            if words < MIN_QUOTE_WORDS:
                problems.append(f"quote from {ev.record_id} has {words} words; copy at least {MIN_QUOTE_WORDS}")
            elif normalize(ev.quote.replace("[...]", "")) not in normalize(f"{r.title} {r.text}"):
                problems.append(
                    f"quote {ev.quote[:80]!r} does not occur verbatim in {ev.record_id}; copy its words exactly"
                )
        if j.verdict != Verdict.OPEN and not j.evidence:
            problems.append(f"verdict {j.verdict} needs evidence: the records that answer it, with quotes")
        if j.verdict == Verdict.PARTLY_ANSWERED and not j.what_remains_open.strip():
            problems.append("partly_answered: say what remains open")
        if not j.what_is_known.strip():
            problems.append("say what the records establish (what_is_known)")
        return problems

    return check


# ---- the stage --------------------------------------------------------------------------------------------------


def check_gaps(
    gaps: Sequence[Question],
    client: LLMClient,
    store: SnapshotStore,
    engines: dict[str, Searcher],
    *,
    n_lit: int,
    n_web: int,
    max_records: int,
    seed: int,
    temperature: float,
    max_retries: int,
    log_dir: Path | None,
    checkpoint_dir: Path | None,
    salt: str,
) -> tuple[LiteratureCheck, list[LLMCallRecord]]:
    qp, jp = load_prompt("c_lit_queries"), load_prompt("c_lit_judge")
    out = LiteratureCheck(engines=sorted(engines))
    records_out: list[LLMCallRecord] = []
    kw = dict(
        checkpoint_dir=checkpoint_dir,
        salt=salt,
        seed=seed,
        temperature=temperature,
        max_retries=max_retries,
        log_dir=log_dir,
    )
    for g in gaps:
        res = GapLiterature(gap_id=g.id, statement=g.statement)
        try:
            queries, rec = _checkpointed(
                client,
                qp,
                qp.render(statement=g.statement, rationale=g.rationale, design=getattr(g, "design", "") or "-"),
                LitQueries,
                stage=f"C_lit_queries_{g.id}",
                validator=query_validator,
                **kw,  # type: ignore[arg-type]
            )
            records_out += [rec] if rec else []
            res.queries = queries
            snaps, errors = search(queries, g.statement, store, engines, n_lit, n_web)
            res.searched = [f"{s.engine}: {s.query} ({s.total if s.total is not None else '?'} hits)" for s in snaps]
            merged = merge(snaps)
            shown = for_judge(merged, max_records)
            res.n_records, res.n_reviews = len(merged), sum(r.is_review for r in merged)
            if errors:
                res.error = "; ".join(errors)
            by_id = {r.id: r for r in shown}
            judgement, rec = _checkpointed(
                client,
                jp,
                jp.render(
                    gap_id=g.id,
                    statement=g.statement,
                    rationale=g.rationale,
                    searched="; ".join(res.searched) or "none",
                    n_records=str(len(shown)),
                    records=records_text(shown) or "(no records were retrieved)",
                ),
                LitJudgement,
                stage=f"C_lit_judge_{g.id}",
                validator=judge_validator(by_id),
                **kw,  # type: ignore[arg-type]
            )
            records_out += [rec] if rec else []
            res.judgement = judgement
            res.citations = [by_id[e.record_id] for e in judgement.evidence if e.record_id in by_id]
        except Exception as e:  # a failed call leaves the gap in, flagged: it is never silently passed as novel
            log.warning("literature check failed for %s: %s", g.id, e)
            res.error = (res.error + "; " if res.error else "") + f"{type(e).__name__}: {e}"
        out.results.append(res)
    return out, records_out


def prior_art_note(r: GapLiterature) -> str:
    """The literature check's finding, appended to a kept gap's prior art (D and the report read it)."""
    if r.judgement is None:
        return ""
    cites = "; ".join(f"{c.title} ({c.year}, {c.link()})" for c in r.citations)
    text = f"Literature check ({r.verdict}): {r.judgement.what_is_known}"
    if r.judgement.what_remains_open:
        text += f" Open: {r.judgement.what_remains_open}"
    return text + (f" Sources: {cites}." if cites else "")


def review_lines(check: LiteratureCheck) -> list[str]:
    """Sections of the shortlist review: gaps dropped as already answered, and gaps whose check is incomplete."""
    lines: list[str] = []
    dropped = check.dropped()
    lines += [
        "## Excluded as already answered (literature check)",
        "",
        f"Searched: {', '.join(check.engines)}. Every quote below was checked in code against the retrieved record.",
        "",
    ]
    if not dropped:
        lines += ["None.", ""]
    for r in dropped:
        assert r.judgement is not None
        lines += [f"- **{r.gap_id}** {r.statement}", f"  - Known: {r.judgement.what_is_known}"]
        for ev, c in zip(r.judgement.evidence, r.citations, strict=False):
            lines.append(f'  - [{c.title}]({c.link()}) ({c.year}, {c.engine}): "{ev.quote}"')
        lines.append("")
    failed = [r for r in check.results if r.error]
    if failed:
        lines += ["## Literature check incomplete", "", "These gaps were kept, but some searches or calls failed:", ""]
        lines += [f"- {r.gap_id}: {r.error}" for r in failed]
        lines.append("")
    return lines


def gap_lines(r: GapLiterature | None) -> list[str]:
    """Per shortlisted gap: the verdict, what is known, and the closest records."""
    if r is None:
        return []
    if r.judgement is None:
        return [f"- Literature check: not completed ({r.error})"]
    lines = [
        f"- Literature check: **{r.verdict}** ({r.n_records} records, {r.n_reviews} reviews). "
        f"Known: {r.judgement.what_is_known}"
    ]
    if r.judgement.what_remains_open:
        lines.append(f"- Open: {r.judgement.what_remains_open}")
    for c in r.citations[:3]:
        lines.append(f"  - [{c.title}]({c.link()}) ({c.year})")
    return lines
