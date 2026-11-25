"""Fetch PubMed abstracts into one Markdown document that MMF can read as a paper (NCBI E-utilities, no key needed).

    uv run python scripts/fetch_pubmed.py --query 'Smith J[Author] AND asthma' --query 'asthma AND air pollution' \
        --keyword asthma --since 2015 --title "Asthma literature" --out my_project/tuning/papers/ground_truth

Writes into --out:
  <name>.md          the abstracts (title, authors, journal, year, ids, abstract): put it in papers/ground_truth/
                     (established findings) or papers/future_directions/ (open questions)
  <name>.pmids.json  the PMIDs included
  <name>.records.json  every record as fetched (title, abstract, ids, MeSH), including those filtered out
Claims extracted from abstracts are abstract-level: verify them against the full texts before acting on them.
The SUID example's own, more specific script is examples/suid/literature/fetch_suid_literature.py.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"


def esearch(term: str, retmax: int) -> list[str]:
    q = urllib.parse.urlencode({"db": "pubmed", "term": term, "retmax": retmax, "retmode": "json"})
    with urllib.request.urlopen(BASE + "esearch.fcgi?" + q, timeout=60) as r:
        ids: list[str] = json.load(r)["esearchresult"]["idlist"]
    return ids


def efetch(ids: list[str]) -> list[dict[str, Any]]:
    recs = []
    for i in range(0, len(ids), 100):
        q = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids[i : i + 100]), "retmode": "xml"})
        with urllib.request.urlopen(BASE + "efetch.fcgi?" + q, timeout=120) as r:
            root = ET.fromstring(r.read())
        for art in root.findall(".//PubmedArticle"):
            t = art.find(".//ArticleTitle")
            ids_ = {a.get("IdType"): a.text for a in art.findall(".//ArticleIdList/ArticleId")}
            recs.append(
                {
                    "pmid": art.findtext(".//PMID"),
                    "title": "".join(t.itertext()) if t is not None else "",
                    "abstract": " ".join(
                        "".join(a.itertext()).strip() for a in art.findall(".//Abstract/AbstractText")
                    ),
                    "year": art.findtext(".//PubDate/Year") or art.findtext(".//PubDate/MedlineDate") or "",
                    "journal": art.findtext(".//Journal/Title") or "",
                    "authors": [
                        f"{a.findtext('LastName')} {a.findtext('Initials') or ''}".strip()
                        for a in art.findall(".//AuthorList/Author")
                        if a.findtext("LastName")
                    ],
                    "pmc": ids_.get("pmc"),
                    "doi": ids_.get("doi"),
                    "mesh": [m.findtext("DescriptorName") for m in art.findall(".//MeshHeading")],
                }
            )
        time.sleep(0.4)  # NCBI asks for at most 3 requests a second without a key
    return recs


def year(r: dict[str, Any]) -> int:
    m = re.search(r"\d{4}", r["year"] or "")
    return int(m.group()) if m else 0


def fmt(r: dict[str, Any]) -> str:
    au = ", ".join(r["authors"][:6]) + (" et al." if len(r["authors"]) > 6 else "")
    ids = f"PMID {r['pmid']}" + (f"; PMC {r['pmc']}" if r["pmc"] else "") + (f"; doi:{r['doi']}" if r["doi"] else "")
    return f"### {r['title']}\n{au}. *{r['journal']}* ({year(r)}). {ids}\n\n{r['abstract']}\n\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--query", action="append", required=True, help="PubMed query; repeat to combine (union).")
    ap.add_argument(
        "--keyword",
        action="append",
        default=[],
        help="Keep only records whose title or abstract "
        "contains one of these (case-insensitive); repeat for several. Default: keep all.",
    )
    ap.add_argument("--since", type=int, default=0, help="Keep only records from this year on.")
    ap.add_argument("--max", type=int, default=1000, help="Maximum records per query.")
    ap.add_argument("--title", default="PubMed abstracts", help="Heading of the document.")
    ap.add_argument("--name", default="pubmed_abstracts", help="File name stem (unique among your papers).")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    ids = sorted(set().union(*(esearch(q, args.max) for q in args.query)), key=int)
    recs = efetch(ids)
    keys = [k.lower() for k in args.keyword]
    kept = [
        r
        for r in sorted(recs, key=year, reverse=True)
        if r["abstract"]
        and year(r) >= args.since
        and (not keys or any(k in (r["title"] + " " + r["abstract"]).lower() for k in keys))
    ]
    today = datetime.now(UTC).date().isoformat()
    args.out.mkdir(parents=True, exist_ok=True)
    head = [
        f"# {args.title} (PubMed, retrieved {today})\n\n",
        f"{len(kept)} abstracts. Queries: {'; '.join(args.query)}."
        + (f" Keywords: {', '.join(args.keyword)}." if args.keyword else "")
        + (f" From {args.since} on." if args.since else "")
        + " Abstracts only: claims extracted from them are abstract-level.\n\n",
    ]
    (args.out / f"{args.name}.md").write_text("".join(head + [fmt(r) for r in kept]))
    (args.out / f"{args.name}.pmids.json").write_text(json.dumps([r["pmid"] for r in kept]))
    (args.out / f"{args.name}.records.json").write_text(json.dumps(recs, indent=1))
    print(f"records {len(recs)} | kept {len(kept)} -> {args.out / (args.name + '.md')}")


if __name__ == "__main__":
    main()
