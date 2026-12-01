"""Stage C-L: queries, merging, the verdict's quote check, and the drop rule (fake model, fake engines)."""

from __future__ import annotations

import json

from mmf.components import c_literature
from mmf.components.c_literature import LitQuestion, judge_validator, merge, query_validator
from mmf.literature.snapshots import SnapshotStore
from mmf.llm.base import LLMResponse
from mmf.schemas.literature import LitJudgement, LitQueries, LitRecord, SearchSnapshot

UMBRELLA = LitRecord(
    id="pmid:1",
    engine="pubmed",
    title="Prenatal factors and SIDS: an umbrella review",
    text="Maternal smoking during pregnancy was associated with an increased risk of SIDS (OR 2.25).",
    pmid="1",
    year="2024",
    pub_types=["Journal Article", "Systematic Review"],
)
SMALL = LitRecord(id="pmid:2", engine="pubmed", title="A small cohort", text="Short.", pmid="2", year="2010")
WEB = LitRecord(
    id="url:https://www.cdc.gov/x",
    engine="google",
    title="Smoking and SIDS | CDC",
    text="Smoking during pregnancy increases the risk of SIDS.",
    url="https://www.cdc.gov/x",
)

QUERIES = {
    "exposure_terms": ["smoking"],
    "outcome_terms": ["SIDS", "sudden infant death"],
    "pubmed": ['"maternal smoking" AND SIDS', "smoking AND sudden infant death AND meta-analysis"],
    "web": ["does smoking cause SIDS", "smoking pregnancy sudden infant death risk"],
}


def test_query_validator():
    assert query_validator(LitQueries.model_validate(QUERIES)) == []
    bad = LitQueries.model_validate({**QUERIES, "pubmed": ["SIDS AND bed sharing"], "web": []})
    problems = query_validator(bad)
    assert any("2-4 PubMed" in p for p in problems) and any("web" in p for p in problems)
    assert any("none of the exposure terms" in p for p in problems)


def test_merge_round_robin_and_dedupe():
    a = SearchSnapshot(engine="pubmed", query="a", results=[UMBRELLA, SMALL])
    longer = UMBRELLA.model_copy(
        update={"engine": "europepmc", "text": UMBRELLA.text + " More text.", "pub_types": ["Review"]}
    )
    b = SearchSnapshot(engine="europepmc", query="a", results=[longer])
    c = SearchSnapshot(engine="google", query="w", results=[WEB])
    merged = merge([a, b, c])
    assert [r.id for r in merged] == ["pmid:1", "url:https://www.cdc.gov/x", "pmid:2"]
    assert merged[0].text.endswith("More text.") and "Systematic Review" in merged[0].pub_types
    assert c_literature.for_judge([SMALL, WEB, UMBRELLA], 2) == [UMBRELLA, SMALL]


def judgement(**kw):
    base = {
        "verdict": "answered",
        "evidence": [
            {"record_id": "pmid:1", "quote": "Maternal smoking during pregnancy was associated", "bears_on": "x"}
        ],
        "what_is_known": "Smoking in pregnancy raises SIDS risk.",
        "what_remains_open": "",
    }
    return LitJudgement.model_validate({**base, **kw})


def test_judge_validator_checks_quotes_and_ids():
    check = judge_validator({"pmid:1": UMBRELLA})
    assert check(judgement()) == []
    paraphrase = [{"record_id": "pmid:1", "quote": "smoking doubles the risk of SIDS", "bears_on": "x"}]
    assert any("verbatim" in p for p in check(judgement(evidence=paraphrase)))
    unknown = [{"record_id": "pmid:9", "quote": "Maternal smoking during pregnancy was", "bears_on": "x"}]
    assert any("not retrieved" in p for p in check(judgement(evidence=unknown)))
    assert any("needs evidence" in p for p in check(judgement(evidence=[])))
    assert any("remains open" in p for p in check(judgement(verdict="partly_answered")))
    assert check(judgement(verdict="open", evidence=[])) == []


class ScriptedClient:
    """Answers by stage: queries, then the verdict for the gap whose id appears in the prompt."""

    backend, model = "fake", "fake-1"

    def __init__(self, verdicts: dict[str, dict]):
        self.verdicts, self.calls = verdicts, []

    def model_digest(self):
        return None

    def complete_json(self, system, user, json_schema, *, seed, temperature, history=None):
        self.calls.append(user)
        if "Retrieved records" not in user:
            return LLMResponse(text=json.dumps(QUERIES), model=self.model)
        gid = next(g for g in self.verdicts if f"({g})" in user)
        return LLMResponse(text=judgement(**self.verdicts[gid]).model_dump_json(), model=self.model)


def engines(log):
    def pm(q, n):
        log.append(("pubmed", q))
        return SearchSnapshot(engine="pubmed", query=q, total=410, results=[UMBRELLA, SMALL])

    def gg(q, n):
        log.append(("google", q))
        return SearchSnapshot(engine="google", query=q, results=[WEB])

    return {"pubmed": pm, "google": gg}


def run_check(tmp_path, client, log):
    gaps = [
        LitQuestion(id="G1", statement="Does maternal smoking during pregnancy increase the risk of SIDS?"),
        LitQuestion(id="G2", statement="Does smoking modify the SIDS peak by postconceptional age?"),
    ]
    return c_literature.check_gaps(
        gaps,
        client,
        SnapshotStore(tmp_path / "lit"),
        engines(log),
        n_lit=20,
        n_web=10,
        max_records=60,
        seed=0,
        temperature=0,
        max_retries=1,
        log_dir=None,
        checkpoint_dir=tmp_path / "ckpt",
        salt="s",
    )


def test_check_gaps_drops_answered_and_reuses_snapshots(tmp_path):
    verdicts = {"G1": {}, "G2": {"verdict": "partly_answered", "what_remains_open": "the age-specific pattern"}}
    log: list = []
    check, recs = run_check(tmp_path, ScriptedClient(verdicts), log)
    assert [r.verdict for r in check.results] == ["answered", "partly_answered"]
    assert [r.gap_id for r in check.dropped()] == ["G1"] and check.kept_ids() == {"G2"}
    g1 = check.results[0]
    assert g1.citations == [UMBRELLA] and g1.n_reviews == 1 and g1.n_records == 3
    assert ("google", "Does maternal smoking during pregnancy increase the risk of SIDS?") in log, "layperson query"
    assert len(recs) == 4
    # A rerun reads the snapshots and the checkpoints: no search and no model call.
    log2: list = []
    client2 = ScriptedClient(verdicts)
    again, recs2 = run_check(tmp_path, client2, log2)
    assert log2 == [] and client2.calls == [] and recs2 == [] and again == check
    review = "\n".join(c_literature.review_lines(check))
    assert "Excluded as already answered" in review and "pubmed.ncbi.nlm.nih.gov/1/" in review
    assert "Literature check (partly_answered)" in c_literature.prior_art_note(check.results[1])
    assert "1 answered, 1 partly_answered, 0 open" in c_literature.summary_markdown(check, "t")


def test_search_failure_keeps_the_gap_flagged(tmp_path):
    def broken(q, n):
        raise OSError("network down")

    log: list = []
    eng = {"pubmed": broken, "google": engines(log)["google"]}
    snaps, errors = c_literature.search(LitQueries.model_validate(QUERIES), "q?", SnapshotStore(tmp_path), eng, 20, 10)
    assert len(errors) == 2 and all("network down" in e for e in errors) and len(snaps) == 3


def test_load_questions(tmp_path):
    p = tmp_path / "q.json"
    p.write_text(json.dumps([{"id": "Q1", "statement": "s", "extra": 1}]))
    assert c_literature.load_questions(p) == [LitQuestion(id="Q1", statement="s")]
    p.write_text(json.dumps({"gaps": [{"id": "G1", "statement": "s", "rationale": "r", "design": "cohort"}]}))
    assert c_literature.load_questions(p)[0].design == "cohort"
