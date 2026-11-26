"""Validators are the constraint mechanism; test them without any LLM."""

from mmf.components.b_schema_map import Concept, canonical_concept, map_validator
from mmf.components.c_gaps import citation_problems, gap_validator
from mmf.components.d_strategy import strategy_validator
from mmf.components.e_feasibility import deterministic_report
from mmf.schemas import (
    Claim,
    ClaimKind,
    GapSet,
    KnowledgeGap,
    ManuscriptDecomposition,
    OutcomeSpec,
    Strategy,
    VariableRef,
)
from mmf.schemas.dataset import ConceptMapping, SchemaMap
from mmf.validate.vocab import ModelClass, StudyDesign

REF = lambda n: VariableRef(source_id="cdc", name=n)  # noqa: E731


def _dec():
    return ManuscriptDecomposition(
        manuscript_id="m1",
        title="t",
        document_sha256="0" * 64,
        claims=[Claim(id="m1.C1", kind=ClaimKind.LIMITATION, statement="s", quote="q" * 20, page=1)],
    )


def _gap(**kw):
    base = dict(
        id="G1",
        statement="s",
        rationale="r",
        prior_art="m1.C1 tested this; " + "word " * 20,
        supporting_claim_ids=["m1.C1"],
        required_concepts=["sex"],
        required_variables=[REF("SEX")],
    )
    base.update(kw)
    return KnowledgeGap(**base)


def test_gap_validator_accepts_grounded_gap(sources):
    assert gap_validator([_dec()], sources, 1)(GapSet(gaps=[_gap()])) == []


def test_citation_problems_supporting_claims_must_match_the_text():
    ids = {"m1.C1", "m1.C12", "m2.C3"}
    assert citation_problems(_gap(prior_art="m1.C1 found x; see also C1 " + "w " * 15), ids) == []
    # listed but never discussed (2026-11-11: unrelated method claims listed as support)
    unused = _gap(prior_art="m1.C1 found x " + "w " * 15, supporting_claim_ids=["m1.C1", "m2.C3"])
    assert citation_problems(unused, ids) == [
        "supporting claim m2.C3 is not discussed in prior_art or rationale; cite only claims the gap builds on "
        "and say how each one bears on it"
    ]
    # cited in prior_art but not listed, by full id and by bare id; m1.C1 must not match inside m1.C12
    unlisted = _gap(prior_art="m1.C1 and m1.C12 found x; C3 too " + "w " * 15)
    assert citation_problems(unlisted, ids) == [
        "prior_art cites m1.C12, which is not in supporting_claim_ids",
        "prior_art cites C3, which is not in supporting_claim_ids",
    ]
    # a claim discussed only in the rationale counts
    assert citation_problems(_gap(prior_art="w " * 20, rationale="builds on m1.C1"), ids) == []


def test_gap_validator_rejects_bad_claim_and_variable_and_count(sources):
    problems = gap_validator([_dec()], sources, 2)(
        GapSet(gaps=[_gap(supporting_claim_ids=["m1.C9"], required_variables=[REF("GHOST")], prior_art="short")])
    )
    joined = " ".join(problems)
    assert (
        "expected exactly 2" in joined and "unknown claim ids" in joined and "GHOST" in joined and "prior_art" in joined
    )


def _strategy(**kw):
    base = dict(
        id="S1",
        gap_id="G1",
        research_question="q",
        outcome=OutcomeSpec(variable=REF("UCOD"), definition="d", subtypes=[]),
        exposures=[REF("CIG_REC")],
        covariates=[],
        interactions=[[REF("SEX"), REF("CIG_REC")]],
        stratification=[],
        design=StudyDesign.POPULATION_INCIDENCE,
        model_class=ModelClass.NEGATIVE_BINOMIAL,
        offset=REF("BIRTHS"),
        denominator_source=None,
        time_scale=None,
        derived=[],
        rationale="word " * 25,
        expected_direction="higher incidence among exposed",
    )
    base.update(kw)
    return Strategy(**base)


def test_strategy_validator_rejects_empty_expected_direction(sources):
    gap = _gap()
    problems = strategy_validator(gap, sources)(_strategy(expected_direction="  "))
    assert "expected_direction is empty; state what result would support or refute the gap" in problems


def test_strategy_validator_requires_offset_for_rate_models(sources):
    assert strategy_validator(_gap(), sources)(_strategy()) == []
    problems = strategy_validator(_gap(), sources)(
        _strategy(offset=None, interactions=[[REF("SEX")]], covariates=[REF("NOPE")])
    )
    joined = " ".join(problems)
    assert "offset" in joined and "2+ variables" in joined and "NOPE" in joined


def test_strategy_enums_are_enforced_by_schema():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        _strategy(model_class="random_forest")


def test_feasibility_year_overlap_blocker(sources):
    rep = deterministic_report(_strategy(exposures=[REF("CIG_REC"), REF("COMBGEST")]), sources)
    assert any("common year" in b for b in rep.blockers)
    rep2 = deterministic_report(_strategy(), sources)
    assert rep2.feasible and "statistical power" in rep2.not_assessed


def test_strategy_validator_outcome_rules(sources):
    # outcome doubling as exposure is rejected
    p = strategy_validator(_gap(), sources)(
        _strategy(outcome=OutcomeSpec(variable=REF("CIG_REC"), definition="d", subtypes=[]))
    )
    assert any("also appears as an exposure or covariate" in x for x in p)
    # outcome must be among mapped outcome variables when B mapped any
    p = strategy_validator(_gap(), sources, outcome_refs={"cdc:AGED"})(_strategy())
    assert any("mapped from an outcome concept" in x for x in p)
    assert strategy_validator(_gap(), sources, outcome_refs={"cdc:UCOD"})(_strategy()) == []
    # time-to-event models need a time axis
    p = strategy_validator(_gap(), sources)(_strategy(model_class=ModelClass.COX_PROPORTIONAL_HAZARDS, offset=None))
    assert any("time_scale" in x for x in p)
    assert (
        strategy_validator(_gap(), sources)(
            _strategy(model_class=ModelClass.COX_PROPORTIONAL_HAZARDS, offset=None, time_scale=REF("AGED"))
        )
        == []
    )


def test_all_refs_deduplicated():
    s = _strategy(covariates=[REF("CIG_REC")])
    keys = [r.key() for r in s.all_refs()]
    assert len(keys) == len(set(keys))


def test_source_groups_and_restriction(sources):
    from mmf.components.common import allowed_refs_text, mapped_keys, source_groups
    from mmf.schemas import ConceptMapping, SchemaMap

    groups = source_groups(sources, max_vars=3)
    assert len(groups) == 3 and sum(len(g["cdc"].variables) for g in groups) == 7
    smap = SchemaMap(
        mappings=[
            ConceptMapping(concept="sex", source_id="cdc", variable="sex", compatibility="direct"),
            ConceptMapping(concept="x", source_id="cdc", variable=None, compatibility="none"),
        ]
    )
    assert mapped_keys(smap) == {"cdc:SEX"}
    assert allowed_refs_text(sources, only=mapped_keys(smap)) == "(cdc, SEX)"


BATCH = [Concept("bed sharing", "exposure", "o"), Concept("infant sex", "effect_modifier", "o")]


def test_canonical_concept():
    assert canonical_concept("bed sharing", BATCH) == "bed sharing"
    assert canonical_concept("Bed Sharing", BATCH) == "bed sharing"
    assert canonical_concept("Bed sharing as exposure", BATCH) == "bed sharing"
    assert canonical_concept("infant sex as an effect modifier", BATCH) == "infant sex"
    assert canonical_concept("infant sex as effect_modifier", BATCH) == "infant sex"
    assert canonical_concept("bed sharing as outcome", BATCH) is None  # not the role it was sent with
    assert canonical_concept("Sex as stratifier", BATCH) is None
    assert canonical_concept("adult neurogenesis", BATCH) is None


def test_map_validator_rejects_unknown_concept(sources):
    def m(concept):
        return SchemaMap(
            mappings=[
                ConceptMapping(concept="bed sharing", source_id="cdc", variable=None, compatibility="none"),
                ConceptMapping(concept=concept, source_id="cdc", variable="SEX", compatibility="direct"),
            ]
        )

    check = map_validator(sources, BATCH)
    assert check(m("Infant sex")) == []
    assert check(m("sex of the infant")) == [
        "concept 'sex of the infant' was not in the list; copy the concept name exactly as given",
        "no row for 'infant sex' / cdc; return at least one row for every concept in every data source "
        "(variable null and compatibility 'none' when nothing matches)",
    ]


def test_map_validator_rejects_misfiled_duplicate_rows(sources):
    # 2026-11-10: the model filed the 'sex' rows under 'sex (male, female)', doubling one concept and
    # leaving the other unmapped; both used to pass with only a warning
    batch = [Concept("sex (male, female)", "stratifier", "o"), Concept("sex", "stratifier", "o")]
    row = ConceptMapping(concept="sex (male, female)", source_id="cdc", variable="SEX", compatibility="direct")
    problems = map_validator(sources, batch)(SchemaMap(mappings=[row, row.model_copy()]))
    assert problems == [
        "duplicate rows for 'sex (male, female)' / cdc / SEX; give each concept, source and variable only once, "
        "under the concept name it belongs to",
        "no row for 'sex' / cdc; return at least one row for every concept in every data source "
        "(variable null and compatibility 'none' when nothing matches)",
    ]
    fixed = [row, row.model_copy(update={"concept": "sex"})]
    assert map_validator(sources, batch)(SchemaMap(mappings=fixed)) == []


def test_map_validator_duplicates_count_after_split_and_canonicalization(sources):
    batch = [Concept("bed sharing", "exposure", "o")]
    rows = [
        ConceptMapping(concept="bed sharing", source_id="cdc", variable="SEX, MAGER9", compatibility="proxy"),
        ConceptMapping(concept="Bed sharing as exposure", source_id="cdc", variable="mager9", compatibility="proxy"),
    ]
    (problem,) = map_validator(sources, batch)(SchemaMap(mappings=rows))
    assert problem.startswith("duplicate rows for 'bed sharing' / cdc / mager9;")


def test_map_validator_rejects_empty_mappings(sources):
    # a summaries-only answer passed validation on 2026-11-09 because `mappings` had a default
    assert map_validator(sources, BATCH)(SchemaMap(source_summaries={"cdc": "s"})) == [
        "no mappings were returned; return one mapping per concept per data source listed"
    ]


def test_map_validator_multi_variable_rows(sources):
    def one(variable):
        row = ConceptMapping(concept="bed sharing", source_id="cdc", variable=variable, compatibility="proxy")
        return map_validator(sources)(SchemaMap(mappings=[row]))

    assert one("SEX, MAGER9") == []
    assert one("SEX; MAGER9") == []
    (problem,) = one("SEX, NOPE")
    assert "'NOPE' not documented in cdc" in problem and "one variable name per mapping" in problem
    assert "'SEX'" not in problem
    assert one("NOPE") == ["mapping for 'bed sharing': 'NOPE' is not a documented variable in cdc"]


def test_strategy_denominator_source_replaces_offset_only_for_marked_sources(sources):
    gap = _gap()
    by_count = _strategy(offset=None, denominator_source="cdc")
    assert strategy_validator(gap, sources, denominator_sources={"cdc"})(by_count) == []
    # not marked as a denominator source in the run config
    problems = strategy_validator(gap, sources, denominator_sources=set())(by_count)
    assert "denominator_source 'cdc' is not a denominator source; use one of [] or null" in problems
    assert "negative_binomial requires an offset (denominator) variable" in problems
    # neither offset nor denominator source
    problems = strategy_validator(gap, sources, denominator_sources={"cdc"})(_strategy(offset=None))
    assert problems == [
        "negative_binomial requires an offset (denominator) variable or a denominator_source (one of ['cdc'])"
    ]


def test_outcome_subtypes_allow_the_outcome_only_in_stratification_and_interactions(sources):
    # 2026-11-11, SUID gap G3: incidence by PCA for each cause of death, stratified by the cause variable itself
    gap = _gap()
    check = strategy_validator(gap, sources)
    ucod = REF("UCOD")
    sub = OutcomeSpec(variable=ucod, definition="SUID by cause", subtypes=["R95", "W75", "R99"])
    by_cause = _strategy(outcome=sub, stratification=[ucod], interactions=[[ucod, REF("AGED")]])
    assert check(by_cause) == []
    # no subtypes declared: stratifying by the outcome is rejected
    plain = by_cause.model_copy(update={"outcome": sub.model_copy(update={"subtypes": []})})
    assert check(plain) == [
        "outcome UCOD appears in stratification or an interaction; that is allowed only to analyse outcome "
        "subtypes, listed in outcome.subtypes (2+ codes or levels)"
    ]
    # subtypes never allow the outcome as a predictor
    as_exposure = _strategy(outcome=sub, exposures=[ucod])
    assert "outcome UCOD also appears as an exposure or covariate; the outcome must be a distinct event variable" in (
        check(as_exposure)
    )


def test_unused_outcome_subtypes_are_cleared_not_rejected(sources):
    # 2026-11-11 smoke runs: the model listed the codes defining SUID as subtypes in strategies that do not compare
    # them; rejecting it made D fail on an otherwise valid strategy, and keeping it would misstate the report
    from mmf.components.d_strategy import clear_unused_subtypes

    sub = OutcomeSpec(variable=REF("UCOD"), definition="R95, W75, R99", subtypes=["R95", "W75", "R99"])
    s = _strategy(outcome=sub)
    assert strategy_validator(_gap(), sources)(s) == []
    cleared, notes = clear_unused_subtypes(s)
    assert cleared.outcome.subtypes == [] and notes == [
        "G1: outcome.subtypes ['R95', 'W75', 'R99'] cleared (outcome not stratified or in an interaction)"
    ]
    used = _strategy(outcome=sub, stratification=[REF("UCOD")])
    assert clear_unused_subtypes(used) == (used, [])


def _pca(**kw):
    from mmf.schemas.strategy import DerivedVariable

    base = dict(
        name="PCA_WEEKS",
        formula="COMBGEST + AGED / 7",
        inputs=[REF("COMBGEST"), REF("AGED")],
        description="postconceptional age, weeks",
    )
    base.update(kw)
    return DerivedVariable(**base)


PCA_REF = VariableRef(source_id="derived", name="PCA_WEEKS")


def test_derived_variable_used_as_stratifier_resolves_through_inputs(sources):
    # 2026-11-11: without derived variables D stratified by age at death and called it "PCA windows"
    s = _strategy(derived=[_pca()], stratification=[PCA_REF])
    assert strategy_validator(_gap(), sources)(s) == []
    keys = [r.key() for r in s.all_refs()]
    assert "cdc:COMBGEST" in keys and "cdc:AGED" in keys and "derived:PCA_WEEKS" not in keys


def test_derived_variable_problems(sources):
    from mmf.components.d_strategy import derived_problems

    def problems(**kw):
        return derived_problems(_strategy(**kw))

    assert problems(derived=[_pca()]) == [
        'derived variable PCA_WEEKS is declared but not used; to use it, put {"source_id": "derived", "name": '
        '"PCA_WEEKS"} in exposures, covariates, stratification, an interaction or time_scale (in place of the '
        "variables it is computed from), or remove it from `derived`"
    ]
    assert problems(stratification=[PCA_REF]) == ["derived:PCA_WEEKS is used but not declared in `derived`"]
    assert problems(derived=[_pca(formula="COMBGEST + AGED / 7 + MAGER9")], stratification=[PCA_REF]) == [
        "derived variable PCA_WEEKS: formula uses MAGER9, which is not in its inputs"
    ]
    assert problems(derived=[_pca(formula="COMBGEST")], stratification=[PCA_REF]) == [
        "derived variable PCA_WEEKS: input AGED does not appear in the formula"
    ]
    other = VariableRef(source_id="other", name="AGED")
    assert problems(derived=[_pca(inputs=[REF("COMBGEST"), other])], stratification=[PCA_REF]) == [
        "derived variable PCA_WEEKS combines sources ['cdc', 'other']; inputs must come from one source "
        "(records are not linked across sources)"
    ]
    assert problems(derived=[_pca(formula="floor(COMBGEST + AGED / 7)")], stratification=[PCA_REF]) == []
    leak = _pca(name="DEATH_PCA", formula="COMBGEST + UCOD", inputs=[REF("COMBGEST"), REF("UCOD")])
    assert problems(derived=[leak], exposures=[VariableRef(source_id="derived", name="DEATH_PCA")]) == [
        "derived variable DEATH_PCA is computed from the outcome and cannot be an exposure or covariate"
    ]


def test_missing_exposure_message_points_to_the_time_axis(sources):
    # 2026-11-11 SUID G3: a valid subtype-trajectory strategy failed four times with exposures empty
    (problem,) = (p for p in strategy_validator(_gap(), sources)(_strategy(exposures=[])) if "exposure" in p)
    assert problem.startswith("at least one exposure is required; if the question is how incidence changes")


# ---- D with the tuning folder (2026-11-25) ----------------------------------------------


class _SystemCapture:
    """Fake client that records the system message too."""

    backend, model = "fake", "fake-1"

    def __init__(self, answers):
        self.answers, self.systems, self.schemas = list(answers), [], []

    def model_digest(self):
        return "deadbeef"

    def complete_json(self, system, user, json_schema, *, seed, temperature):
        from mmf.llm.base import LLMResponse

        self.systems.append(system)
        self.schemas.append(json_schema)
        return LLMResponse(text=self.answers.pop(0), model=self.model)


def _outcome_dec():
    from mmf.schemas.manuscript import VariableMention, VariableRole

    d = _dec()
    d.variables = [
        VariableMention(
            concept="sudden death", role=VariableRole.OUTCOME, operationalization="o", quote="q" * 20, page=1
        )
    ]
    return d


def test_outcome_variables_come_from_case_sources_when_roles_are_known():
    from mmf.components.d_strategy import outcome_variable_keys

    smap = SchemaMap(
        mappings=[
            ConceptMapping(concept="Sudden death", source_id="cdc", variable="ucod", compatibility="direct"),
            ConceptMapping(concept="sudden death", source_id="survey", variable="DEATHQ", compatibility="proxy"),
            ConceptMapping(concept="sex", source_id="cdc", variable="SEX", compatibility="direct"),
        ]
    )
    decs = [_outcome_dec()]
    assert outcome_variable_keys(decs, smap) == {"cdc:UCOD", "survey:DEATHQ"}
    assert outcome_variable_keys(decs, smap, {"cdc"}) == {"cdc:UCOD"}
    assert outcome_variable_keys(decs, smap, {"other"}) == {"cdc:UCOD", "survey:DEATHQ"}  # nothing left: unfiltered


def test_d_states_outcome_variables_and_denominator_sources_in_the_system_prompt(sources):
    from mmf.components.d_strategy import generate_strategies

    smap = SchemaMap(
        mappings=[ConceptMapping(concept="sudden death", source_id="cdc", variable="UCOD", compatibility="direct")]
    )
    client = _SystemCapture([_strategy().model_dump_json()])
    out, _ = generate_strategies(
        [_gap()],
        [_outcome_dec()],
        sources,
        client,
        smap,
        {"cdc"},
        {"cdc"},
        seed=0,
        temperature=0.0,
        max_retries=0,
        log_dir=None,
    )
    (system,) = client.systems
    assert "Outcome variables mapped from the manuscripts: cdc:UCOD" in system
    assert "Denominator sources: cdc." in system
    assert "$" not in system
    assert out.strategies[0].id == "S1"


def test_strategy_schema_examples_come_from_the_tuning(sources):
    import json
    from pathlib import Path

    from mmf.components.d_strategy import llm_strategy
    from mmf.tuning import default_tuning, load_tuning

    suid = load_tuning(Path(__file__).parents[2] / "examples" / "suid" / "tuning").schema_examples
    # the SUID tuning gives exactly the schema D used before the tuning folder, so the model sees the same grammar
    assert json.dumps(llm_strategy(suid).model_json_schema()) == json.dumps(Strategy.model_json_schema())
    neutral = json.dumps(llm_strategy(default_tuning().schema_examples).model_json_schema())
    for word in ("R95", "COMBGEST", "postconceptional", "death"):
        assert word not in neutral
    assert set(llm_strategy(suid).model_fields) == set(Strategy.model_fields)
    # retry messages use the tuning's wording
    (p,) = (p for p in strategy_validator(_gap(), sources, examples=suid)(_strategy(exposures=[])) if "exposure" in p)
    assert "(e.g. a derived postconceptional age)" in p
    (p,) = (p for p in strategy_validator(_gap(), sources)(_strategy(exposures=[])) if "exposure" in p)
    assert "(e.g. a derived body mass index)" in p


# ---- D and E on gaps picked from the C shortlist (2026-11-25) -----------------------------


def _grounded(**kw):
    from mmf.schemas.ideas import GroundedGap

    base = dict(
        _gap().model_dump(),
        idea_id="I1",
        design="case_only",
        case_sources=["cdc"],
        reference_sources=[],
        denominator_sources=[],
        period_start=2015,
        period_end=2015,
        cannot_establish="causality",
        reasoning="LONG REASONING TURN",
    )
    base.update(kw)
    return GroundedGap(**base)


def test_d_offers_a_grounded_gaps_own_variables_and_requires_a_case_source_outcome(sources):
    from mmf.components.d_strategy import generate_strategies

    class Capture(_SystemCapture):
        def complete_json(self, system, user, json_schema, *, seed, temperature):
            self.users = [*getattr(self, "users", []), user]
            return super().complete_json(system, user, json_schema, seed=seed, temperature=temperature)

    # B mapped only UCOD; the gap itself needs MAGER9, which must be offered too
    smap = SchemaMap(
        mappings=[ConceptMapping(concept="sudden death", source_id="cdc", variable="UCOD", compatibility="direct")]
    )
    gap = _grounded(required_variables=[REF("MAGER9")])
    client = Capture([_strategy().model_dump_json()])
    generate_strategies(
        [gap],
        [_outcome_dec()],
        sources,
        client,
        smap,
        {"cdc"},
        {"cdc"},
        seed=0,
        temperature=0.0,
        max_retries=0,
        log_dir=None,
    )
    (user,) = client.users
    assert "(cdc, MAGER9)" in user and "(cdc, UCOD)" in user and "(cdc, SEX)" not in user
    assert "LONG REASONING TURN" not in user and '"design": "case_only"' in user
    # the outcome must come from one of the gap's case sources
    problems = strategy_validator(gap, sources, outcome_sources={"other"})(_strategy())
    assert any("outcome must be a variable of a case source of this gap" in p for p in problems)
    assert strategy_validator(gap, sources, outcome_sources={"cdc"})(_strategy()) == []


def test_e_blockers_come_from_code_and_model_blockers_are_kept_apart(sources):
    from mmf.components.e_feasibility import assess

    answer = '{"caveats": ["smoking is self-reported"], "blockers": ["UCOD cannot identify the outcome"]}'
    out, _ = assess(
        [_strategy()], sources, _SystemCapture([answer]), seed=0, temperature=0.0, max_retries=0, log_dir=None
    )
    (rep,) = out.reports
    assert rep.feasible and rep.blockers == []
    assert rep.unconfirmed_blockers == ["UCOD cannot identify the outcome"]
    assert "smoking is self-reported" in rep.caveats
    no_denominator = deterministic_report(_strategy(offset=None), sources)
    assert not no_denominator.feasible and "needs a denominator" in no_denominator.blockers[0]


def test_sparse_b_accepts_only_real_mappings_and_writes_the_none_rows_in_code(sources):
    from mmf.components.b_schema_map import NOT_RETURNED, SchemaMapOut, fill_none_rows

    batch = [Concept("sex", "covariate", "o"), Concept("income", "exposure", "o")]
    empty = SchemaMapOut(mappings=[], source_summaries={})
    assert map_validator(sources, batch)(empty)  # full mode: an empty answer is rejected
    assert map_validator(sources, batch, sparse=True)(empty) == []
    one = SchemaMapOut.model_validate(
        {
            "mappings": [
                {"concept": "sex", "source_id": "cdc", "variable": "SEX", "compatibility": "direct", "rationale": "r"},
                {"concept": "income", "source_id": "cdc", "variable": None, "compatibility": "none", "rationale": "x"},
            ],
            "source_summaries": {},
        }
    )
    assert map_validator(sources, batch, sparse=True)(one) == []
    assert fill_none_rows(one, sources, batch) == len(sources) * 2 - 1
    rows = {(x.concept, x.source_id): x for x in one.mappings}
    assert rows[("sex", "cdc")].variable == "SEX"
    assert rows[("income", "cdc")].variable is None and rows[("income", "cdc")].rationale == NOT_RETURNED
    assert len(rows) == len(sources) * 2  # every (concept, source) pair has a row
    # what the model does return is still checked
    bad = SchemaMapOut.model_validate(
        {
            "mappings": [
                {"concept": "sex", "source_id": "cdc", "variable": "NOPE", "compatibility": "direct", "rationale": "r"}
            ],
            "source_summaries": {},
        }
    )
    assert any("not a documented variable" in p for p in map_validator(sources, batch, sparse=True)(bad))
