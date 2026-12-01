# MMF architecture

This document is the contract between components. Code that disagrees with it is a bug in one or the other; fix the contract first.

## Principles that shape the code

1. **Typed handoffs only.** Components exchange pydantic models (`src/mmf/schemas/`). No component reads another's prose.
2. **Constrained by validators, not by prompts.** A prompt asks the model to use only documented variables; a validator *rejects* output that does not. Every stage runs through `llm/structured.generate`, which parses, validates, feeds errors back, and retries up to `max_retries`. Failures surface to the human; they are never silently accepted.
3. **Documentation in, never data.** MMF reads codebooks, user guides and manuscripts. It never reads row-level CDC or NCFRP data.
4. **Local by default, cloud by explicit consent.** Credentials come only from `MMF_*` environment variables (no key files), a cloud backend needs `allow_cloud: true` per run, and only institutional credentials are acceptable for this institute-funded project.
5. **Provenance for every byte of output.** `RunManifest` records input hashes, config hash, backend, model and model digest, prompt hashes, seed, temperature, and every LLM call (attempts, success, raw log file).
6. **Humans gate the science.** The run stops for review after B (the schema map: the investigator edits the JSON and approves) and after C (the shortlist: the investigator ticks the gaps to pursue and approves). D and E run only on what was approved.
7. **Reproducibility is measured.** Seeds and temperatures are fixed per stage and logged, but identical outputs are not assumed (C1 samples at 0.9). Internal validation (README, Phase 2; protocol in `evaluation_protocol.md`) measures run-to-run agreement.

## Data flow

```
manuscripts (pdf/docx/md/txt)    ──► ingest.pdf ──► Document(pages[])
codebooks  (pdf/xlsx/docx/txt)   ──► ingest.pdf ──► Document ──► ingest.codebook ──► DataSource(variables[])
                                                            pass1 regex  + pass2 LLM  → reconcile (name must appear on cited page)
                                                         └► ingest.audit ──► sources/<id>.audit.json (independent check, see below)

Document ───► A  a_decompose   ──► ManuscriptDecomposition   (per chunk: profile call + claims call; validator: every quote verbatim;
                                                               gate: ≥1 variable and ≥1 claim per manuscript, else stop)
A + DataSource ► B  b_schema_map ──► SchemaMap               (validator: variable ∈ DataSource, compatibility ∈ enum,
                                                               concept ∈ concepts sent, ≥1 mapping; refuses an empty concept list)
B + A + DataSource ► b_crosscheck ──► B_check.json          (embedding pathway; flags only)   ⏸ review_B.md
A + B ──────► C  c_gaps         ──► GapSet                   (legacy, used by `mmf run`; validator: claim ids exist, refs resolve,
                                                               exactly n gaps, prior_art) ⏸ review_C.md
C ─────────► D  d_strategy      ──► StrategySet              (validator: all refs resolve, enum design/model, rate models need an
                                                               offset or a denominator_source, derived inputs resolve)
D + DataSource ► E e_feasibility ──► FeasibilitySet          (deterministic resolution + year overlap + cross-source; LLM caveats)
all ────────► report.markdown   ──► report.md
```

Codebook sources live in `data/codebooks/` and `data/documentation/`. `ingest/pdf.py` loads `.pdf` (pymupdf), `.xlsx`, `.docx` and plain `.md`/`.txt`.

### Redesigned Component C (C0–C5, `mmf ideate`)

`mmf run` runs C0–C5 after B is approved and stops at the shortlist; once gaps are ticked and approved, `Run.stage_c_select` writes `C_selected.json` and D and E run on it. `mmf ideate CONFIG --run-dir DIR` runs C0–C5 alone (`Run.ideate`). `c_mode: legacy` in the config makes `mmf run` call the one-call `c_gaps` instead (`C_gaps.json`, `review_C.md`). Modules: `components/c_ideas.py` (C0, C1), `components/c_narrow.py` (C2–C5), `components/roles.py` (source roles). Schemas: `schemas/ideas.py`.

```
DataSource + B ─► C0 c_ideas.build_inventory ──► DataInventory   C_inventory.json   (every variable grouped into topic domains;
                                                                                     338 domains in the SUID run)
A + C0 + roles ─► C1 c_ideas.generate_ideas  ──► IdeaPool        C_ideas.json, C_ideas.md, C_domain_matches.json
                     6 designs × seeds [0, 1, 2] × 5 ideas, temperature 0.9 (c_ideation_temperature)
C1 ────────────► C2 c_narrow.dedupe           ──► DedupedPool     C_dedupe.json      (mxbai cosine ≥ 0.93 joins a group)
C2 + sources ──► C3 c_narrow.ground_ideas     ──► Grounding       C_grounding.json   (two turns: free-text reasoning at 0.7,
                     then JSON at 0 against the nearest variables; design checks in code)
C3 ────────────► C-L c_literature.check_gaps ──► LiteratureCheck  C_literature.json, literature/<engine>/*.json
                     (only with a `literature:` block; answered gaps are dropped before C4)
C-L ───────────► C4 c_narrow.rate_importance + shortlist ──► Shortlist  C_shortlist.json
C4 ────────────► C5 c_narrow.review_markdown ──► review_C_shortlist.md  ⏸ the investigator picks 5 of 10
```

- **Designs (C1).** From the tuning folder's `designs.yaml` (package defaults, also `c_ideas.DESIGNS`): `case_population`, `exposure_rates`, `case_case`, `case_only`, `trends`, `measurement`. Each states the roles it needs (case series, population reference, denominator). Each idea names its sources by role.
- **Grounding (C3).** The JSON turn's source, variable and design enums are narrowed per call. Code checks roles, design needs, variables and cited claims, and, as the tuning's `checks` say, survey weights and rate wording without a denominator. On the final attempt a bookkeeping salvage (`fix_bookkeeping`) drops stray variables and idle sources, adds missing survey weights and fixes cited-claim lists; every fix is recorded in `salvaged`. Years outside a source's `period` never reject an idea: they are recorded as `years_to_acquire`. With the check `years_not_a_limitation`, a not-groundable verdict that rests on years is also sent back. A model verdict of not groundable goes to `dropped` with its reason.
- **Literature check (C-L; 2026-11-30).** Novelty in C4 only measures distance from the input papers, so a well-known finding (e.g. "does maternal smoking during pregnancy increase SUID risk?", benchmark Q736) could pass. With a `literature:` block in the config (`LiteratureConfig`), each grounded gap is checked against the wider literature before C4. (1) The model writes 2–4 PubMed queries and 2 plain-language web searches (`c_lit_queries.md`); code requires every query to name an exposure term and an outcome term, and adds the gap statement itself as a layperson's search. (2) Code searches PubMed (E-utilities, relevance order, publication types), Europe PMC and Google (in a Chrome window the investigator starts with a debug port; `literature/google_chrome.py`, the Epic Cosmos scraper's pattern). Every response is saved under `literature/<engine>/` and reruns read the snapshot. Records are merged by PMID, DOI or URL in round-robin rank order; meta-analyses and systematic reviews go first in the judge's input (`max_records`, default 60). (3) The model judges `answered`, `partly_answered` or `open` (`c_lit_judge.md`); code checks that every cited record was retrieved and every quote (5+ words) occurs verbatim in it, and that a non-open verdict cites evidence. (4) `answered` gaps are dropped before C4 and listed with their evidence under "Excluded as already answered" in `review_C_shortlist.md`; shortlisted gaps show their verdict and closest records; a picked gap's prior art gains the check's finding in `C_selected.json`. A failed search or call keeps the gap and flags it ("Literature check incomplete"). `mmf litcheck QUESTIONS.json --out DIR` runs the same check on any list of questions (e.g. both benchmark arms). The stage key covers the gaps, the settings, both prompts, `LIT_LOGIC_VERSION` and the model; without the block no key changes.
- **Scoring (C4).** Novelty = 1 − max cosine to any claim extracted from a ground-truth paper. Feasibility = share of required variables with documented levels or type. Importance (1–5) is a model rating, calibrated by the tuning's importance anchors and goals, that only filters (`c_min_importance`, default 3). Score = novelty × feasibility. The shortlist (tuning `shortlist.size`, else `c_shortlist`, default 10) skips gaps too similar to one already chosen (`c_shortlist_max_similarity`).
- **Review (C5).** `review_C_shortlist.md` lists the funnel counts, the selection rule and the shortlisted gaps with checkboxes, under front matter `approved: false`. The investigator ticks gaps (`## [x] G..`) and runs `mmf approve RUN C_shortlist`, which refuses if nothing is ticked (`--pick-top N` ticks the first N for unattended runs). The file is rewritten only when the shortlist itself is regenerated, so ticks survive re-runs.
- **Hand-off to D.** `C_selected.json` (`SelectedGaps`) holds the ticked `GroundedGap`s under their own ids. For such a gap D is offered the gap's own variables as well as B's mapped ones (gaps built on NEW domains use variables B never mapped), and the outcome must be a variable of one of the gap's case sources.
- **E.** Blockers come from code only (an unresolved variable, no common year, a rate model without a denominator). A blocker the model states is kept under `unconfirmed_blockers` for the reviewer and does not change the verdict: the model's blockers flipped between two runs on identical documentation (SUID report v1 vs v2).
- **Checkpoints.** Every accepted call is saved under `checkpoints/C_inventory/`, `C_ideas/`, `C_ground/` and `C_importance/`, so an interrupted run resumes. Stage caches use `C_inventory`, `C_ideas`, `C_ground` and `C_shortlist` keys, which include the prompt hashes and logic versions (`C1_LOGIC_VERSION`, `C3_LOGIC_VERSION`).
- **SUID run (2026-11-19).** 85 ideas → 78 grounded, 2 not groundable, 5 failed → 10 shortlisted.

### Tuning folder (`tuning.py`)

Everything the investigator brings besides the data dictionaries lives in one folder per project, named by
`tuning:` in the run config (`mmf init` writes a template; `src/mmf/tuning_defaults/` holds the package defaults,
which are neutral):

| File | Holds | Reaches |
|---|---|---|
| `papers/ground_truth/` | established findings (`Run.ground_truth`) | A, B, C0 used marks, C1 "already studied", C3 prior art, C4 novelty, D |
| `papers/future_directions/` | open questions to pursue (`Run.future_directions`) | A, C1 (`directions_text`), C3 (support, not prior art), C4 importance, D claim lookup |
| `primer.md`, `goals.md`, `assumptions.md` | the stance, aims and rules | primer of C1, C3, C4; assumptions also D |
| `designs.yaml` | the C1/C3 designs (`tuning.Design`) | C1, C3 |
| `importance_anchors.md` | ideas judged important | C4 |
| `tuning.yaml` | prompt examples, `schema_examples` (examples in D's Strategy field descriptions and retry messages; `d_strategy.llm_strategy`), reviewer, importance scale, `checks`, shortlist size and pick, paper order | A, C0, C1, C3, C4, D, E |

Mechanism: prompt files carry reserved slots (`$tuning_*`, `$example_*`, `$check_*`, `$opt_*`). `Run` activates its
tuning around every stage (`tuning.activated`), and `prompts.load_prompt` fills the slots *before* hashing, so a
prompt hash is the hash of the text the model saw. `$opt_*` slots are empty unless future-directions papers exist,
so adding none leaves every hash unchanged. Checks not carried by prompt text (`Checks`) and the future-directions
decompositions are appended to the C1, C3 and D keys only when they differ from the pre-tuning behaviour
(`LEGACY_CHECKS`). The run directory records `tuning.json`, and the manifest `tuning_source` and `tuning_sha256`.
The config's `manuscripts:` list is read as ground truth, and `c_reference_ideas` as importance anchors (not both).

The SUID tuning (`examples/suid/tuning/`) reproduces every prompt of the November 2026 runs byte for byte
(`tests/unit/test_tuning_golden.py` against `tests/fixtures/legacy_prompts/`), so those runs keep their caches. The
source roles are not tuning: they are the method, declared per source below and checked in code.

### Source specification (`SourceSpec`, `config.py`)

Each entry under `codebooks:` in a run config describes one source. Besides `id`, `path`, `title` and `llm_extract`:

| Field | Meaning |
|---|---|
| `roles` | `case` (case series; outcomes come only from these), `denominator` (population at risk), `reference` (exposure prevalence in the general population; never an outcome). Empty = a lookup list, not a dataset. `denominator: true` implies the `denominator` role. |
| `population` | Who the records cover. Shown to C. |
| `unit` | What one record is (e.g. one live birth). |
| `years`, `period` | Period covered, as text and as `[first, last]` years held. Years outside `period` are recorded as years to acquire, never a rejection. |
| `weight_variable` | Survey weight every prevalence from this source must use (e.g. `WTANAL`). C3 adds it if missing. |
| `linkage` | What the records can be linked to. Without a linkage, case–reference comparisons are group-level. |
| `geography` | Geographic detail available, including none. |
| `missing` | How missing and don't-know answers are coded. |

`roles.role_problems` stops the run (`StageInputError`) if the roles are inconsistent with the sources.

## Independent pathways (checks that share no logic with what they check)

Each pathway is a second, differently built way of answering the same question. It flags disagreement and never overrides or repairs the primary output.

**Ingestion audit** (`ingest/audit.py`, run on every ingest including cache hits). It shares no regexes, helpers or stopwords with `ingest/codebook.py`.
- *Anchor reconciliation (hard).* Every NVSS `Position / Len / File-flag` header must correspond to exactly one extracted variable with the same position and file flag. Otherwise ingestion stops with `StageInputError`, so a codebook silently missing variables never reaches B. On 2026-11-09 this found 25 `cdc_linkco15` variables the parser dropped (mixed-case names such as `OEGest_Comb`, inline labels, split names).
- *Identifier census (soft).* Codebook-style identifiers standing alone on a line, or in a table's first cell, that are not extracted names are listed in `sources/<id>.audit.json`, and their count becomes a manifest warning. Most entries are SAS format names and capitalized prose. On 2026-11-09 the census exposed PRAMS sections without a Q# column (birth-certificate, analytic and forced-skip variables), which added about 520 PRAMS variables.

**Stage B embedding cross-check** (`components/b_crosscheck.py`, local `mxbai-embed-large` through Ollama). Each variable is embedded as `NAME: label. Values: up to 8 levels.` (layout notes such as position and format are dropped). Each concept is embedded as `concept (role): operationalization` with mxbai's query prefix. For every (concept, source), the pathway compares B's LLM mapping with the embedding top-k (default 10):
- `agree`: the LLM's variable is in the top-k.
- `llm_outside_topk`: a possible stretch or wrong mapping.
- `possible_miss`: the LLM mapped nothing, but the top candidate's cosine is ≥ `b_check_miss_threshold`.
- `both_none`: neither pathway finds a match.

`review_B.md` lists the first two verdicts above the JSON.
- The check has its own cache entry (`B_check`), so it never invalidates B.
- `b_crosscheck: false` turns it off (needed for the validators-off ablation).
- Vectors are cached under `.cache/embeddings/<model>/<digest>/`.

*Threshold calibration (2026-11-09, provisional): 0.65.* On the SUID run, the best-candidate cosine was 0.65–0.81 for the SUID-relevant concepts (sex→`SEX` 0.81, gestational age 0.79, maternal BMI 0.79, smoking 0.72, bed sharing→`CIRroomshare` 0.65). For the ~32 mouse/neuron literature concepts it was 0.55–0.68, and 3 of them exceed 0.65. A false flag costs a reviewer a glance, while a miss is what the check exists to catch, so the threshold sits at the bottom of the SUID-relevant range. Recalibrate on reviewed B output.

**Not done, deliberately:** using embedding retrieval to narrow the variables shown to the LLM would speed up B a lot, but it would make the two pathways dependent. That needs its own design and evaluation decision.

## Schemas (src/mmf/schemas)

| Model | Produced by | Key invariants |
|---|---|---|
| `Variable`, `DataSource` | ingest.codebook | `Variable.name` exactly as printed; `page` cited. |
| `VariableRef(source_id, name)` | B, C, D | Must resolve via `validate.grounding.resolve_refs`. |
| `Claim(id, kind, statement, quote, page)` | A | `quote` verbatim (normalized whitespace/ligatures; fuzzy ≥0.92 fallback for PDF noise). |
| `ChunkProfile`, `ChunkClaims` | A (LLM-facing) | every field `required` in the JSON schema: a grammar-constrained decoder may omit any non-required key, which is how Component A once returned claims only. Never add defaults to LLM-facing models. |
| `ManuscriptDecomposition` | A | claim ids unique and prefixed by manuscript id; variables deduplicated by (concept, role); ≥1 variable and ≥1 claim (missing designs/model classes are manifest warnings). |
| `SchemaMap.mappings[ConceptMapping]` | B | `variable` null ⇔ `compatibility == "none"`; `concept` is a name that was sent, canonicalized (case, trailing "as <role>") with the rewrite count in manifest warnings. The LLM decodes into `SchemaMapOut`/`MappingOut`, with every field required. |
| `CodebookAudit`, `SchemaCheck` | ingest.audit, b_crosscheck | Independent checks; never consumed by a stage. |
| `KnowledgeGap` | C (legacy) | ≥1 supporting claim, ≥1 required variable, non-trivial `prior_art`. |
| `DataInventory`, `IdeaPool`, `DedupedPool`, `Grounding` (`GroundedGap`), `Shortlist` (`GapScore`) | C0–C4 (`schemas/ideas.py`) | `Idea` and `GroundingAnswer` are LLM-facing: every field required. `GroundedGap` extends `KnowledgeGap` with design, sources by role, period, reasoning, `years_to_acquire` and `salvaged`. |
| `Strategy` | D | `design: StudyDesign`, `model_class: ModelClass` (enums in `validate/vocab.py`); interactions have ≥2 refs. A rate model needs an `offset` variable or a `denominator_source` (a source with the `denominator` role; the denominator is its record count per stratum). `outcome.subtypes` lists outcome codes analysed separately (e.g. R95, W75, R99). `derived` declares computed variables (e.g. PCA = `COMBGEST + AGED / 7`) whose inputs must resolve; refer to them as `{source_id: "derived"}`. `time_scale` is the time axis for time-to-event or time-stratified models, or null. Every field is required. |
| `FeasibilityReport` | E | `feasible` ⇔ no blockers and all refs resolved; `not_assessed` always lists power and causality. |
| `RunManifest` | pipeline | one `LLMCallRecord` per generate() call. |

## LLM layer (src/mmf/llm)

- `base.LLMClient` protocol: `complete_json(system, user, json_schema, seed, temperature)`.
- `ollama.OllamaClient` (default): schema-constrained decoding (`format=<json schema>`), `seed`, `temperature`, `num_ctx`; captures the model digest.
- `openai.OpenAICompatibleClient`: any OpenAI-compatible endpoint (`MMF_API_BASE_URL`), `response_format=json_schema`, `seed`; logs `system_fingerprint`. Constructed only when the run config sets `allow_cloud: true` and `MMF_API_KEY` holds an institutional credential; the manifest records `allow_cloud`. Never for restricted documents.
- `claude_code.ClaudeCodeClient` (2026-11-30): one `claude -p --output-format json [--json-schema]` process per call, with `--system-prompt-file`, `--tools ""`, `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`, `--setting-sources ""`, in an empty temporary directory, with `ANTHROPIC_API_KEY`/`ANTHROPIC_AUTH_TOKEN` removed so only the logged-in seat is used. `history` is written into the one user message. Rate-limit and overload errors back off (30 s to 15 min) and retry. The model digest is the model that answered (from `modelUsage`) plus the CLI version. No seed or temperature: reproducibility comes from the logs and stage caches. Needs `allow_cloud: true`. `effort` (config) enters the stage keys as `model@effort`; without it the keys are unchanged.
- `prompts.load_prompt(name)`: reads `prompts/<name>.md` (`## system` / `## user` sections, `$placeholders`), fills the tuning slots, returns the sha256 of the filled text. `load_primed_prompt` puts the scientific primer (with the source-role table) in front of a task prompt (C1, C3, C4).
- `structured.generate(...)`: the only call site. Returns `(object, LLMCallRecord)`; raises `GenerationFailedError` after retries. Writes a full transcript JSON per call to `llm_log/`.

## Run directory

```
runs/<UTC timestamp>_<config hash[:8]>/
  manifest.json        provenance (see above); `sessions` lists the git commit, dirty flag and tuning hash of
                       each invocation whose code or tuning differed from the one before
  config.yaml          the RunConfig actually used
  tuning.json          the tuning actually used (folder merged with the defaults)
  sources/<id>.json    DataSource per codebook; <id>.rejected.json = LLM proposals that failed reconcile;
                       <id>.audit.json = ingestion audit (anchors, identifier census)
  A_<paper>.json       one per ground-truth and future-directions paper
  B_schema.json  B_check.json  review_B.md
  C_gaps.json    review_C.md                     (`c_mode: legacy` only)
  C_inventory.json  C_ideas.json  C_ideas.md  C_domain_matches.json
  C_dedupe.json  C_grounding.json  C_shortlist.json  review_C_shortlist.md   (C0–C5)
  C_selected.json                                 the gaps ticked in the shortlist: D's input
  D_strategies.json
  E_feasibility.json
  report.md
  llm_log/<ts>_<stage>.json   A: A_<ms>_<chunk>_{profile,claims}; B: B_schema_map_<group>_<concept batch>
  checkpoints/{B,C_inventory,C_ideas,C_ground,C_importance}/   one file per accepted call; resumes a stopped run
```

Stage caching: `manifest.stage_hashes[stage]` is the sha256 of the stage's inputs (upstream JSON + model + relevant config + the stage's prompt hashes, so editing a prompt reruns that stage; ingestion also includes `codebook.PARSER_VERSION`, so a parser fix re-ingests). A stage reruns only if that hash changed or its file is missing. Editing `B_schema.json` by hand therefore invalidates C, D, E automatically.

## Review checkpoints

`review_B.md` / `review_C.md` are rendered with front matter `approved: false`. The pipeline exits with code 2 and prints the resume command. The investigator inspects, optionally edits the stage JSON, then sets `approved: true` (or `mmf approve <run_dir> B`) and re-runs. The approved JSON, not the markdown, feeds downstream stages.

The C shortlist is reviewed in `review_C_shortlist.md` by ticking gaps; see *Review (C5)* above. `mmf approve RUN` (no stage) approves whichever review is waiting.

## Parser versions, sparse B and kept sources

- `ingest/codebook.PARSER_VERSION` is part of every source's ingest key. Version 5 (2026-11-25) reads NVSS field headers that have no file-flag cell (the death-record section of the linked birth/infant death guide; a Len cell must agree with its Position cell, which tells a header from a value followed by a number), "value label" on one line, value lists that continue on the next page of the layout, and a PRAMS name wrapped onto two lines.
- A parser change re-ingests every source, which changes B's key. `mmf run --keep-sources` keeps the sources a run directory already holds (the document hash must still match) so a reviewed B and everything after it stay valid; the manifest records a warning.
- `b_sparse` (default true): B's prompt (`b_schema_map_sparse.md`) asks only for real mappings; `b_schema_map.fill_none_rows` writes the "none" rows. The embedding cross-check is the guard against a match the model left out.
- A hand-edited `B_schema.json` is validated against the sources when it is reloaded.

## Evaluation switches

- `validators: false` (config): the L− ablation. `structured.validators_off` makes `generate` accept the first answer that parses; salvage and content retries are off, and so is the B cross-check. The grammar, the ingestion audit and the empty-stage stops remain. The manifest records `validators: false`, the report carries a banner, and a run directory cannot switch setting.
- `extends: other.yaml` and `papers_only: [file names]` (config): variants that state only what differs, e.g. the single-paper runs of the recovery metric.
- `evaluation/baseline_b0.py`: the B0 baseline, one plain prompt with the papers, the role table and the dictionaries cut to the context window (what was cut is recorded), answered in the fields `benchmarks/biomni/score.py` scores.
- `tests/integration/record_cassette.py`: records the cassette the default-flow replay test uses.

## Failure modes that stop a run

- `GenerationFailedError`: a stage's output still failed validation after `max_retries` re-prompts. The failed call is recorded in the manifest (it counts toward grounding-rate metrics).
- `StageInputError`: a stage's input is unusable, e.g. Component A extracted no variables or no claims from a manuscript, or Component B received no concepts. The CLI exits with code 1. Empty input is never passed downstream, because a model would fill the gap with something ungrounded that validators cannot catch (B once mapped codebook labels onto themselves).

## Extending to a new domain

1. `mmf init PROJECT`, then fill the tuning folder: papers, goals, assumptions, primer, designs, examples, checks (see its README).
2. Add the dataset's documentation, give it a `SourceSpec` entry with its roles, and, if its layout is new and you set `llm_extract: false`, a deterministic pass in `ingest/codebook.py` (keep the reconcile rule unchanged). With `llm_extract: true` the LLM pass reads any layout, slowly.
3. Extend `validate/vocab.py` enums if the domain needs designs or model classes not listed. Do not relax validators.
4. Prompts are domain-neutral; domain knowledge enters through the papers, the codebooks and the tuning folder.

## What MMF does not do

No statistical modelling, no inference, no power calculation, no causal assessment, no reading of row-level data. Every report says so.
