# MMF strategy report — run `minimal_20261125T223414`

Backend `ollama`, model `qwen2.5:14b` (digest `7cdf5a0187d5`), seed 0, temperature 0.0, MMF 0.1.0.dev0.
LLM calls: 11; total attempts: 13.
> MMF proposes; the investigator decides. This report does not assess statistical power or causal validity and no row-level data were read.

## Inputs
| Role | File | sha256 |
|---|---|---|
| codebook | examples/minimal/data/mini_codebook.txt | `77ba5a0e65da8475` |
| manuscript | examples/minimal/tuning/papers/ground_truth/mini_manuscript.md | `93c9a343932cf038` |
| future_directions | examples/minimal/tuning/papers/future_directions/mini_agenda.md | `04282c7ea690da29` |

## A. Manuscripts
### Developmental timing of sudden unexpected infant death (`mini_manuscript`)
Designs: population_incidence. Models: poisson_regression, negative_binomial. Data: linked birth and infant death records.

Research questions:
- What is the developmental timing of sudden unexpected infant death?

Claims (4):
- **mini_manuscript.C1** [method] The study used linked birth and infant death records to examine sudden unexpected infant death. — p.1: "We used linked birth and infant death records."

- **mini_manuscript.C2** [finding] Male infants showed an excess risk of sudden unexpected infant death after reaching 44 weeks postconceptional age. — p.1: "Male excess risk emerged only after 44 weeks postconceptional age."

- **mini_manuscript.C3** [finding] Prenatal smoking was associated with an earlier onset of the risk for sudden unexpected infant death. — p.1: "Prenatal smoking was associated with earlier onset of risk."

- **mini_manuscript.C4** [limitation] The study lacked information on the sleep environment, which is not available in the linked birth-death files. — p.1: "A limitation is that the sleep environment was not available in the linked birth-death files."


## B. Data sources and concept map
- `cdc`: Mini codebook (made up) — 6 documented variables.


| Concept | Source | Variable | Compatibility | Rationale |
|---|---|---|---|---|
| outcome | cdc | UCOD | direct | The UCOD variable in the CDC data source includes codes R95 (SIDS), R99 (Unspecified cause of death), and W75 (Accidental suffocation) which directly correspond to the specified outcome. |
| age at outcome | cdc | AGED | direct | The AGED variable in the CDC data source represents age at death in days, which matches the concept of 'age at outcome'. |
| postconceptional age | cdc | COMBGEST | derived | The COMBGEST variable in the CDC data source represents combined gestation in weeks. To derive postconceptional age, one would need to add this value to the chronological age after birth (which is not directly available). |
| sex | cdc | SEX | direct | The SEX variable in the CDC data source represents the sex of the infant, which matches the concept. |
| prenatal smoking | cdc | CIG_REC | proxy | The CIG_REC variable in the CDC data source represents cigarette smoking during pregnancy, which is a proxy for prenatal smoking exposure. |

## C. Knowledge gaps
### G1. The developmental timing of sudden unexpected infant death may differ between male and female infants who were exposed to prenatal smoking.
- Rationale: Mini manuscript C2 establishes that male infants show an excess risk after reaching 44 weeks postconceptional age, while mini manuscript C3 indicates that prenatal smoking is associated with earlier onset of risk. However, the interaction effect between sex and prenatal smoking on the timing of sudden unexpected infant death has not been explored.
- Prior art: Mini manuscript C2 states that male infants show an excess risk after reaching 44 weeks postconceptional age, but does not address how this risk is modified by prenatal smoking. Mini manuscript C3 notes that prenatal smoking is associated with earlier onset of risk, but does not specify if this effect differs between sexes.
- Supporting claims: mini_manuscript.C2, mini_manuscript.C3
- Required variables: `cdc:AGED`, `cdc:CIG_REC`, `cdc:COMBGEST`, `cdc:SEX`, `cdc:UCOD`
### G2. The impact of prenatal smoking on the risk of sudden unexpected infant death may vary depending on the postconceptional age at which infants are exposed to smoking.
- Rationale: Mini manuscript C3 indicates that prenatal smoking is associated with an earlier onset of risk, but it does not specify if this effect varies based on the timing of exposure during pregnancy. This gap explores whether the impact of prenatal smoking changes as a function of postconceptional age.
- Prior art: Mini manuscript C3 notes that prenatal smoking is associated with earlier onset of risk for sudden unexpected infant death, but it does not address how this association might vary based on the timing of exposure during pregnancy.
- Supporting claims: mini_manuscript.C3
- Required variables: `cdc:AGED`, `cdc:CIG_REC`, `cdc:COMBGEST`, `cdc:UCOD`

## D. Strategies and E. feasibility
### S1 (for G1) — feasible
**Question.** Does the developmental timing of sudden unexpected infant death differ between male and female infants who were exposed to prenatal smoking?

| Element | Specification |
|---|---|
| Outcome | `cdc:UCOD` — ["R95", "UNSPECIFIED", "W75"] |
| Outcome subtypes | — |
| Exposures | `cdc:CIG_REC` |
| Covariates | `cdc:SEX`, `cdc:COMBGEST` |
| Interactions | `CIG_REC` × `SEX` |
| Stratification |  |
| Offset | — |
| Denominator | — |
| Time scale | `cdc:COMBGEST` |
| Derived variables | — |
| Design | cohort |
| Model class | cox_proportional_hazards |

Rationale: This study design follows a cohort of infants forward to assess the timing of sudden unexpected infant death in relation to prenatal smoking exposure and sex. The Cox proportional hazards model is chosen because it allows for the analysis of time-to-event data, enabling us to explore how the risk changes over postconceptional age. This approach does not establish causality or provide power calculations.

Expected direction: The study aims to find whether there are differences in the timing of sudden unexpected infant death between male and female infants exposed to prenatal smoking.

Variable resolution:
- `cdc:UCOD` — OK: Underlying cause of death ICD-10 ICDF R95=SIDS R99=UNSPECIFIED W75=ACCIDENTAL SUFFOCATION (p.1)
- `cdc:CIG_REC` — OK: Cigarette smoking during pregnancy (p.1)
- `cdc:SEX` — OK: Sex of infant (p.1)
- `cdc:COMBGEST` — OK: Combined gestation in weeks GESTF 17-47=WEEKS (p.1)
Caveats:
- The variable `UCOD` includes the category 'R95 = SIDS', which is relevant to sudden unexpected infant death. However, it also includes 'R99 = UNSPECIFIED' and 'W75 = ACCIDENTAL SUFFOCATION'. These additional categories may introduce variability that complicates the definition of the outcome.

- The variable `CIG_REC` has a level '.B=DK/BLANK', which indicates missing or unknown smoking status during pregnancy. This could lead to potential bias if not properly addressed in the analysis.

- The variable `COMBGEST` includes '99=UNKNOWN' for gestational age, which may introduce uncertainty and missingness into the time scale used in the Cox proportional hazards model.

Not assessed by MMF: statistical power; causal validity / confounding adequacy; actual missingness rates (documentation only; no row-level data read).
### S2 (for G2) — BLOCKED
**Question.** Does the impact of prenatal smoking on the risk of sudden unexpected infant death vary depending on the postconceptional age at which infants are exposed to smoking?

| Element | Specification |
|---|---|
| Outcome | `cdc:UCOD` — ["R95", "W75"] |
| Outcome subtypes | — |
| Exposures | `cdc:CIG_REC` |
| Covariates | `cdc:COMBGEST`, `cdc:SEX` |
| Interactions | `CIG_REC` × `COMBGEST` |
| Stratification |  |
| Offset | — |
| Denominator | — |
| Time scale | `cdc:AGED` |
| Derived variables | — |
| Design | cohort |
| Model class | cox_proportional_hazards |

Rationale: This study design follows a cohort of infants from birth to the event (sudden unexpected infant death) and assesses how prenatal smoking exposure, stratified by postconceptional age at which smoking occurred, impacts the risk over time. The Cox proportional hazards model is chosen because it allows for the analysis of time-to-event data while accounting for covariates and interaction terms.

Expected direction: The expected direction would be that higher levels of prenatal smoking exposure earlier in pregnancy are associated with a steeper increase in the hazard rate leading up to sudden unexpected infant death compared to later exposures.

Variable resolution:
- `cdc:UCOD` — OK: Underlying cause of death ICD-10 ICDF R95=SIDS R99=UNSPECIFIED W75=ACCIDENTAL SUFFOCATION (p.1)
- `cdc:CIG_REC` — OK: Cigarette smoking during pregnancy (p.1)
- `cdc:COMBGEST` — OK: Combined gestation in weeks GESTF 17-47=WEEKS (p.1)
- `cdc:SEX` — OK: Sex of infant (p.1)
- `cdc:AGED` — OK: Age at death in days NUMF 0-364=DAYS (p.1)
Blockers:
- The strategy requires stratifying prenatal smoking exposure by postconceptional age at which infants are exposed to smoking. However, the documentation for `CIG_REC` and `COMBGEST` does not provide a way to determine the specific timing of smoking during pregnancy relative to gestational weeks.

Caveats:
- The variable `CIG_REC` is categorized as `.B=DK/BLANK`, which indicates missing or unknown smoking status during pregnancy. This could introduce bias if the missingness is not random.

- The variable `COMBGEST` has a level of `99=UNKNOWN` for combined gestation in weeks, indicating potential missing data on gestational age that would be crucial for stratifying prenatal smoking exposure by postconceptional age.

- The variable `UCOD` includes the category `R99 = UNSPECIFIED`, which could introduce uncertainty and variability in the outcome definition.

- The variable `AGED` is documented as continuous but does not specify a range or granularity, making it unclear how to interpret time-to-event data accurately.

Not assessed by MMF: statistical power; causal validity / confounding adequacy; actual missingness rates (documentation only; no row-level data read).
