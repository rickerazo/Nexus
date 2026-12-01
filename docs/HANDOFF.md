# Handoff: project state and next steps

*Last updated 2026-11-25 (Wednesday). Update this file whenever the state below changes.*

This is the entry point for anyone picking up Nexus/MMF: where the project stands, what is running, what to do next, and the decisions that are easy to get wrong. For *why* the code is built the way it is, read [architecture.md](architecture.md); for the scientific framing, [specific_aims.md](specific_aims.md).

---

## 1. Where things stand

| Area | State |
|---|---|
| Pipeline (Components A–E, CLI, report) | Implemented and tested: 146 tests (2026-11-25), lint, strict mypy, CI on every push. Redesigned C runs with `mmf ideate`. |
| Tuning folder | **Added 2026-11-25.** Goals, assumptions, primer, designs, prompt examples, checks, importance anchors and the papers (ground truth vs future directions) live in a per-project folder (`mmf init`; [architecture.md](architecture.md#tuning-folder-tuningpy)). SUID is now `examples/suid/` (config, tuning, papers); its tuning reproduces every November prompt byte for byte, and `runs/suid_poc_20261103_ideas` replays `ideate` and `run` from cache with zero model calls. Codebooks stay in `data/` (their paths are in the C3 key). |
| Codebook ingestion | 7 SUID sources parsed deterministically: **6,035 variables** in the November runs (parser v4); **6,041** with parser v5 (2026-11-25, §4 item 5), used from the next rerun. An independent audit runs on every ingest (§2). |
| Component A (manuscript decomposition) | **Fixed 2026-11-06** (commit `1407505`). Before this, every run extracted claims only; see §5. |
| Smoke run (test fixtures, local model) | Passes end to end; recorded and replayed in CI. |
| SUID proof-of-concept run | **Report v2 written Wed 2026-11-11 17:31 PST** (`runs/suid_poc_20261103/report.md`; v1 from 16:30 kept as `report.v1-2026-11-11.md`). B and C human-reviewed; D and E have no review stop. D: three incidence models with `cdc_linkco15` as the births denominator. S1 (BMI × PCA) and S3 (PCA trajectory by cause subtype R95/W75/R99) declare PCA = `COMBGEST` + `AGED`/7 and use it; **S2 (smoking × preterm birth) did not**: it stratifies by age at death and calls it "PCA windows", which no check can catch. S1 also adjusts for `COMBGEST` alongside PCA. E rated all three feasible, but v1's E rated S1 and S2 blocked from the same documentation: **E's verdicts are not stable**, and the parsing gaps behind v1's blockers (`UCOD`, `AGED`, `BMI_R`) are unchanged. See §4 item 5e. |
| Epic Cosmos | Public-intelligence stub only: [data_sources/epic_cosmos.md](data_sources/epic_cosmos.md). Not a pipeline input until the real Data Dictionary is exported from the Cosmos portal. Adding it re-runs B in full. |
| Evaluation protocol | Draft, **not frozen**. No scored runs exist yet. |
| C redesign and Biomni benchmark | Done 2026-11-19; summary report in [reports/2026-11-19-mmf-first-runs-and-biomni-benchmark.md](reports/2026-11-19-mmf-first-runs-and-biomni-benchmark.md). Blinded rating of 27 questions pending. **Pinned:** rerun the benchmark with a large cloud model only if funding provides an institutional endpoint ([plan](plans/2026-11-18-biomni-benchmark.md#pinned-follow-up-cloud-model-arm-if-funded)). |
| Repository | `github.com/rickerazo/Nexus`, public and open source under the MIT license (see `LICENSE`, `CITATION.cff`). First pushed 2026-11-06. |

Any output from a run before 2026-11-06 (`runs/suid_poc_20261026`, `runs/smoke_20261026T220417`, and the first Stage A in `runs/suid_poc_20261103`) was built from claims-only decompositions. Do not use those outputs for anything.

## 2. The weekend run

*Historical (2026-11-06 to 11-11). Kept as a record of the first full run; the current state is in §1 and §4.*

**What it is.** No model is being trained. MMF uses a pre-trained local language model (`qwen2.5:14b` via Ollama) as-is. The weekend job is one full pass of the pipeline over the SUID inputs: it reads the documents and produces a research-strategy report.

| | |
|---|---|
| Command | `scripts/run_pipeline.sh examples/suid/config.yaml runs/suid_poc_20261103 --auto-approve` |
| Started | Fri 2026-11-06, about 14:54 PST, at commit `1407505` |
| Inputs | 3 documents: PCA manuscript, bed-sharing manuscript, PubMed abstracts. 7 codebooks: CDC linked birth/infant death 2015, CDC natality 2015, CDC code names, NFR-CRS v5.1, PRAMS Phase 7 ARF, PRAMS Phase 8 ARF, PRAMS Phase 8 Standard Section II. See [examples/suid/config.yaml](../examples/suid/config.yaml). |
| Expected duration | 10–15 h of model time: A about 3 h, B 28–56 calls (5–9 h), C–E about 2 h. It should finish Saturday. |
| Machine requirements | Ollama running (`ollama serve`), Mac open and on AC power. `caffeinate` prevents idle sleep. |

**Stages:**
1. **A** decomposes each document into claims, variables, designs and model classes.
2. **B** maps every extracted concept onto codebook variables.
3. **C** proposes 3 knowledge gaps.
4. **D** writes one strategy per gap.
5. **E** checks feasibility.
6. The run writes `report.md`.

**Outcome (checked Monday 2026-11-09): the run failed.** Stage A completed and is cached for all 3 documents. The run stopped Fri 17:15 on `B_schema_map_0_0` after 4 rejected attempts (about 9 min each). There is no `B_schema.json` and no `report.md`. Causes:
- **Codebook parser bug.** The NVSS branch of `pass1_regex` (`src/mmf/ingest/codebook.py`, about line 167) skips a variable when a blank line separates its name from its label. 12 variables are missing from `cdc_linkco15`: SEX, CIG_0–CIG_3, BFED, BMI, PAY, WIC, ILIVE, ILP_R, MHTR. The model correctly mapped infant sex to `SEX`, and the validator rejected it.
- **Model inconsistency.** Alternate attempts returned `variable: null` with `compatibility: proxy`. The validator is correct and stays as is.
- **Unchecked renaming.** B renamed most concepts ("bed sharing" became "Bed sharing as exposure"), and nothing checks names against the concepts sent.
- **Ingest cache key** has no parser version, so a parser fix would not re-ingest on its own. The B–E keys lack prompt hashes.

Stage A quality on this run:
- 54 distinct concepts reach B (28 B calls); about 32 are mouse or neuron measures from the abstracts.
- 4 literature claims were dropped as ungrounded, including two SUID-relevant ones (maternal obesity PAF; maternal chlamydia/gonorrhea).
- Questionable roles in the bed-sharing paper: PCA labelled outcome, chronological age labelled offset.
- Near-duplicate concepts survive (sex / infant sex / sex (male, female); PCA ×3).

**Monday 2026-11-09 fixes and restart.**
- **Parser fixes (cdc_linkco15).** The blank-line bug recovered the 12 variables above. The new ingestion audit's anchor reconciliation then found 25 more (mixed-case `OEGest_*`, `PWgt_R`, `u*` items; inline labels such as `MBSTATE_REC`; split `F_MM_ PLAC`). Total 233 → 270.
- **Parser fixes (PRAMS ARFs).** The audit's identifier census showed both ARFs missing about half their variables: suffixed or wrapped Q# cells (`4d_L11a`, `18k_ARS`+`C`) and whole sections without a Q# column (birth certificate, analytic, forced-skip `SLEEPPOS`). P7 170 → 386, P8 177 → 485. The other codebooks are unchanged. `PARSER_VERSION` = 4 and is part of the ingest key.
- **B.** Concept names must match the names sent; case differences and "as <role>" are canonicalized and counted in warnings. The prompt now renders `"name" (role: …)`. B–E keys include prompt hashes. B also accepted an answer with **no mappings** (`SchemaMap.mappings` had a default, the same failure as A before `1407505`). B now decodes into an all-required schema and rejects empty answers.
- **Restarts.** B was restarted three times on Monday, each time within its first call, as each fix landed. Friday's logs are kept as `runs/suid_poc_20261103.fri-failed.log` and `.driver.fri-failed.log`.
- **Cross-check.** The B embedding cross-check (`B_check.json`) is built. B's cache key is untouched, so after B stops, `uv run mmf run examples/suid/config.yaml --run-dir runs/suid_poc_20261103` adds the check in minutes and rewrites `review_B.md` with a cross-check section. See [architecture.md](architecture.md#independent-pathways-checks-that-share-no-logic-with-what-they-check).

`manifest.json` still holds 9 calls from the pre-fix Nov 3 run (no `_profile`/`_claims` suffix); ignore those. Decisions and the full fix plan: [plans/2026-11-09-ingest-audit-and-b-crosscheck.md](plans/2026-11-09-ingest-audit-and-b-crosscheck.md).

**Already confirmed (Friday evening).** Stage A extracted:
- PCA manuscript: 12 variables, 14 claims; design `population_incidence`; model classes `negative_binomial`, `time_stratified`, `poisson_regression`, `generalized_additive`.
- Bed-sharing manuscript: 17 variables, 30 claims.

**`--auto-approve`** skips the two human review stops (B and C) so the run doesn't sit idle all weekend. **The resulting report is unreviewed.** §3 turns it into a reviewed one.

**Monitoring and recovery:**
```bash
tail -f runs/suid_poc_20261103.log              # live log
cat runs/suid_poc_20261103.driver.log           # ends with "DONE …" or the failure reason
```
- **The run died** (reboot, Ollama stopped): run `ollama serve`, then rerun the same command. Completed stages are cached, so it resumes where it stopped.
- **`Stopped: … no grounded variables extracted`**: the new Stage A gate fired. That document produced nothing usable. Inspect `runs/suid_poc_20261103/A_<doc>.json` and the matching `llm_log/` transcripts.

## 3. Monday checklist

*Historical (2026-11-09 to 11-11). This review cycle is complete; it remains the procedure for reviewing B and the legacy C.*

Phases 1 and 2 of [the 2026-11-09 plan](plans/2026-11-09-ingest-audit-and-b-crosscheck.md) are done. When the driver log says `Stopped at review B`:
- Rerun once without approving: `uv run mmf run examples/suid/config.yaml --run-dir runs/suid_poc_20261103`. It adds `B_check.json` and the cross-check section to `review_B.md`.
- Then follow the checklist below, starting at step 2 and reviewing the cross-check flags first in step 3.
- Do not edit `B_schema.json` or `C_gaps.json` until the investigator has approved a proposed edit list.

1. Confirm the run finished: `driver.log` ends with `DONE`, and `report.md` exists.
2. In `manifest.json`, scan for calls with `"ok": false`, the `dropped` lists (claims or variables removed because their quotes weren't verbatim), and `warnings`.
3. **Review B.** Open `B_schema.json` and fix wrong or stretched mappings by hand. Watch for vague concept names (the smoke run produced a concept called just "outcome"). Literature-only concepts that will never map, such as mouse or neuron measures, can simply be deleted.
4. Rerun the same command. Editing B invalidates C, D and E, so they recompute (about 2 h).
5. **Review C.** Read `C_gaps.json` and `review_C.md`, edit as needed, and rerun. D and E recompute.
6. Read `report.md`. It is now reviewed. Update §1 and §2 of this file with the outcome.

## 4. Where to go next (priority order)

**Now (as of 2026-11-30).** The blinded rating came back (split in two: a colleague rated part 1, 14 questions; the investigator part 2, 13). It was coarser than expected and critical on two points: (1) question quality has not improved, because of the local model; (2) questions that are already answered reach humans (Q736, "does maternal smoking during pregnancy increase the risk of SUID?", is answered by a web search). In response (plan approved 2026-11-30):
- ~~**Claude as the main model.**~~ Done: `backend: claude_code` runs Claude through the Claude Code CLI on the investigator's institutional seat (approved 2026-11-30), with `allow_cloud: true`. Embeddings stay on local Ollama.
- ~~**Literature check before any human sees a question (stage C-L).**~~ Built: PubMed, Europe PMC and Google (in a Chrome window the investigator starts), saved snapshots, a model verdict whose quotes are verified in code, and answered gaps dropped before C4. `mmf litcheck` runs it on any question list. The SUID replay check still makes zero calls (736 → 736, no stage hash changed).
- **Next:** validate the check on the 27 benchmark questions (Q736 must come out `answered`); a live run of the minimal example on Claude with the check; then the SUID rerun on Claude (new run directory, `b_sparse: true`, no `cdc_codenames`, B reviewed again). The rerun waits for the investigator's go-ahead.
- **Rating sheets:** put the two filled sheets in `runs/biomni_20261118/rating_split/part1/` and `part2/` so they can be analysed (one rater per half: no between-rater agreement).

*The investigator's own pending items (they gate parts of the list below):*
- **Pick 5 of the 10 shortlisted gaps** by ticking boxes in `runs/suid_poc_20261103_ideas/review_C_shortlist.md` (after rating: the shortlist shows which questions are MMF's). Gates the D and E rerun.
- **Check two guesses in `data/README.md`:** what `INFRrace_AI.txt` is, and where the NFR-CRS codebook and the CDC code-name spreadsheet came from.
- **Push:** `git push origin main release` (never `--all`: a local backup branch holds old institutional emails).
- Later: export the Epic Cosmos data dictionary; review B after the batched rerun (item 5); decide when to freeze the protocol.

*Development, in order (approved 2026-11-25; none of it tunes C):*
1. ~~**Provenance.**~~ Done 2026-11-25: `manifest.sessions` records the git commit, a dirty-tree flag and the tuning hash each time they change.
2. ~~**Three D fixes.**~~ Done 2026-11-25 (`D_LOGIC_VERSION` 2). D's system prompt now states the outcome variables (mapped from outcome concepts, in case sources only) and the denominator sources; before, the model saw the literal `$outcome_refs` and `$denominator_sources`. The examples in the Strategy field descriptions and in D's retry messages come from the tuning's `schema_examples` (field names unchanged; the SUID schema is byte-identical, pinned by a test). **D's key changed, so D re-runs** the next time `mmf run` reaches it on any run directory; A, B and C0–C5 still replay from cache.
3. ~~**Close the loop on the new C.**~~ Done 2026-11-25. `mmf run` goes A → B ⏸ → C0–C5 ⏸ → D → E (`c_mode: legacy` keeps the one-call C). Ticked gaps in `review_C_shortlist.md` become `C_selected.json`; D is offered a picked gap's own variables and requires a case-source outcome; E's blockers come from code and the model's are listed apart as unconfirmed. **For the SUID picks:** tick 5 gaps in `runs/suid_poc_20261103_ideas/review_C_shortlist.md`, run `uv run mmf approve runs/suid_poc_20261103_ideas C_shortlist`, then `uv run mmf run examples/suid/config.yaml --run-dir runs/suid_poc_20261103_ideas --keep-sources` (A, B and C replay from cache; D and E take minutes; `--keep-sources` is required since the parser changed, see item 5). That directory's old `C_gaps.json`, `D_strategies.json` and `report.md` from the one-call C are then replaced by the new D, E and report; the originals stay in `runs/suid_poc_20261103/`.
4. ~~**Evaluation infrastructure.**~~ Done 2026-11-25. `validators: false` is the L− ablation (first parse accepted; needs its own run directory; report stamped). `evaluation/baseline_b0.py` is the B0 one-prompt baseline; `benchmarks/biomni/score.py` scores any `<arm>_seed*` folder with the same checks. `examples/suid/config.pca_only.yaml` and `config.bedsharing_only.yaml` are the single-paper configs (`extends:` and `papers_only:` in the config). The offline replay test now covers the default flow (A, B, C0–C5, picks, D, E) from a cassette recorded with `tests/integration/record_cassette.py`. The protocol (draft v0.2) has **proposed** specifications for amendments F–H: **the investigator confirms them before freezing**. No scored run has been made.
5. **Cheaper B and the parser debts: built 2026-11-25; the SUID rerun that spends them is not started.**
   - **Sparse B** (`b_sparse`, default true): the model returns only real mappings and code writes the "none" rows. The SUID config keeps `b_sparse: false` until the rerun.
   - **Parser 5** (`PARSER_VERSION`): the linked file's death-record section, which has no file-flag column, is now parsed (`UCOD` and `AGED` get their descriptions; `DOD_YY`, `DOD_MM`, `DWEEKDAY`, `HOSPD`, `LATEREC` are new); value lists continue across a page break (`BMI_R` has 7 levels, was 1); FILLER headers are no longer read as values (36 variables lose one bogus level); a PRAMS name wrapped onto two lines is joined (`VT_NONHISPANIC_WHITE`). 6,035 → 6,041 variables; the other five sources parse identically; every audit passes. `UCOD` and `UCODR130` still have no levels because the guide lists none (ICD codes).
   - **PRAMS P8 Standard Section II was not a parser bug:** the PDF in `data/codebooks/` is one page with 5 variables (`ID` and the four that are parsed). If the full Section II codebook exists, it needs to be obtained (investigator).
   - **A hand-edited `B_schema.json` is validated on reload:** an unknown source or variable stops the run.
   - **`--keep-sources`** (`mmf run`, `mmf ideate`): keeps the data dictionaries as a run directory parsed them. **The November run directories need it** now that the parser changed: without it they re-ingest and B re-runs (hours, and the reviewed B is replaced). With it, A, B and C0–C5 replay with zero model calls (checked 2026-11-25).
   - **The rerun, when the investigator starts it** (new run directory; A and B take hours; B is reviewed again): in `examples/suid/config.yaml` remove the `cdc_codenames` source and set `b_sparse: true`, then `scripts/run_pipeline.sh examples/suid/config.yaml runs/suid_<date>`.
6. **After the rating:** the missing design rules from the shortlist review (off-topic measurement comparisons such as G64–G66 and G68; partial case series divided by all births, G13 and G19; cases placed in a reference source, G74). These tune C, so they wait.
7. **Epic Cosmos:** add it once the real data dictionary is exported.
- **Pinned, only if funded:** condition O and the cloud-model Biomni arm (benchmark plan, "Pinned follow-up").

**The public branch.** `scripts/make_release.sh` rebuilds `release` from main (an orphan branch: package, tests, examples, evaluation, benchmark code, `docs/method.md`; no runs, legacy, handoff, plans or reports; `data/` moves to `examples/suid/data/`). Its README and method doc live in `release_overlay/`. Run it after each change on main that should reach the public branch.

**A. Make the first SUID result trustworthy** (this week)
1. ~~Complete the §3 review cycle.~~ Done 2026-11-11 (report v2).
2. **Record the code version in each run.** `RunManifest` stores prompt, model and input hashes but not the git commit. Add the commit hash and a dirty-tree flag. Small change, and it closes a real provenance gap.
3. **Fix the PRAMS Phase 8 Standard Section II parser.** It yields only 4 variables; its layout needs a dedicated deterministic pass in `src/mmf/ingest/codebook.py`. The identifier census does not detect this layout, so check it by hand.
4. ~~Make D's LLM-facing schema all-required.~~ Done 2026-11-11 (`4ce958e`): `Strategy` has no defaults, D rejects an empty `expected_direction`, and the recorded smoke run showed the defect was live. Also 2026-11-11: rate models may use `denominator_source` (a source marked `denominator: true`, whose record count per stratum is the births denominator) instead of an offset variable (`1ca347e`), and `outcome.subtypes` lets a strategy analyse cause-of-death subtypes without using the outcome as a predictor.
5. **Near-duplicate concepts** from A (case-insensitive exact dedup only). Consider normalized dedup or merge them during B review.
5a. **Read the identifier census files with the investigator** (`runs/suid_poc_20261103/sources/*.audit.json`) before tightening the parser further. Known leftovers:
    - Mostly SAS format names.
    - One split name (`VT_NONHISPANIC_WHIT` + `E`).
    - Label and level warts: `MHTR` "…Inches 282", `RF_PHYPE` "…321", `BMI` level `282=…`, `DWgt_R` level `303=…`, `SLEEPPOS_RAW` "…SLEEPPO S".
    - B shows labels only; levels feed the embedding check.
5b. **Recalibrate `b_check_miss_threshold`** (provisional 0.65) on the reviewed B output (`B_schema.json` vs `B_schema.pre-review.json`). About half of the 46 possible-miss flags were real.
5c. **Deferred from the 2026-11-11 B review** (details in the 2026-11-10 plan): remove `cdc_codenames` from `examples/suid/config.yaml` at the next full B rerun; extract the linked file's death-date fields (`DOD_YY`, `DOD_MM`, …); validate a hand-edited `B_schema.json` against the sources on reload.
5d. **C fixes (2026-11-11, `02f48fc`):** C checks that supporting claims are the ones its text discusses; codebook entries carry a `population` (who the records cover) that C sees; a regenerated B or C clears its review approval. Still deferred: D–E cache keys lack the output schema; D's `outcome_refs` admits concepts A mislabelled as outcomes (PCA); `run_pipeline.sh` labels stops by loop counter.
5e. **Before trusting the 2026-11-11 report:** (1) fix the linked file's death-record fields (`UCOD`, `AGED`: bare labels, no levels; `DOD_YY`/`DOD_MM` not extracted) and level truncation (`BMI_R` has 1 of its levels). A parser fix bumps `PARSER_VERSION`, which reruns B in full and replaces the reviewed B, so batch it with the `cdc_codenames` removal. (2) ~~`Strategy` cannot express a derived variable~~: `Strategy.derived` added 2026-11-11 so D can declare PCA (= `COMBGEST` + `AGED`/7); the first report predates it (S2 stratified by `AGED` and called it "PCA windows"). Whether D puts PCA in the right role still needs human review. (3) PCA-week incidence needs person-time by PCA week, not a birth count per stratum; `denominator_source` describes the latter. (5) E's feasibility verdicts changed between two runs on identical documentation (v1: S1, S2 blocked; v2: all feasible); its blockers come from the model, so treat them as prompts for review, not findings. (4) `scripts/run_pipeline.sh` exits 1 ("failed before review B (rc=0)") when B and C are already approved and the run succeeds.

5f. **2026-11-12: the investigator judged S1 and S2 of report v2 unusable. The gaps restate the literature (known risk factor × PCA windows).**
   - **Causes, mostly in C:**
     - The C prompt says to prefer extending the manuscripts' frameworks.
     - C and D see only the 66 variables B mapped to manuscript concepts, out of 6,035 documented.
     - Every gap must be anchored to a cited claim.
     - C is one call at temperature 0.
   - **D's own defects:** it chooses variables before its rationale (schema field order), sees labels without units or levels, and doesn't see the source paper's methods.
   - **Next:**
     - Redesign C so that it generates many candidates and then narrows them down.
     - Add a temperature setting per stage.
     - Amend the evaluation protocol. The amendments were approved 2026-11-12 and are listed in [evaluation_protocol.md](evaluation_protocol.md).
   - **Status:** C0–C5 are built and run with `mmf ideate`. The final run (2026-11-19) grounded 78 of 85 ideas and wrote a shortlist of 10. Plan, decisions and remaining steps: [plans/2026-11-12-c-redesign.md](plans/2026-11-12-c-redesign.md).

**B. Make runs cheaper** (before any repeated runs)

6. **Stage B output is mostly "no match" rows.** Let the model return only real mappings and generate the "none" rows in code. This should cut B from hours to a fraction, and it matters because the evaluation needs k=5 repeats per condition.
7. Stage A quotes are still fragile. The model truncates them or appends page markers, and items that never ground are dropped. Track the dropped count per run; if it grows, consider asking for sentence-level quotes only.

**C. Build what the evaluation protocol assumes but doesn't yet exist** ([evaluation_protocol.md](evaluation_protocol.md))

8. A **validators-off switch** for the ablation condition (L−). There is currently no way to run it. It must also set `b_crosscheck: false` and decide whether the ingestion audit's hard check stays on.
9. ~~A **blinded rater-sheet export**.~~ Done 2026-11-18: `benchmarks/biomni/score.py` writes `rater_sheet.md`/`.csv` and `blinding_key.csv`; reuse it for strategies.
10. **Single-manuscript configs** for metric 3 (retrospective recovery: run with the PCA manuscript only, then with bed-sharing only).
11. Decide on **condition O** (cloud). It needs institutional credentials; if there are none, drop it and say so in the protocol.
12. Recruit the **second blinded rater**.
13. **Freeze the protocol.** Record the commit hash in it and log any later deviations. Only runs after this point count.

**D. Then:** scored runs (Aim 3 validation), select one strategy, and implement it with standard epidemiologic methods. That last step is outside MMF.

## 5. Recent changes worth knowing

- **Tuning folder (2026-11-25).**
  - `configs/suid.yaml` is now `examples/suid/config.yaml`, and its `c_reference_ideas` are `examples/suid/tuning/importance_anchors.md`. The manuscripts and PubMed abstracts are in `examples/suid/tuning/papers/ground_truth/` (order fixed in `tuning.yaml`, because it is part of B's key); the PubMed records and the SUID fetch script are in `examples/suid/literature/`. `configs/smoke.yaml` is replaced by `examples/minimal/`.
  - **Package defaults are neutral** (observational study design, no SUID examples, `years_not_a_limitation: false`). A config without `tuning:` gets them, so it no longer reproduces the SUID prompts.
  - **Moving a codebook re-runs C3**: `SourceSpec` (with its path) is in the C3 key. Keep `data/` where it is on main.
  - **The public branch** (`release`, no history) is cut from main for the methods paper; main stays the research record.

- **Component A fix (2026-11-06).**
  - **Cause:** the LLM-facing schema's list fields had defaults, so Ollama's grammar-constrained decoder let the model skip them. Every decomposition held claims only. Component B then received an empty concept list and mapped codebook labels onto themselves, and its validators passed.
  - **Fix:** two calls per chunk (study profile, then claims) with every field required. A manuscript with no variables or claims now stops the run (`StageInputError`), and B refuses an empty concept list.
  - **Rule:** never add defaults to LLM-facing models. A test enforces it.
- **Stage B batching.** Two settings in the run config (`src/mmf/config.py`, `examples/suid/config.yaml`) size B's calls:
  - `b_max_vars_per_call` (default 600, set to 600 in `examples/suid/config.yaml`): each source's variable list is split into groups of at most this many variables (`components/common.source_groups`), one source per group, so each call fits `num_ctx`. A larger value means fewer, longer calls. It is part of B's cache key, so changing it reruns B.
  - `b_max_mappings_per_call` (default 50): concepts are sent in batches of at most this many concept × source mappings, so a long concept list can't hit the output-token cap.
- **Stage A cache key** now includes the prompt hashes, so editing a prompt reruns A. Since 2026-11-09, B–E keys do too, and the ingest key includes `PARSER_VERSION`.
- **Independent pathways (2026-11-09).** An ingestion audit and a B embedding cross-check; see [architecture.md](architecture.md). Embeddings use local `mxbai-embed-large` (`ollama pull mxbai-embed-large`).

## 6. Operating rules and decisions

- **Local model only by default.** Ollama is not auto-started on the development Mac: run `ollama serve` first. Throughput is about 9 tokens/s, so long runs need the Mac open and on power. Use `scripts/run_pipeline.sh`, which wraps the run in `caffeinate`.
- **No personal LLM credentials.** This is an institute-funded project. The cloud backend runs only with `allow_cloud: true` in the run config and an institutional key in `MMF_API_KEY`, or (`backend: claude_code`) Ricardo's institutional Claude Code seat, approved 2026-11-30. Never send restricted documents to a cloud backend.
- **Documentation in, never data.** MMF reads codebooks, guides and manuscripts, never row-level CDC, PRAMS or NCFRP data. Inputs are traced by sha256 in `data/manifest.json` (regenerate with `mmf manifest`).
- **Everything is tracked in git** since the repo went public: `data/` (manuscripts, codebooks, documentation, literature) and every `runs/*` artifact (JSON outputs, `llm_log/`, checkpoints, sources, logs, scores, blinding keys). Not tracked: caches (`.cache/`, tool caches), secrets (`.env`), `runs/*/home/` (Biomni's sandbox home), one 102 MB legacy deck and third-party journal PDFs in `legacy/`. A blinding key in git is readable by anyone, so a second rater must not browse the repo before finishing the sheet.
- **Codebooks are parsed by code, not the model** (`llm_extract: false`). At local speed, model enrichment would take hours per codebook.
- **Validators, not prompts, provide the guarantees.** If output is wrong, tighten a validator; don't relax one to make a run pass.
- **GitHub access from the work Mac** is through a repo-only, passphrase-protected deploy key configured in this repo's local git config. No account-wide credentials live on this machine. Commits use the GitHub no-reply address.

## 7. Map of the repository

| Path | What it is |
|---|---|
| [README.md](../README.md) | Overview, principles, quickstart |
| [docs/architecture.md](architecture.md) | Component contract, schemas, data flow, failure modes |
| [docs/evaluation_protocol.md](evaluation_protocol.md) | Validation protocol (draft) |
| [docs/specific_aims.md](specific_aims.md), [docs/outline.md](outline.md) | Proposal |
| `docs/plans/` | Dated design plans and run logs (ingest audit, B split, C redesign, Biomni benchmark) |
| `docs/reports/` | Summary reports (2026-11-19: first MMF runs and the Biomni benchmark) |
| `docs/data_sources/` | Notes on candidate sources not yet in the pipeline (Epic Cosmos) |
| `src/mmf/` | Package: `components/` (A–E), `ingest/`, `llm/`, `prompts/`, `schemas/`, `validate/`, `tuning.py` and `tuning_defaults/`, `pipeline.py`, `cli.py` |
| `examples/suid/` | SUID proof of concept: `config.yaml`, `tuning/` (primer, checks, designs, anchors, `papers/ground_truth/`), `literature/` (PubMed records and fetch script) |
| `examples/minimal/` | Minimal example (made-up manuscript, research agenda, ten-variable codebook); `make smoke` runs it |
| `data/` | SUID codebooks and documentation (kept here: their paths are in the C3 cache key); see `data/README.md` |
| `benchmarks/biomni/` | MMF vs Biomni benchmark: input export, sandboxed runner, shared scorer; see its README |
| `scripts/` | `run_pipeline.sh` (long runs), `smoke.sh`, `fetch_pubmed.py` (any PubMed query into one abstracts paper), `make_release.sh` (rebuilds the public `release` branch) |
| `release_overlay/` | The public branch's README and `docs/method.md` |
| [docs/RATING.md](RATING.md) | One-page guide for the two blinded raters |
| `evaluation/` | Rubric, rater sheet template, `analyze_eval.py` |
| `tests/` | Unit tests and a replay integration test (recorded model responses, no model needed) |
| `.github/` | CI workflow (`workflows/ci.yml`) |
| `runs/suid_poc_20261103/` | SUID proof-of-concept run: A, B (reviewed), legacy C, D, E, report v1 and v2 |
| `runs/suid_poc_20261103_ideas/` | Redesigned C on the same A and B: `C_*.json`, `review_C_shortlist.md`, earlier variants as `*.<tag>.json` |
| `runs/biomni_20261118/` | Biomni benchmark: inputs, three seeds, scores, `report.md`, blinded rater sheet |
| `runs/minimal_20261125T223414/` | First live run of `examples/minimal` with the tuning folder: A–E, then `ideate` (9 ideas → 6 grounded → 3 shortlisted) |
| `runs/smoke_*`, `runs/*.log` | Smoke runs and driver logs. Runs before 2026-11-06 are unusable (§1) |
| `legacy/` | Read-only exploratory prototype that preceded the package; see `legacy/README.md` |
