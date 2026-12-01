"""Europe PMC REST search (no key). Adds preprints and records matched in full text."""

from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
from typing import Any

from mmf.literature.http import get
from mmf.schemas.literature import LitRecord, SearchSnapshot

URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PAUSE = 0.2


_FIELD_TAG = re.compile(r"\[(?:tiab|ti|ab|mesh|mh|majr|pt|tw|all fields|title/abstract|mesh terms)(?::noexp)?\]", re.I)


def from_pubmed(query: str) -> str:
    """A PubMed query in Europe PMC syntax: PubMed field tags ([tiab], [Mesh], [pt], ...) are dropped, so each
    term is searched as text. Without this Europe PMC returns no hits (benchmark check, 2026-11-30)."""
    return re.sub(r"\s+", " ", _FIELD_TAG.sub("", query)).strip()


def clean(text: str) -> str:
    """Europe PMC titles and abstracts carry HTML markup (<h4>, <i>, entities)."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def to_record(r: dict[str, Any]) -> LitRecord:
    pmid, doi = r.get("pmid"), r.get("doi")
    rid = f"pmid:{pmid}" if pmid else f"doi:{doi.lower()}" if doi else f"url:europepmc/{r.get('source')}/{r.get('id')}"
    types = r.get("pubTypeList", {}).get("pubType", [])
    return LitRecord(
        id=rid,
        engine="europepmc",
        title=clean(r.get("title") or ""),
        text=clean(r.get("abstractText") or ""),
        url=f"https://europepmc.org/article/{r.get('source')}/{r.get('id')}",
        year=str(r.get("pubYear") or ""),
        journal=(r.get("journalInfo") or {}).get("journal", {}).get("title", "")
        or r.get("bookOrReportDetails", {}).get("publisher", ""),
        pmid=pmid,
        doi=doi,
        pub_types=types if isinstance(types, list) else [types],
    )


def parse(data: dict[str, Any], query: str) -> SearchSnapshot:
    return SearchSnapshot(
        engine="europepmc",
        query=query,
        total=int(data.get("hitCount", 0)),
        results=[to_record(r) for r in data.get("resultList", {}).get("result", [])],
    )


def search(query: str, n: int) -> SearchSnapshot:
    """The top `n` Europe PMC records for `query` (relevance order), with abstracts."""
    q = urllib.parse.urlencode({"query": query, "format": "json", "resultType": "core", "pageSize": n})
    data = json.loads(get(f"{URL}?{q}"))
    time.sleep(PAUSE)
    return parse(data, query)
