# MMF: Manuscript-to-Model Framework

MMF turns what a field already knows (papers) and what its data can measure (data dictionaries) into a shortlist
of research questions that are new, important and answerable with those data, each with a study design, the
exact variables it would use, and what it cannot establish. It runs on a local language model, and every model
answer is checked in code before it is used.

MMF does not analyse data, fit models or draw conclusions. It reads documentation only: papers, codebooks, user
guides and data dictionaries, never row-level data. The investigator reviews and chooses at every decision point.

## How it works

```
papers (ground truth, future directions) ─► A  decompose: claims (quoted, verified), variables, designs
data dictionaries ─► ingest: every documented variable (deterministic parsers, LLM pass optional)
A + ingest ──────► B  map the papers' concepts onto documented variables   ⏸ review
B ───────────────► C0 inventory: every variable grouped into topic domains, marking those the papers already use
                   C1 ideas: one call per study design and seed, sampled for range (temperature 0.9)
                   C2 dedupe near-duplicate ideas (embeddings)
                   C3 ground each idea: free-text reasoning, then a JSON answer checked in code against the
                      variables, the source roles and the design
                   C4 score: novelty (distance from the ground-truth claims), feasibility, importance (filter only)
                   C5 shortlist for review                                  ⏸ the investigator picks
picks ───────────► D  strategy: outcome, exposures, interactions, model class, derived variables
D ───────────────► E  feasibility: blockers from code checks, caveats from the documentation
```

Three ideas carry the method:

- **Source roles.** Each data source plays one or more roles: a **case series** (where outcome events come from), a
  **denominator** (the population at risk), or a population **reference** (exposure prevalence, with its survey
  weight). The roles decide which comparisons are possible at all: no rate without a denominator source, no
  outcome from a reference survey, group-level comparisons unless records are linked. They are checked in code.
- **Generate, then narrow.** Many ideas are sampled across study designs built on the roles, then grounded one by
  one against the documented variables and scored. Novelty is measured, not asked for.
- **Checks in code, not in prompts.** Answers are decoded against a JSON schema whose allowed values are narrowed
  per call (only real source ids, variable names and claim ids), validated in code, and re-prompted with the
  problems when they fail. Every call is logged with its prompt hash, seed and temperature; every stage is cached
  on the hashes of its inputs.

Details: [docs/method.md](docs/method.md) (the method, for readers of the paper) and
[docs/architecture.md](docs/architecture.md) (the code).

## Install

Requires Python 3.12, [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```bash
git clone -b release https://github.com/rickerazo/Nexus.git mmf && cd mmf
uv sync
ollama serve &                     # if it is not already running
ollama pull qwen2.5:14b            # generation (any Ollama model can be configured)
ollama pull mxbai-embed-large      # embeddings (B cross-check, C dedupe, grounding, novelty)
uv run pytest                      # no model needed
```

## First run: the minimal example (minutes)

```bash
uv run mmf run examples/minimal/config.yaml                    # stops for review after B (the schema map)
uv run mmf approve runs/<run> B                                # after checking runs/<run>/review_B.md
uv run mmf run examples/minimal/config.yaml --run-dir runs/<run>      # C0-C5; stops at the shortlist
#   tick the gaps you want in runs/<run>/review_C_shortlist.md:  ## [x] G2 ...
uv run mmf approve runs/<run> C_shortlist
uv run mmf run examples/minimal/config.yaml --run-dir runs/<run>      # D and E on your picks; writes report.md
```

`make smoke` runs the minimal example end to end, approving the review stops and ticking the top gap for you.

## Use MMF for your own research

```bash
uv run mmf init my_project          # writes my_project/config.yaml and my_project/tuning/
```

1. **Papers.** Put the papers that define what is already known in `my_project/tuning/papers/ground_truth/`
   (novelty and prior art are measured against them). Put papers whose open questions should steer new ideas
   (reviews, research agendas, calls for proposals) in `my_project/tuning/papers/future_directions/`; they are never
   counted as prior art. PDF, Word, Markdown or text. `scripts/fetch_pubmed.py` turns PubMed queries into one
   abstracts document.
2. **Data dictionaries.** List your codebooks or data dictionaries in `my_project/config.yaml`, each with its
   roles, population, unit, years held, linkage, survey weight and missing-data codes. Documentation only.
3. **Tuning.** Everything you bring besides the data lives in `my_project/tuning/` (see its README):

   | File | What you put there | Stages it reaches |
   |---|---|---|
   | `goals.md` | What the research should serve | C1, C3, C4 |
   | `assumptions.md` | Facts and rules taken as given | C1, C3, C4, D |
   | `primer.md` | The scientific stance the model reasons from | C1, C3, C4 |
   | `designs.yaml` | The study designs ideas are generated and checked in | C1, C3 |
   | `importance_anchors.md` | Ideas you judge important (calibration only) | C4 |
   | `tuning.yaml` | Examples shown in prompts, optional checks (survey weights, rate wording, whether years not held count against a question), shortlist size and pick | A, C0, C1, C3, C4, D, E |

   Every file and key is optional; whatever you leave out keeps the package default.
4. **Check** what the model will see: `uv run mmf prompts my_project/config.yaml --out my_project/prompts`.
5. **Run** as above with `my_project/config.yaml`. Long runs: `scripts/run_pipeline.sh my_project/config.yaml`.
   `mmf approve runs/<run>` approves whichever review is waiting.

Each prompt is hashed after your tuning is filled in, so a run directory records exactly what steered it
(`tuning.json`, and `tuning_sha256` in `manifest.json`), and an edit re-runs only the stages it reaches. For an
evaluation, fix the tuning before the first scored run and report it with the results.

## Worked example: sudden unexpected infant death

[`examples/suid/`](examples/suid/) is the proof of concept the method was developed on: two manuscripts on the
developmental timing of sudden unexpected infant death and on the sleep environment, the lab's PubMed abstracts,
and seven public data dictionaries (CDC linked birth/infant death and natality files, the National Fatality Review
Case Reporting System codebook, PRAMS Phases 7 and 8). Its tuning reproduces, byte for byte, every prompt of the
runs reported in the paper (`tests/unit/test_tuning_golden.py`).

- First full run (November 2026, `qwen2.5:14b`): 85 candidate ideas → 78 grounded, 2 judged not groundable,
  5 failed → a shortlist of 10.
- This branch's SUID config is the configuration of those runs (it keeps `b_sparse: false` and the `cdc_codenames`
  lookup list). For a new run, set `b_sparse: true`: B then takes a fraction of the time.
- Benchmark against [Biomni](https://github.com/snap-stanford/Biomni) on the same inputs and the same local model
  (`benchmarks/biomni/`): all 10 MMF questions passed every code check, against 1 of 17 Biomni questions. Biomni was
  built for frontier cloud models, so this tests it outside its intended setting. A blinded expert rating of the 27
  questions is pending.

The run artifacts (model logs, checkpoints, outputs, scores, blinded rater sheets), the development history,
plans and reports are on the [`main` branch](https://github.com/rickerazo/Nexus/tree/main) (`runs/`, `docs/`).

## Backends and privacy

The default backend is local Ollama: nothing leaves the machine and no credential is needed. An OpenAI-compatible
backend (`backend: openai_compatible`) exists for institutional endpoints; it refuses to run unless the config sets
`allow_cloud: true` and `MMF_API_KEY` is exported (see `.env.example`). `backend: claude_code` (with `model: opus`
or `sonnet`) runs Claude through the Claude Code CLI on your logged-in seat; it also needs `allow_cloud: true`. It
takes no seed or temperature, so reruns are reproducible from the call logs and caches, not by calling the model
again. Use only credentials or seats your institution allows, and never send restricted documents to a cloud
backend.

## Limitations

- Output quality depends on the papers and the documentation; a variable that is not documented cannot be used.
- MMF does not assess statistical power or causal validity, and does not replace the investigator's judgement.
- The deterministic codebook parsers cover tabular dictionaries and the NVSS and PRAMS layouts; other layouts need
  the slower LLM extraction pass (`llm_extract: true`) or a new parser.
- Novelty is distance from the claims of the ground-truth papers, not from the whole literature; raters should
  search the literature themselves (`evaluation/rubric.md`).

## Repository

| Path | What it is |
|---|---|
| `src/mmf/` | The package: `components/` (A–E), `ingest/`, `llm/`, `prompts/`, `schemas/`, `validate/`, `tuning.py`, `tuning_defaults/`, `pipeline.py`, `cli.py` |
| `examples/` | `minimal/` and `suid/` (config, tuning, papers, data dictionaries) |
| `tests/` | Unit tests and a replay integration test (recorded model answers; no model needed) |
| `evaluation/` | Rubric, rater sheet template, `analyze_eval.py`; protocol in `docs/evaluation_protocol.md` |
| `benchmarks/biomni/` | The Biomni comparison: input export, sandboxed runner, shared scorer |
| `scripts/` | `run_pipeline.sh` (long runs), `smoke.sh`, `fetch_pubmed.py` |
| `docs/` | `method.md`, `architecture.md`, `evaluation_protocol.md` |

## Citing

If you use MMF, please cite it as described in [CITATION.cff](CITATION.cff).

## License

MIT for the code and the tuning files. The documents in `examples/suid/data/` and the papers in
`examples/suid/tuning/papers/` keep their own terms; `examples/suid/data/README.md` gives each file's source.

## Author

Ricardo Erazo, PhD, Seattle Children's Research Institute.
