# The MMF method

This document describes the method as a reader of the paper needs it: what goes in, what each stage does, which
guarantees come from code rather than from the model, and what the investigator controls. For the code itself see
[architecture.md](architecture.md); for how MMF is evaluated, [evaluation_protocol.md](evaluation_protocol.md).

## Problem

Choosing a study begins with two bodies of knowledge that rarely meet on the page: what the field has established
(papers) and what the available data can measure (data dictionaries, often thousands of variables across sources
built for different purposes). A question is only worth asking if it is open, matters, and can be answered with a
design the data support. MMF makes that matching explicit, reproducible and auditable, and leaves every scientific
decision to the investigator.

## Inputs

- **Ground-truth papers**: established findings, the investigator's own and others'. Novelty and prior art are
  measured against their claims.
- **Future-directions papers** (optional): reviews, research agendas or calls whose open questions should steer new
  ideas. They are never counted as prior art.
- **Data dictionaries**: codebooks, user guides and data dictionaries, one per source, each with its **roles**:
  - *case series*: records the outcome events; outcomes come only from case sources;
  - *denominator*: records the population at risk, so it can supply denominators for rates;
  - *population reference*: gives exposure prevalence in the general population (with its survey weight); never an
    outcome.

  Each source also declares its unit, population, years held, geography, linkage and missing-data codes. Without a
  stated linkage, comparisons between sources are group-level.
- **Tuning**: the investigator's goals, assumptions, scientific primer, study designs, importance anchors, prompt
  examples and optional checks, all in one folder (see the [README](../README.md#use-mmf-for-your-own-research)).

No row-level data are read at any point.

## Stages

**Ingest.** Each data dictionary is parsed into a list of documented variables (name, label, type, levels,
years). Deterministic parsers handle tabular dictionaries and common survey layouts; an optional LLM pass extracts
variables from other layouts and is reconciled against the text (a name that does not occur verbatim is
rejected). An independent audit counts the field headers in the document and stops the run if any lacks exactly one
extracted variable.

**A. Decompose the papers.** Two calls per text chunk: a study profile (variables with their role and
operationalization, research questions, designs, model classes) and the claims (findings, hypotheses, methods,
limitations, future work). Every claim and variable carries a verbatim quote, checked against the text; a paper
with no variables or no claims stops the run.

**B. Map concepts to data.** Each concept from the ground-truth papers is mapped to documented variables in each
source, as direct, proxy, derived or none. An embedding cross-check that shares no logic with B flags
disagreements. The investigator reviews and approves the map.

**C. Find gaps: generate, then narrow.**
- *C0 inventory.* Every documented variable, in document order, is grouped into topic domains; domains the papers
  already use are marked, the rest are NEW.
- *C1 ideas.* One call per study design and seed. Designs are defined by the roles they need (for example a
  case–population comparison needs a case series and a reference source). Each call sees the scientific primer
  with the source-role table, what the papers studied, what the future-directions papers ask for, concepts
  measured in more than one role, cross-role domain matches, and the inventory. Sampling at temperature 0.9 is
  deliberate: C1 builds a pool, not an answer. At least some ideas must rest on NEW domains.
- *C2 dedupe.* Ideas whose questions are near-duplicates (embedding cosine ≥ 0.93) are merged.
- *C3 grounding.* Each idea gets a free-text reasoning turn (design, sources by role, period, variables and how
  their measurement differs between sources, biases, what the design cannot establish, prior art, verdict),
  then a JSON answer. The JSON grammar admits only the sources that have each role, the variables nearest to the
  idea, and real claim ids. Code then checks that the design's roles are present, every listed source contributes
  a variable, variables come from listed sources, the period is coherent and not in the future, prior art is
  stated, cited claims are listed, and, as the tuning's checks say, that survey weights are used and that rate
  words are not used without a denominator source. Years a source does not hold are recorded as years to acquire,
  never a reason to drop an idea.
- *C4 scoring.* Novelty = 1 − the highest cosine between the gap and any ground-truth claim. Feasibility = the share
  of required variables with documented levels or type. Importance (1–5) is a model rating, calibrated by the
  investigator's anchors and goals, that can only filter. The selection rule is fixed in advance: filter by
  importance, rank by novelty × feasibility, skip gaps too similar to one already chosen.
- *C5 review.* The shortlist goes to the investigator, who picks the gaps to pursue.

**D. Strategy.** For each chosen gap: the outcome (the event studied), exposures, interactions, stratification,
design and model class from a fixed vocabulary, derived variables with their formula (all inputs from one source,
because records are not linked across sources), the denominator for rate models, the time scale for survival
models, the expected direction, and what the strategy does not establish. Every variable reference is checked
against the documented variables.

**E. Feasibility.** Caveats and blockers from the documentation: measurement and definitional mismatches,
missingness, linkage requirements, year coverage. Statistical power and causal validity are flagged as not
assessed.

## Guarantees and what produces them

| Guarantee | Mechanism |
|---|---|
| No invented variables | Grammar-constrained decoding with per-call enums, then lookup against the parsed dictionaries |
| Claims are what the papers say | Verbatim quotes checked against the text |
| Designs respect the data | Source roles and design needs checked in code (C1, C3); denominators checked for rate models (D) |
| Failures are visible | Re-prompts carry the problems; a call that still fails is recorded and skipped, never filled in |
| Reproducibility | Every input hashed; every prompt hashed after tuning; seeds and temperatures fixed per stage and logged; every stage cached on its input hashes; full transcripts of every call |
| The investigator decides | Review stops after B and C; the tuning is the investigator's, recorded with each run |

What remains the model's judgement, and therefore the reviewer's job: whether a question is interesting, whether
an operationalization is apt, the importance rating, and the free-text reasoning.

## What MMF does not do

No statistical analysis, no inference, no power calculation, no causal assessment, no reading of row-level data.
Novelty is distance from the ground-truth papers' claims, not from the whole literature.
