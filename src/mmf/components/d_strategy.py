"""Component D: one Strategy per gap, every variable resolvable, vocab-constrained."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from pathlib import Path

from mmf.components.common import allowed_refs_text, mapped_keys
from mmf.llm.base import LLMClient
from mmf.llm.prompts import load_prompt
from mmf.llm.structured import generate
from mmf.schemas.dataset import DataSource, SchemaMap
from mmf.schemas.gap import KnowledgeGap
from mmf.schemas.ideas import GroundedGap
from mmf.schemas.manuscript import ManuscriptDecomposition, VariableRole
from mmf.schemas.run import LLMCallRecord
from mmf.schemas.strategy import DERIVED, Strategy, StrategySet, strategy_model
from mmf.tuning import SchemaExamples, active
from mmf.validate.grounding import unresolved_problems
from mmf.validate.vocab import ModelClass, vocab_text

PROMPTS = ("d_strategy",)


def prompt_hashes() -> list[str]:
    """sha256 of every prompt this component uses; part of the stage cache key."""
    return [load_prompt(name).sha256 for name in PROMPTS]


# Part of D's stage key. 2 (2026-11-25): the outcome variables and denominator sources are stated in the system
# prompt (before, the model saw the literal placeholders), and outcome variables come from case sources only.
D_LOGIC_VERSION = "2"


def llm_strategy(examples: SchemaExamples | None = None) -> type[Strategy]:
    """The Strategy model the LLM answers in: field-description examples from the tuning (the active one if None)."""
    return strategy_model(**(examples or active().schema_examples).model_dump())


RATE_MODELS = {ModelClass.POISSON_REGRESSION, ModelClass.NEGATIVE_BINOMIAL}
TIME_MODELS = {ModelClass.COX_PROPORTIONAL_HAZARDS, ModelClass.TIME_STRATIFIED}


def strategy_validator(
    gap: KnowledgeGap,
    sources: dict[str, DataSource],
    outcome_refs: set[str] | None = None,
    denominator_sources: set[str] | None = None,
    examples: SchemaExamples | None = None,
    outcome_sources: set[str] | None = None,
) -> Callable[[Strategy], list[str]]:
    """`outcome_refs`: keys of variables mapped from outcome-role concepts (Component B). If given and
    non-empty, the strategy's outcome must be one of them. `denominator_sources`: sources the run config marks
    as the population at risk; a rate model may use one of them instead of an offset variable. `examples`: the
    tuning's wording for the retry messages (the active tuning if None). `outcome_sources`: for a gap grounded
    by C3, its case sources; the outcome must be a variable of one of them."""
    denoms = denominator_sources or set()
    ex = examples or active().schema_examples

    def check(s: Strategy) -> list[str]:
        problems = unresolved_problems([r for r in s.all_refs() if r.source_id != DERIVED], sources)
        problems += derived_problems(s)
        if s.gap_id != gap.id:
            problems.append(f"gap_id must be {gap.id}")
        if not s.exposures:
            problems.append(
                "at least one exposure is required; if the question is how incidence changes along a time axis or "
                f"across subtypes, list that time-axis variable (e.g. a derived {ex.derived_concept}) as the exposure"
            )
        for term in s.interactions:
            if len(term) < 2:
                problems.append("each interaction term needs 2+ variables")
        if s.denominator_source is not None and s.denominator_source not in denoms:
            problems.append(
                f"denominator_source {s.denominator_source!r} is not a denominator source; "
                f"use one of {sorted(denoms)} or null"
            )
        if s.model_class in RATE_MODELS and s.offset is None and s.denominator_source not in denoms:
            options = f" or a denominator_source (one of {sorted(denoms)})" if denoms else ""
            problems.append(f"{s.model_class} requires an offset (denominator) variable{options}")
        if s.model_class in TIME_MODELS and s.time_scale is None:
            problems.append(f"{s.model_class} requires a time_scale variable (the time axis, e.g. {ex.time_scale})")
        out_key = s.outcome.variable.key()
        name = s.outcome.variable.name
        predictors = {r.key() for r in [*s.exposures, *s.covariates]}
        by_subtype = {r.key() for r in [*s.stratification, *(t for term in s.interactions for t in term)]}
        if out_key in predictors:
            problems.append(
                f"outcome {name} also appears as an exposure or covariate; the outcome must be a distinct event variable"
            )
        if out_key in by_subtype and len(s.outcome.subtypes) < 2:
            problems.append(
                f"outcome {name} appears in stratification or an interaction; that is allowed only to analyse outcome "
                "subtypes, listed in outcome.subtypes (2+ codes or levels)"
            )
        if outcome_sources and s.outcome.variable.source_id not in outcome_sources:
            problems.append(
                f"the outcome must be a variable of a case source of this gap ({sorted(outcome_sources)}): outcome "
                "events come only from case sources"
            )
        if outcome_refs and out_key not in outcome_refs:
            problems.append(f"outcome must be a variable mapped from an outcome concept: one of {sorted(outcome_refs)}")
        if not s.expected_direction.strip():
            problems.append("expected_direction is empty; state what result would support or refute the gap")
        if len(s.rationale.split()) < 20:
            problems.append("rationale too short; justify design and model class and state what is not established")
        return problems

    return check


def clear_unused_subtypes(s: Strategy) -> tuple[Strategy, list[str]]:
    """Subtypes listed while the outcome variable is in no stratification or interaction have no effect, but the
    report would claim subtype-specific analyses. The model lists the codes that define the outcome there (smoke runs,
    2026-11-11, 3 of 4 attempts), so they are cleared and recorded instead of failing the strategy."""
    used = {r.key() for r in [*s.stratification, *(t for term in s.interactions for t in term)]}
    if not s.outcome.subtypes or s.outcome.variable.key() in used:
        return s, []
    note = f"{s.gap_id}: outcome.subtypes {s.outcome.subtypes} cleared (outcome not stratified or in an interaction)"
    return s.model_copy(update={"outcome": s.outcome.model_copy(update={"subtypes": []})}), [note]


_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_FUNCTIONS = {"floor", "ceil", "round", "min", "max", "abs", "log", "exp", "and", "or", "not", "if", "else"}


def derived_problems(s: Strategy) -> list[str]:
    """Derived variables must be computable from one source and must be what the strategy actually uses.
    Added 2026-11-11: without them D could not name postconceptional age and used age at death in its place."""
    problems = []
    names = [d.name.upper() for d in s.derived]
    for dup in sorted({n for n in names if names.count(n) > 1}):
        problems.append(f"derived variable {dup} is declared more than once")
    outcome = s.outcome.variable.key()
    for d in s.derived:
        label = f"derived variable {d.name}"
        if not d.inputs:
            problems.append(f"{label} lists no inputs")
            continue
        if any(i.source_id == DERIVED for i in d.inputs):
            problems.append(f"{label}: inputs must be documented variables, not other derived variables")
        srcs = sorted({i.source_id for i in d.inputs})
        if len(srcs) > 1:
            problems.append(
                f"{label} combines sources {srcs}; inputs must come from one source (records are not linked across "
                "sources)"
            )
        inputs = {i.name.upper() for i in d.inputs}
        tokens = {t.upper() for t in _TOKEN.findall(d.formula) if t.lower() not in _FUNCTIONS}
        for t in sorted(tokens - inputs):
            problems.append(f"{label}: formula uses {t}, which is not in its inputs")
        for t in sorted(inputs - tokens):
            problems.append(f"{label}: input {t} does not appear in the formula")
        if outcome in {i.key() for i in d.inputs}:
            used_as_predictor = any(
                r.source_id == DERIVED and r.name.upper() == d.name.upper() for r in [*s.exposures, *s.covariates]
            )
            if used_as_predictor:
                problems.append(f"{label} is computed from the outcome and cannot be an exposure or covariate")
    used = {r.name.upper() for r in s.used_refs() if r.source_id == DERIVED}
    if s.outcome.variable.source_id == DERIVED:
        problems.append("the outcome must be a documented event variable, not a derived variable")
    for u in sorted(used - set(names)):
        problems.append(f"derived:{u} is used but not declared in `derived`")
    for n in sorted(set(names) - used):
        problems.append(
            f"derived variable {n} is declared but not used; to use it, put "
            f'{{"source_id": "{DERIVED}", "name": "{n}"}} in exposures, covariates, stratification, an interaction or '
            "time_scale (in place of the variables it is computed from), or remove it from `derived`"
        )
    return problems


def outcome_variable_keys(
    decomps: list[ManuscriptDecomposition], schema_map: SchemaMap, case_sources: set[str] | None = None
) -> set[str]:
    """Variables B mapped from concepts A gave the outcome role. With `case_sources` (the sources that record
    outcome events), only variables of those sources count: A sometimes labels a time axis or an exposure as an
    outcome, and a mapping of it in a denominator or reference source is not an outcome. If that leaves nothing,
    the unfiltered set is returned."""
    concepts = {v.concept.lower() for d in decomps for v in d.variables if v.role == VariableRole.OUTCOME}
    keys = {
        (m.source_id, f"{m.source_id}:{m.variable.upper()}")
        for m in schema_map.mappings
        if m.variable and m.concept.lower() in concepts
    }
    in_cases = {k for sid, k in keys if case_sources and sid in case_sources}
    return in_cases or {k for _, k in keys}


def generate_strategies(
    gaps: Sequence[KnowledgeGap],
    decomps: list[ManuscriptDecomposition],
    sources: dict[str, DataSource],
    client: LLMClient,
    schema_map: SchemaMap | None = None,
    denominator_sources: set[str] | None = None,
    case_sources: set[str] | None = None,
    *,
    seed: int,
    temperature: float,
    max_retries: int,
    log_dir: Path | None,
) -> tuple[StrategySet, list[LLMCallRecord]]:
    claims = {c.id: c for d in decomps for c in d.claims}
    outcome_refs = outcome_variable_keys(decomps, schema_map, case_sources) if schema_map else set()
    prompt = load_prompt("d_strategy").bind(
        vocab=vocab_text(),
        outcome_refs=", ".join(sorted(outcome_refs)) or "none identified; choose the event variable yourself",
        denominator_sources=", ".join(sorted(denominator_sources or ())) or "none",
    )
    model = llm_strategy()
    out = StrategySet()
    records = []
    for i, gap in enumerate(gaps, start=1):
        cited = "\n".join(f"- {cid}: {claims[cid].statement}" for cid in gap.supporting_claim_ids if cid in claims)
        # A gap grounded by C3 names its own variables (often outside B's map) and its case sources.
        grounded = isinstance(gap, GroundedGap)
        own = {r.key() for r in gap.required_variables} if grounded else set()
        only = ((mapped_keys(schema_map) if schema_map else set()) | own) or None
        user = prompt.render(
            gap=gap.model_dump_json(indent=1, exclude={"reasoning", "salvaged"}),
            claims=cited,
            allowed_refs=allowed_refs_text(sources, with_labels=True, only=only),
        )
        case_ids = set(gap.case_sources) if isinstance(gap, GroundedGap) else set()
        obj, rec = generate(
            client,
            prompt,
            user,
            model,
            stage=f"D_strategy_{gap.id}",
            seed=seed,
            temperature=temperature,
            validators=[
                strategy_validator(
                    gap,
                    sources,
                    None if case_ids else outcome_refs,
                    denominator_sources,
                    outcome_sources=case_ids or None,
                )
            ],
            max_retries=max_retries,
            log_dir=log_dir,
        )
        obj, notes = clear_unused_subtypes(obj)
        out.strategies.append(obj.model_copy(update={"id": f"S{i}"}))
        records.append(rec.model_copy(update={"normalized": notes}) if notes else rec)
    return out, records
