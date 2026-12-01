# Manuscript-to-Model Framework (MMF) AKA Nexus

A structured, human-in-the-loop pipeline for translating scientific manuscripts and dataset documentation into testable, data-aligned research strategies.

---

## Overview

The **Manuscript-to-Model Framework (MMF)** formalizes a critical but underdeveloped step in scientific research:

> translating existing knowledge into feasible study designs.

In practice, researchers must:
- read prior manuscripts
- identify knowledge gaps
- map those gaps to available datasets
- define appropriate analytical models

This process is:
- manual
- time-intensive
- investigator-dependent
- not reproducible

MMF provides a structured, reproducible approach to this step by combining:

- **manuscript-level knowledge extraction**
- **dataset schema mapping**
- **constrained generative AI assistance**
- **explicit feasibility validation**

Importantly, MMF does **not** perform statistical analysis or generate conclusions.
All scientific decisions, modeling, and interpretation remain under human control.

---

## Motivation

Recent work in SUID (Sudden Unexpected Infant Death) has shown that:

- aligning infants by **postconceptional age (PCA)** reveals developmental structure in risk
- important effects (e.g., sex differences) are **time-dependent**, not constant

However, identifying these structures required:
- iterative hypothesis refinement
- manual alignment between theory and data
- repeated model experimentation

MMF is motivated by the need to **systematize this reasoning process**.

---

## What MMF Produces

MMF does not produce results or papers.

It produces **structured research strategies**, including:

### 1. Knowledge Gaps
- Explicit, testable
- Consistent with prior manuscripts
- Constrained by available data

### 2. Research Strategies
Each strategy includes:
- research question
- outcome definition
- exposure variables
- interaction structure
- recommended study design
- appropriate model class
  - e.g., logistic regression
  - negative binomial models
  - time-stratified approaches

### 3. Feasibility Mapping
- variable availability across datasets
- measurement compatibility
- missingness and limitations
- dataset-specific constraints

---

## Core Principles

### 1. AI as assistant, not decision-maker
- AI proposes structured outputs
- humans validate, select, and implement

### 2. Constrained generation
All outputs must be:
- grounded in real dataset variables
- consistent with known study designs
- analytically feasible

### 3. Reproducibility
- every input is hashed, and every model call is logged with its prompt, seed and temperature
- seeds and temperatures are fixed per stage; most stages run at temperature 0
- idea generation (C1) samples at temperature 0.9 on purpose, so outputs are not assumed identical
- run-to-run agreement is measured, not assumed

### 4. Separation of roles
| Component | Responsibility |
|----------|----------------|
| MMF | strategy generation |
| Researcher | model implementation, inference, interpretation |

---

## Architecture (High-Level)

MMF is organized as a modular pipeline:

### Component A — Manuscript Decomposition
Extract:
- variables
- conceptual structure
- modeling approaches
- known limitations

---

### Component B — Data Schema Mapping
Parse dataset documentation to identify:
- available variables
- measurement definitions
- overlaps and inconsistencies

---

### Component C — Knowledge Gap Identification
Generate many candidate questions, then narrow them to a shortlist for the investigator (`mmf ideate`):
- **C0 inventory:** group every documented variable into topic domains (338 domains in the SUID run)
- **C1 ideas:** 6 study designs built on source roles (case–population, exposure rates, case–case, case-only, trends, measurement) × 3 seeds × 5 ideas, sampled at temperature 0.9
- **C2 dedupe:** merge near-duplicate ideas (embedding cosine ≥ 0.93)
- **C3 grounding:** a free-text reasoning turn, then a JSON turn checked in code against the variables and the design's role rules
- **C-L literature check** (optional `literature:` block): PubMed, Europe PMC and Google are searched for every grounded gap, and the gaps the literature already answers are dropped before any human sees them; the evidence (verbatim quotes, checked in code) is listed in the review file
- **C4 scoring:** novelty (distance from the manuscripts' claims), feasibility, and an importance filter
- **C5 shortlist:** 10 gaps in `review_C_shortlist.md`; the investigator picks 5 (both set in the tuning folder)

What the model is told (primer, goals, assumptions, designs, examples, checks) comes from the project's tuning
folder, not from the code; see [Use MMF for your own research](#use-mmf-for-your-own-research).

SUID run (2026-11-19): 85 ideas → 78 grounded, 2 not groundable, 5 failed → 10 shortlisted.

---

### Component D — Strategy Generation
For each gap:
- define research question
- map variables
- propose interaction structures
- recommend model class

---

### Component E — Feasibility Mapping
Evaluate:
- data availability
- compatibility across sources
- modeling constraints

---

## System Design

### Language Model Layer
- Runs a local LLM through Ollama by default (`qwen2.5:14b`); any Ollama model can be configured
- Designed for:
  - privacy
  - reproducibility
  - offline execution

---

### Application Layer (Python)
- modular pipeline implementation
- structured input/output (JSON or YAML)
- reproducible runs

---

### Output Layer
- human-readable reports
- machine-readable strategy objects

---

## Development Plan

### Phase 1 — Pipeline Construction
- define structured prompts
- implement Components A–E
- standardize output schemas

---

### Phase 2 — Internal Validation
- run MMF on known manuscript + dataset pairs
- assess:
  - feasibility of outputs
  - alignment with domain knowledge
  - novelty vs triviality

---

### Phase 3 — Proof of Concept (SUID)
Apply MMF to:

- developmental timing manuscript (PCA framework)
- sleep environment manuscript (bed sharing + exposures)

Goal:
- shortlist 10 candidate gaps, of which the investigator picks 5 for strategies
- select one
- implement using standard epidemiologic methods

---

### Phase 4 — Deployment
- package as a reusable Python tool
- enable:
  - local execution
  - domain adaptation
  - reproducible workflows

---

## Validation Strategy

MMF is evaluated on:

- **Feasibility**
  Can the proposed strategy be implemented with available data?

- **Scientific alignment**
  Does it extend prior work coherently?

- **Interpretability**
  Are outputs meaningful to domain experts?

- **Reproducibility**
  How much do outputs agree across repeated runs on identical inputs?

---

## Relevance and Innovation

MMF introduces a new layer in scientific infrastructure:

> a reproducible interface between knowledge and data

Unlike typical AI applications in science, MMF:

- does not generate conclusions
- does not replace statistical modeling
- does not operate unconstrained

Instead, it:

- formalizes expert reasoning
- enforces data realism
- supports high-dimensional hypothesis exploration

---

## Use Cases

- epidemiologic study design
- multi-dataset integration planning
- hypothesis refinement
- grant development
- cross-project synthesis

---

## Limitations

- dependent on input quality (manuscripts, data dictionaries)
- may generate low-novelty strategies without proper constraints
- does not evaluate statistical power or causal validity
- requires domain expertise for final decision-making

---

## Status

🚧 Early development (November 2026)

**Picking the project up? Start with [docs/HANDOFF.md](docs/HANDOFF.md)**: current state, what is running, and next steps.

- [x] Conceptual framework defined
- [x] Proposal and Specific Aims drafted — see [docs/outline.md](docs/outline.md), [docs/specific_aims.md](docs/specific_aims.md)
- [x] Pipeline implemented (Components A–E, validators, provenance, review checkpoints) — see [docs/architecture.md](docs/architecture.md)
- [x] Codebook ingestion for the SUID sources (CDC linked birth/infant death, CDC natality, NFR-CRS v5.1, PRAMS Phases 7–8): 6,035 documented variables, parsed deterministically and audited on every ingest
- [x] End-to-end smoke run on test fixtures with the local model; replayed in CI without a model
- [x] Component A fixed to extract variables and study design, and to stop on empty extraction (2026-11-06)
- [x] First full SUID proof-of-concept run, A–E (report v2, 2026-11-11)
- [x] Component C redesigned (`mmf ideate`: inventory, ideas by study design, dedupe, grounding with design checks in code, scoring, shortlist; 2026-11-12 to 11-19)
- [x] Benchmark against Biomni on the same local model (2026-11-19): see [the report](docs/reports/2026-11-19-mmf-first-runs-and-biomni-benchmark.md)
- [x] Project tuning folder (`mmf init`): goals, assumptions, primer, designs, examples, checks, ground-truth and future-directions papers; SUID moved to `examples/suid/` (2026-11-25)
- [x] Public `release` branch for the methods paper: the package, tests and examples without the project history (`scripts/make_release.sh`; 2026-11-25)
- [x] Blinded expert rating of the 27 benchmark questions (2026-11-30): question quality limited by the local model, and already-answered questions (e.g. Q736, maternal smoking and SUID) reached the raters
- [x] Claude as the main model through the Claude Code CLI on the institutional seat (`backend: claude_code`; 2026-11-30)
- [x] Literature check before the shortlist (stage C-L, `mmf litcheck`): PubMed, Europe PMC and Google in an attached Chrome; answered questions are dropped with their evidence (2026-11-30)
- [x] `mmf run` goes A → B → C0–C5 → D → E: the gaps ticked in the shortlist are D's input; E's blockers come from code checks (2026-11-25)
- [x] Evaluation tooling: validators-off ablation, B0 baseline, single-paper configs, offline replay of the default flow (2026-11-25)
- [x] Cheaper B (`b_sparse`) and parser 5 (linked-file death-record fields, page-crossing value lists): 6,041 variables (2026-11-25)
- [ ] Rerun D and E on the investigator's 5 picks from the SUID shortlist (waiting for the picks)
- [ ] Full SUID rerun with parser 5 and sparse B (new run directory; B reviewed again)
- [ ] Internal validation (protocol in [docs/evaluation_protocol.md](docs/evaluation_protocol.md) is a draft and must be frozen before any scored run)
- Pinned, only if funded: the Biomni benchmark with a large cloud model through an institutional endpoint

Note: the PRAMS Phase 8 Standard Section II codebook in `data/codebooks/` is a one-page document with five variables; it is parsed completely (four variables plus `ID`, which has no question number).

The exploratory scripts that preceded this package are kept read-only in [legacy/ai_for_science/](legacy/ai_for_science/).

---

## Quickstart

Requires Python 3.12 (pinned in `.python-version`), [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```bash
# 1. environment (uv manages Python 3.12 and the lockfile)
uv sync

# 2. local models (default backend; no API key needed)
ollama serve &
ollama pull qwen2.5:14b          # generation
ollama pull mxbai-embed-large    # embeddings (B cross-check, C dedupe, grounding and novelty)

# 3. tests (no LLM calls)
uv run pytest

# 4. a first run on the minimal example (minutes); it stops at two review checkpoints
uv run mmf run examples/minimal/config.yaml                    # stops for review after B (the schema map)
uv run mmf approve runs/<run> B                                # after checking runs/<run>/review_B.md
uv run mmf run examples/minimal/config.yaml --run-dir runs/<run>      # C0-C5; stops at the shortlist
#   tick the gaps you want in runs/<run>/review_C_shortlist.md:  ## [x] G2 ...
uv run mmf approve runs/<run> C_shortlist
uv run mmf run examples/minimal/config.yaml --run-dir runs/<run>      # D and E on your picks; writes report.md

# long runs: keeps the Mac awake, logs to runs/<run_dir>.log; --auto-approve skips the
# review stops (the report is then UNREVIEWED: review B and C afterwards and re-run)
scripts/run_pipeline.sh examples/suid/config.yaml runs/<run_dir> [--auto-approve]
```

## Use MMF for your own research

```bash
uv run mmf init my_project          # writes my_project/config.yaml and my_project/tuning/
```

1. **Papers.** Put the papers that define what is already known in `my_project/tuning/papers/ground_truth/` (your
   own and others' published work; novelty and prior art are measured against them). Put papers whose open
   questions should steer new ideas (reviews, research agendas, calls for proposals) in
   `my_project/tuning/papers/future_directions/`; they are never counted as prior art. PDF, Word, Markdown or
   text. `scripts/fetch_pubmed.py` turns a PubMed query into one abstracts document.
2. **Data dictionaries.** List your codebooks, user guides or data dictionaries in `my_project/config.yaml`
   (documentation only, never row-level data), each with its role: a **case** series (outcome events), a
   **denominator** (the population at risk) or a population **reference** (exposure prevalence, with its survey
   weight). The roles are the method: they decide which comparisons are possible at all.
3. **Tuning** (`my_project/tuning/`, see its `README.md`): your **goals** and **assumptions** in plain sentences,
   the scientific **primer** the model reasons from, the **study designs** ideas are generated in, ideas you judge
   important (**importance anchors**), the **examples** shown inside prompts, which optional **checks** run
   (survey weights, rate wording, whether years not held count against a question), and the shortlist size.
   Every file is optional; whatever you leave out keeps the package default.
4. **Check** what the model will see: `uv run mmf prompts my_project/config.yaml --out my_project/prompts`.
5. **Run** as in the quickstart, with `my_project/config.yaml`.

Every prompt is hashed after the tuning is filled in, and every stage is cached on those hashes, so a run records
exactly what steered it (`tuning.json` and `tuning_sha256` in the run directory) and an edit re-runs only the
stages it reaches.

Two worked examples: [`examples/minimal/`](examples/minimal/) (a made-up manuscript, research agenda and
ten-variable codebook; minutes) and [`examples/suid/`](examples/suid/) (the sudden unexpected infant death proof
of concept: two manuscripts, the lab's PubMed abstracts and seven public CDC, NFR-CRS and PRAMS codebooks; hours).
The SUID tuning reproduces the prompts of the November 2026 runs byte for byte.

Since 2026-11-25 `mmf run` uses the redesigned C (C0–C5) and continues to D and E on the gaps ticked in `review_C_shortlist.md`. `c_mode: legacy` in the config brings back the one-call Component C (`C_gaps.json`, `review_C.md`). `mmf ideate` runs C0–C5 alone on a run whose B is approved.

**LLM backends.** The default is local Ollama: nothing leaves the machine and no credential is needed. An OpenAI-compatible cloud backend (`backend: openai_compatible`) exists for institutional endpoints and for the evaluation's local-vs-cloud comparison. It refuses to run unless the run config sets `allow_cloud: true` and `MMF_API_KEY` (plus optional `MMF_API_BASE_URL`) is exported in the shell; no key file is ever loaded. This project is institute-funded: use only institutional credentials, never a personal account, and never send restricted documents to a cloud backend. See `.env.example`.

**Claude through Claude Code** (`backend: claude_code`, `model: opus` or `sonnet`, optional `effort`) calls the Claude Code CLI in headless mode on the logged-in seat; no key is involved and `ANTHROPIC_API_KEY` is removed from the call's environment. It also needs `allow_cloud: true`. Each call runs with no tools, MCP servers, settings or saved session, in an empty directory. The CLI takes no seed or temperature, so answers are not seed-reproducible: reruns replay from the call logs and stage caches. Embeddings stay on local Ollama. For this project, only Ricardo's institutional (Seattle Children's) seat is approved (2026-11-30). The binary is `MMF_CLAUDE_BIN`, else `claude` on PATH, else the one bundled with the VS Code extension.

---

## Key Takeaway

MMF does not automate science.

It **formalizes and accelerates the translation of knowledge into testable study design**, making a critical step in research:

- explicit
- reproducible
- scalable

---

## License

MIT. See [LICENSE](LICENSE).

## Citing

If you use MMF, please cite it as described in [CITATION.cff](CITATION.cff).

---

## Author

Ricardo Erazo, PhD
Seattle Children’s Research Institute

---
