"""Literature retrieval parsers on saved responses (no network), and the snapshot store."""

from __future__ import annotations

import json
from pathlib import Path

from mmf.literature import europepmc, pubmed
from mmf.literature.google_chrome import is_captcha, parse_results, search_url
from mmf.literature.snapshots import SnapshotStore
from mmf.schemas.literature import SearchSnapshot

FX = Path(__file__).parents[1] / "fixtures" / "literature"


def test_pubmed_efetch_parses_publication_types():
    recs = {r["pmid"]: r for r in pubmed.parse_efetch((FX / "pubmed_efetch.xml").read_bytes())}
    umbrella = pubmed.to_record(recs["38684567"])
    assert umbrella.id == "pmid:38684567" and umbrella.is_review
    assert "sudden infant death" in umbrella.title.lower() and len(umbrella.text) > 500
    assert umbrella.link() == "https://pubmed.ncbi.nlm.nih.gov/38684567/"
    assert not pubmed.to_record(recs["29357681"]).is_review


def test_europepmc_parse_cleans_markup_and_ids():
    snap = europepmc.parse(json.loads((FX / "europepmc_search.json").read_text()), "q")
    assert snap.total and snap.total > 100 and len(snap.results) == 3
    for r in snap.results:
        assert r.id.split(":")[0] in {"pmid", "doi", "url"}
        assert "<" not in r.text and "<" not in r.title


GOOGLE = """<html><body><div id="result-stats">About 1,230,000 results (0.41 seconds)</div>
<div id="search"><div id="rso">
 <div class="MjjYud"><div class="g"><a href="https://www.cdc.gov/sids/smoking.html"><h3>Smoking and SIDS | CDC</h3>
   <cite>cdc.gov</cite></a><div class="VwiC3b">Smoking during pregnancy <em>increases</em> the risk of SIDS.</div></div></div>
 <div class="MjjYud"><div class="g"><a href="/url?q=https://pubmed.ncbi.nlm.nih.gov/123/&amp;sa=U"><h3>A meta-analysis</h3></a>
   <div data-sncf="1">Pooled odds ratio 2.25 for maternal smoking.</div></div></div>
 <div class="MjjYud"><a href="/search?q=related"><h3>People also search for</h3></a></div>
 <div class="MjjYud"><div class="g"><a href="https://www.cdc.gov/sids/smoking.html"><h3>Duplicate</h3></a></div></div>
</div></div></body></html>"""


def test_google_parse_results():
    snap = parse_results(GOOGLE, "smoking sids", 10)
    assert snap.total == 1230000
    assert [r.url for r in snap.results] == [
        "https://www.cdc.gov/sids/smoking.html",
        "https://pubmed.ncbi.nlm.nih.gov/123/",
    ]
    first, second = snap.results
    assert (
        first.title == "Smoking and SIDS | CDC" and first.text == "Smoking during pregnancy increases the risk of SIDS."
    )
    assert second.text == "Pooled odds ratio 2.25 for maternal smoking." and second.id.startswith("url:")
    assert len(parse_results(GOOGLE, "q", 1).results) == 1


def test_google_helpers():
    assert is_captcha("https://www.google.com/sorry/index?continue=x", "")
    assert not is_captcha("https://www.google.com/search?q=x", "<div id='search'></div>")
    assert "pws=0" in search_url("a b", 10) and "q=a+b" in search_url("a b", 10)


def test_snapshot_store_saves_once(tmp_path):
    calls = []

    def fake(q: str, n: int) -> SearchSnapshot:
        calls.append(q)
        return SearchSnapshot(engine="pubmed", query=q, total=3)

    store = SnapshotStore(tmp_path)
    a = store.fetch("pubmed", "x", 20, fake)
    b = store.fetch("pubmed", "x", 20, fake)
    assert calls == ["x"] and a == b and store.sha256("pubmed", "x", 20)
    store.fetch("pubmed", "x", 10, fake)
    assert calls == ["x", "x"], "a different result count is a different search"
