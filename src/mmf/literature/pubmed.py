"""PubMed through NCBI E-utilities (no key; at most 3 requests a second)."""

from __future__ import annotations

import json
import time
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

from mmf.literature.http import get
from mmf.schemas.literature import LitRecord, SearchSnapshot

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
TOOL = "mmf"
PAUSE = 0.4


def _get(url: str, timeout: int) -> bytes:
    data = get(url, timeout)
    time.sleep(PAUSE)
    return data


def esearch(term: str, retmax: int, sort: str = "") -> tuple[list[str], int]:
    """PMIDs for `term` (relevance order with sort='relevance') and PubMed's total hit count."""
    params = {"db": "pubmed", "term": term, "retmax": retmax, "retmode": "json", "tool": TOOL}
    if sort:
        params["sort"] = sort
    res = json.loads(_get(BASE + "esearch.fcgi?" + urllib.parse.urlencode(params), 60))["esearchresult"]
    return list(res["idlist"]), int(res.get("count", 0))


def parse_efetch(xml: bytes) -> list[dict[str, Any]]:
    recs = []
    for art in ET.fromstring(xml).findall(".//PubmedArticle"):
        t = art.find(".//ArticleTitle")
        ids = {a.get("IdType"): a.text for a in art.findall(".//ArticleIdList/ArticleId")}
        recs.append(
            {
                "pmid": art.findtext(".//PMID"),
                "title": "".join(t.itertext()) if t is not None else "",
                "abstract": " ".join("".join(a.itertext()).strip() for a in art.findall(".//Abstract/AbstractText")),
                "year": art.findtext(".//PubDate/Year") or art.findtext(".//PubDate/MedlineDate") or "",
                "journal": art.findtext(".//Journal/Title") or "",
                "authors": [
                    f"{a.findtext('LastName')} {a.findtext('Initials') or ''}".strip()
                    for a in art.findall(".//AuthorList/Author")
                    if a.findtext("LastName")
                ],
                "pmc": ids.get("pmc"),
                "doi": ids.get("doi"),
                "mesh": [m.findtext("DescriptorName") for m in art.findall(".//MeshHeading")],
                "pub_types": [p.text or "" for p in art.findall(".//PublicationTypeList/PublicationType")],
            }
        )
    return recs


def efetch(ids: list[str]) -> list[dict[str, Any]]:
    recs: list[dict[str, Any]] = []
    for i in range(0, len(ids), 100):
        q = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids[i : i + 100]), "retmode": "xml", "tool": TOOL})
        recs.extend(parse_efetch(_get(BASE + "efetch.fcgi?" + q, 120)))
    return recs


def to_record(r: dict[str, Any], engine: str = "pubmed") -> LitRecord:
    return LitRecord(
        id=f"pmid:{r['pmid']}",
        engine=engine,
        title=r["title"],
        text=r["abstract"],
        year=r["year"],
        journal=r["journal"],
        pmid=r["pmid"],
        doi=r.get("doi"),
        pub_types=r.get("pub_types", []),
    )


def search(query: str, n: int) -> SearchSnapshot:
    """The top `n` PubMed records for `query` by relevance, in that order."""
    ids, total = esearch(query, n, sort="relevance")
    by_id = {r["pmid"]: r for r in efetch(ids)} if ids else {}
    return SearchSnapshot(
        engine="pubmed", query=query, total=total, results=[to_record(by_id[i]) for i in ids if i in by_id]
    )
