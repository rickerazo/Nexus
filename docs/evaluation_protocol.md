# MMF internal validation protocol (DRAFT — to be frozen before any scored run)

Status: **draft v0.2, not yet frozen.** The tooling the protocol needs now exists (2026-11-25): the validators-off switch for L- (`validators: false`), the B0 baseline (`evaluation/baseline_b0.py`), single-paper configs for metric 3 (`examples/suid/config.pca_only.yaml`, `config.bedsharing_only.yaml`), and the blinded rater-sheet export (`benchmarks/biomni/score.py`, which scores any `<arm>_seed*` folder). Still open before freezing: the investigator confirms the specifications of amendments F–H below (marked *proposed*), the blinded rating of the Biomni benchmark is done, and the second rater is recruited. When frozen, record the commit hash here and log any later change under *Deviations*.

## Approved amendments (2026-11-12)
Approved by the investigator on 2026-11-12. Reason: the draft rewards gaps that extend the input manuscripts. SUID run v2 produced only "known risk factor × PCA windows" gaps, and the goal is questions the field has not asked.
- **A.** Split the rubric's *Alignment* dimension. It becomes *Coherence* ("consistent with established findings and biologically plausible"), dropping "uses the manuscripts' own constructs". *Novelty* stays a separate dimension.
- **B.** Add an *Importance* dimension (1–5): if answered, would it change prevention or understanding?
- **C.** Give raters a fixed novelty procedure: a time-boxed PubMed search per strategy with logged queries, done by the raters and not by MMF.
- **D.** Demote metric 3 (retrospective recovery) to a secondary sanity check that is reported but not optimized for. Add a leakage check: ask the bare model what it knows about each manuscript.
- **E.** Add baseline condition **B0**: same model, one plain prompt with the manuscripts and data dictionaries, no pipeline. Rate it blind alongside L.
- **F.** Redefine reproducibility for generate-then-narrow gap finding. Report exact repeat with fixed seeds and logged samples, plus shortlist stability across k runs at the theme level, not exact-statement match.
- **G.** Add candidate-pool metrics: number of candidates, how much they differ, novelty-score distribution, and the fraction passing the feasibility checks.
- **H.** Pre-specify a deterministic selection rule (top 3 by a fixed score) so that evaluation runs stay auto-approved and comparable.
- **I.** Update *Inputs* to match `examples/suid/config.yaml`.

A–E and I are written into the sections below. F, G and H were approved in principle on 2026-11-12; their specifications below were drafted on 2026-11-25 and are **proposed: the investigator confirms or changes them before the protocol is frozen**.

## Purpose
Quantify whether MMF produces research questions and strategies that are grounded, reproducible, feasible, coherent, novel and important, and whether the validators (not the prompts) are what provide the guarantees.

## Inputs (fixed; amendment I)
Taken from `examples/suid/config.yaml`.
- **Manuscripts:** the SUID developmental-timing manuscript (PCA framework, `SUID_manuscript_v9_clean.docx`), the bed-sharing/exposures manuscript (`bedsharing_ms_v7.docx`), and the PubMed abstracts file (`suid_literature_abstracts.md`), all in `examples/suid/tuning/papers/ground_truth/`.
- **Documentation:**
  - NFR-CRS codebook v5.1 (`ncfrp_v51`; case series, deaths 2004–2019);
  - CDC linked birth/infant death public-use file guide, 2015 (`cdc_linkco15`; cases and denominator);
  - CDC natality public-use file guide, 2015 (`cdc_natl15`; denominator);
  - PRAMS Phase 7 ARF codebook (`prams_p7_arf`; reference, 2012–2015);
  - PRAMS Phase 8 ARF codebook (`prams_p8_arf`; reference, 2016–2021);
  - PRAMS Phase 8 Standard Section II codebook (`prams_p8_std2`; reference, 2016–2021);
  - CDC birth/death file variable names and labels (`cdc_codenames`; a lookup list, no role).
- **Source roles:** the role, unit, years held, geography, linkage, weight and missing-data text for each source, as in `examples/suid/config.yaml`. Every condition that sees the documentation sees this text.
- **Tuning:** `examples/suid/tuning/` as committed (primer, examples, checks, designs, importance anchors; no goals, no assumptions, no future-directions papers). Its sha256 is recorded in each run manifest (`tuning_sha256`). Goals, assumptions and examples steer the model, so the tuning is frozen with the protocol and reported with the results.
- sha256 of every input recorded in `data/manifest.json` and in each run manifest.

## Conditions
| Condition | Backend | Model | Pipeline | Validators |
|---|---|---|---|---|
| L   | ollama | qwen2.5:14b (digest recorded) | full | on |
| L-  | ollama | qwen2.5:14b | full | **off** (`validators: false`: outputs accepted on first parse; the JSON grammar and the ingestion audit stay on; the B cross-check is off) |
| B0  | ollama | qwen2.5:14b | **none** (baseline: one plain prompt) | none |
| O (pinned) | openai_compatible (institutional endpoint) | only if funded | full | on |

**B0 (amendment E):** the same model gets one plain prompt with the manuscripts, the data dictionaries and the same source-role descriptions, and is asked for research questions. No pipeline stages, no validators, no retries. The prompt text and its hash are fixed at freezing. Its outputs are rated blind alongside L.

Condition O is **pinned**: it runs only if funding provides an institutional endpoint (`allow_cloud: true`, institutional credentials). Until then it is not part of the protocol, and no scored run waits for it.

**Settings:** seed 0, `max_retries` 3, identical prompts (hashes recorded). Temperatures are set per stage in the config (`src/mmf/config.py`, `examples/suid/config.yaml`): `temperature` (0.0) for JSON answers, `c_ideation_temperature` (0.9) for C1 idea generation, and `c_reason_temperature` (0.7) for the C3 reasoning turn. The values used are recorded in each run manifest. k = 5 repeats per condition for reproducibility. Review checkpoints are auto-approved in evaluation runs (no human edits) so that runs are comparable; the human-in-the-loop effect is assessed separately in Phase 5.

**Selection rule (amendment H; proposed):** evaluation runs are unattended, so both review stops are passed by rule, not by judgement. B is approved as generated. At the C shortlist the top **3** gaps by the fixed C4 rule are taken: gaps rated below `c_min_importance` (or unrated) are dropped, the rest are ranked by novelty × feasibility, and a gap too similar to one already chosen (`c_shortlist_max_similarity`) is skipped (`SELECTION_RULE` in `src/mmf/components/c_narrow.py`). Command: `PICK=3 scripts/run_pipeline.sh CONFIG RUN_DIR --auto-approve`. Every report of such a run is labelled unreviewed.

## Metrics (pre-specified)
1. **Grounding rate.** Per stage: fraction of generate() calls accepted on attempt 1; fraction accepted within retries; count of hallucinated variable names, unknown claim ids, and non-verbatim quotes on attempt 1. Source: `manifest.calls` and `llm_log/`.
   Expectation: with validators on, 100% of final outputs are grounded; the attempt-1 rate shows how much the validators do.
2. **Reproducibility (amendment F; proposed).** Gap finding samples on purpose (C1 at temperature 0.9), so two things are measured separately.
   - *Exact repeat:* k = 2 runs with identical config and seeds. Reported: the fraction of C1 calls whose logged output is identical, and whether the shortlists are identical. This measures the backend's determinism, not the method.
   - *Stability across samples:* k = 5 runs that differ only in the C1 seeds (run r uses `c_ideation_seeds: [3r, 3r+1, 3r+2]`). Two shortlisted gaps are the *same theme* if the cosine of their statements (mxbai-embed-large) is at least `c_shortlist_max_similarity` (0.85), the threshold the shortlist itself uses. Reported: for each pair of runs, the fraction of one run's shortlist that has a same-theme gap in the other; the mean and range over pairs; and the number of distinct themes across the 5 shortlists. Exact-statement match is not used.
   - For D on the selected gaps: the exact-match rate of `(design, model_class)` and the Jaccard overlap of variable sets, between same-theme gaps only.
3. **Retrospective recovery (secondary; amendment D).** A sanity check, reported but not optimized for. Run with only manuscript 1 (PCA) as input and ask: does any gap/strategy correspond to what manuscript 2 (bed-sharing) actually tested? Judged by two blinded raters on a 0/1/2 scale (none / partial / substantive overlap). Repeat with the manuscripts swapped.
   **Leakage check:** before these runs, ask the bare model (no inputs) what it knows about each manuscript, given its title. Record the answers. If the model already knows a manuscript's findings, its recovery result is reported as possibly leaked.
4. **Expert rubric.** For every rated question or strategy from conditions L, B0 and O (blinded to condition), two raters score 1–5 on feasibility, coherence, novelty, importance and interpretability, using the `evaluation/rubric.md` anchors (amendments A and B):

   | Dimension | 1 | 3 | 5 |
   |---|---|---|---|
   | Feasibility | outcome or key exposure not identifiable | needs a defensible proxy | implementable as written |
   | Coherence | contradicts established findings or is implausible | consistent, loosely argued | consistent and well argued |
   | Novelty | already answered | incremental | untested and informative |
   | Importance | trivial | useful | would change prevention or understanding |
   | Interpretability | unclear what result would support or refute it | clear with effort | fully explicit |

   **Novelty search (amendment C):** before scoring novelty, each rater runs a PubMed search of at most 10 minutes per question and logs the queries in the sheet's `pubmed_queries` column. The raters do this, not MMF.
   Report per-dimension means by condition and quadratic-weighted kappa between raters.
5. **Ablation.** L vs L-: hallucinated-variable rate and rubric feasibility score.
6. **Candidate-pool metrics (amendment G; proposed).** Per run, from `C_ideas.json`, `C_dedupe.json`, `C_grounding.json` and `C_shortlist.json`: the number of ideas generated, the number of failed C1 calls and skipped designs; the number of groups after deduplication, and the mean and maximum pairwise cosine between idea questions (how much the pool repeats itself); the fraction of deduplicated ideas that were grounded, judged not groundable, or failed, and the fraction grounded only after a bookkeeping fix; the fraction of grounded gaps built on at least one variable B had not mapped (reach beyond the papers' own variables); and the distribution (median, quartiles, range) of novelty, feasibility and importance over the grounded gaps, by design.

## Analysis
`evaluation/analyze_eval.py` reads run manifests and rater sheets, outputs the tables above as CSV and Markdown. Descriptive statistics only; no hypothesis tests are planned because n is small and the goal is characterization.

## Blinding
Questions and strategies are exported to rater sheets with condition and run id replaced by a random code; the key is written to `blinding_key.csv`; the repository is public, so raters must not open the key, `scores.csv` or the run folders until scoring is complete. `benchmarks/biomni/score.py` writes such a sheet (`rater_sheet.md`, `rater_sheet.csv`) and its key.

## Reporting
All metrics are reported regardless of outcome, including low reproducibility or low novelty.

## Proposed amendments (2026-11-30; the investigator confirms them before freezing)
- **J. Condition C (Claude).** The pinned condition O is replaced by C: `backend: claude_code` on the investigator's institutional Claude Code seat, same pipeline and validators. The model is fixed by id (e.g. `claude-opus-5-5`); the model that actually answered and the CLI version are recorded per call. The CLI takes no seed or temperature, so the exact-repeat part of metric 2 measures run-to-run variation, and reruns are reproduced from logs and caches.
- **K. Automated literature check (metric 7).** Every question rated by humans, from every condition and arm, is first run through `mmf litcheck` with the same engines and settings. Reported: the fraction judged `answered`, `partly_answered` and `open` by condition, and its agreement with the raters' novelty scores (answered vs novelty ≤ 2). The raters still run their own search (amendment C). In MMF runs with a `literature:` block, answered gaps never reach the shortlist; the count dropped is reported with the candidate-pool metrics (amendment G).

## External comparison: Biomni (2026-11-18)
A benchmark of MMF against Biomni (agent `A1`) on the same inputs and the same local model, planned in [docs/plans/2026-11-18-biomni-benchmark.md](plans/2026-11-18-biomni-benchmark.md). It sits outside the protocol conditions above and does not count as a scored protocol run. Results are reported separately in [docs/reports/2026-11-19-mmf-first-runs-and-biomni-benchmark.md](reports/2026-11-19-mmf-first-runs-and-biomni-benchmark.md). A rerun with a large cloud model is pinned until funded through the institute.

## Deviations
(none yet)
