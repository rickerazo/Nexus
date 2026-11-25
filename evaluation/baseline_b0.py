"""Baseline B0 (protocol amendment E): the same local model, one plain prompt, no pipeline.

    uv run python evaluation/baseline_b0.py CONFIG SOURCES_DIR BENCH_DIR [--seed 0] [--n 10]

The model gets the papers' text, the source-role table and the data dictionaries (name: label), cut to fit its
context window, and is asked once for research questions in the fields the benchmark scorer reads. No stages, no
validators, no retries for content: the answer is accepted as soon as it parses. Writes
BENCH_DIR/b0_seed<seed>/answer.json, prompt.txt and summary.json (what was cut, the prompt hash, minutes), so
`benchmarks/biomni/score.py CONFIG BENCH_DIR MMF_RUN_DIR` scores it with the same checks as every other arm.

SOURCES_DIR is the `sources/` folder of an MMF run with the same config (the parsed data dictionaries).
Local model only: it uses the config's backend settings, like `mmf run`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from pydantic import BaseModel, Field

from mmf.components import roles
from mmf.config import RunConfig, Settings
from mmf.ingest.pdf import load_document
from mmf.llm.base import LLMClient
from mmf.llm.prompts import Prompt
from mmf.llm.structured import generate, make_client, validators_off
from mmf.schemas.dataset import DataSource

CHARS_PER_TOKEN = 4  # rough; the cut is recorded, not assumed
SYSTEM = "You are a scientist proposing research questions from papers and data dictionaries."
TASK = """Propose the {n} most promising research questions that the papers below have not asked and that the data
sources below can answer, best first. Every variable must be written as source_id:NAME with NAME exactly as in that
source's dictionary. List under each role only sources that have that role.

Source roles:
{roles}

Papers (what has already been tested):
{papers}

Data dictionaries (source_id, then NAME: label per line):
{dictionaries}"""


class B0Gap(BaseModel):
    rank: int
    statement: str = Field(description="One testable sentence.")
    design: str
    rationale: str
    prior_art: str
    case_sources: list[str]
    reference_sources: list[str]
    denominator_sources: list[str]
    period_start: int
    period_end: int
    variables: list[str] = Field(description="source_id:VARIABLE_NAME")
    cannot_establish: str


class B0Answer(BaseModel):
    gaps: list[B0Gap]


def _cut(text: str, chars: int) -> tuple[str, bool]:
    return (text, False) if len(text) <= chars else (text[:chars] + "\n[... cut to fit the context window]", True)


def build_prompt(cfg: RunConfig, sources: dict[str, DataSource], n: int) -> tuple[str, dict[str, object]]:
    """The user message and a record of what was cut. Half of the input budget goes to the papers and half to the
    dictionaries, each shared equally among its items."""
    tuning = cfg.load_tuning()
    gt, _ = cfg.papers(tuning)
    role_text = roles.source_roles_text(cfg.codebooks, sources, tuning.checks)
    reserve = min(cfg.max_output_tokens, cfg.num_ctx // 4)  # room for the answer
    budget = (cfg.num_ctx - reserve) * CHARS_PER_TOKEN - len(TASK) - len(role_text) - len(SYSTEM)
    if budget <= 0:
        raise ValueError("num_ctx is too small for the source-role table and the answer")
    cut: dict[str, object] = {}
    papers = []
    for p in gt:
        text, was_cut = _cut(load_document(p, cfg.cache_dir).text, budget // 2 // len(gt))
        papers.append(f"## {p.name}\n{text}")
        cut[p.name] = {"chars_shown": len(text), "cut": was_cut}
    dicts = []
    for sid, src in sources.items():
        full = "\n".join(f"{v.name}: {v.label}" for v in src.variables)
        text, was_cut = _cut(full, budget // 2 // len(sources))
        dicts.append(f"## {sid}\n{text}")
        cut[sid] = {"variables": len(src.variables), "variables_shown": text.count("\n") + 1, "cut": was_cut}
    user = TASK.format(n=n, roles=role_text, papers="\n\n".join(papers), dictionaries="\n\n".join(dicts))
    return user, cut


def run_b0(
    cfg: RunConfig, sources: dict[str, DataSource], client: LLMClient, out: Path, seed: int = 0, n: int = 10
) -> B0Answer:
    out.mkdir(parents=True, exist_ok=True)
    user, cut = build_prompt(cfg, sources, n)
    (out / "prompt.txt").write_text(f"{SYSTEM}\n\n{user}")
    prompt = Prompt(name="b0", system=SYSTEM, user_template="", sha256=hashlib.sha256(TASK.encode()).hexdigest())
    start = time.time()
    status = "finished"
    answer = B0Answer(gaps=[])
    with validators_off():
        try:
            answer, _ = generate(
                client,
                prompt,
                user,
                B0Answer,
                stage="B0",
                seed=seed,
                temperature=cfg.temperature,
                max_retries=cfg.max_retries,
                log_dir=out / "llm_log",
            )
        except RuntimeError as e:  # no parseable answer after retries: recorded as the outcome, not rerun
            status = f"failed: {e}"
    (out / "answer.json").write_text(answer.model_dump_json(indent=1))
    summary = {
        "status": status,
        "minutes": round((time.time() - start) / 60, 1),
        "model": client.model,
        "seed": seed,
        "task_sha256": prompt.sha256,
        "prompt_sha256": hashlib.sha256(user.encode()).hexdigest(),
        "inputs": cut,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return answer


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("sources_dir", type=Path)
    ap.add_argument("bench_dir", type=Path)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n", type=int, default=10)
    args = ap.parse_args()
    cfg = RunConfig.from_yaml(args.config)
    s = Settings()
    client = make_client(
        cfg.backend,
        cfg.model,
        ollama_host=s.ollama_host,
        num_ctx=cfg.num_ctx,
        max_output_tokens=cfg.max_output_tokens,
        allow_cloud=cfg.allow_cloud,
        api_key=s.api_key,
        api_base_url=s.api_base_url,
    )
    sources = {
        c.id: DataSource.model_validate_json((args.sources_dir / f"{c.id}.json").read_text()) for c in cfg.codebooks
    }
    out = args.bench_dir / f"b0_seed{args.seed}"
    answer = run_b0(cfg, sources, client, out, args.seed, args.n)
    print(f"B0: {len(answer.gaps)} gaps -> {out / 'answer.json'}")


if __name__ == "__main__":
    main()
