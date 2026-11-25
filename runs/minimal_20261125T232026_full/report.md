# MMF strategy report — run `minimal_20261125T232026_full`

Backend `ollama`, model `qwen2.5:14b` (digest `7cdf5a0187d5`), seed 0, temperature 0.0, MMF 0.1.0.dev0.
LLM calls: 32; total attempts: 36.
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
### G2. The proportion of sudden unexpected infant deaths (SUID) differs among maternal age groups in the CDC case series.
- Rationale: This is a case-case comparison design that can identify associations but cannot establish causation or estimate population incidence rates due to the lack of a denominator source. The study will compare cases of SUID across different maternal age groups while controlling for other covariates like smoking during pregnancy, sex, and gestational age.
- Prior art: mini_manuscript.C2 highlights an excess risk in male infants after reaching 44 weeks postconceptional age, but the effect of maternal age on the developmental timeline remains unexplored. mini_agenda.C2 suggests that maternal age might influence SUID timing, but this relationship is not yet understood.
- Supporting claims: mini_manuscript.C2, mini_agenda.C2
- Required variables: `cdc:UCOD`, `cdc:MAGER9`, `cdc:CIG_REC`, `cdc:SEX`, `cdc:COMBGEST`
- Design: case_case (from idea I2); period 1983-2022
- Sources by role: case series: cdc; population reference: —; denominator: —
- Cannot establish: Causation, population incidence rates or risk.


## D. Strategies and E. feasibility
### S1 (for G2) — feasible
**Question.** Does the proportion of sudden unexpected infant deaths (SUID) differ among maternal age groups in the CDC case series?

| Element | Specification |
|---|---|
| Outcome | `cdc:UCOD` — ICD-10 codes R95, R99, and W75 indicate SUID. |
| Outcome subtypes | — |
| Exposures | `cdc:MAGER9` |
| Covariates | `cdc:CIG_REC`, `cdc:SEX`, `cdc:COMBGEST` |
| Interactions |  |
| Stratification |  |
| Offset | — |
| Denominator | — |
| Time scale | — |
| Derived variables | — |
| Design | case_crossover |
| Model class | logistic_regression |

Rationale: This case-case comparison design will compare cases of SUID across different maternal age groups while controlling for other covariates like smoking during pregnancy, sex, and gestational age. The study cannot establish causation or estimate population incidence rates due to the lack of a denominator source.

Expected direction: The logistic regression model is expected to show differences in odds ratios between maternal age groups, indicating varying proportions of SUID cases among different maternal ages.

Variable resolution:
- `cdc:UCOD` — OK: Underlying cause of death ICD-10 ICDF R95=SIDS R99=UNSPECIFIED W75=ACCIDENTAL SUFFOCATION (p.1)
- `cdc:MAGER9` — OK: Mother's age recode 9 (p.1)
- `cdc:CIG_REC` — OK: Cigarette smoking during pregnancy (p.1)
- `cdc:SEX` — OK: Sex of infant (p.1)
- `cdc:COMBGEST` — OK: Combined gestation in weeks GESTF 17-47=WEEKS (p.1)
Caveats:
- The variable UCOD is documented as having levels 'R95 = SIDS', 'R99 = UNSPECIFIED', and 'W75 = ACCIDENTAL SUFFOCATION'. However, the definition provided in the strategy includes only ICD-10 codes R95, R99, and W75 without specifying that they all indicate SUID. This could lead to definitional mismatches if some cases are not clearly categorized as SUID.

- The variable MAGER9 is documented with levels '1=UNDER 15', '2=15-19', '3=20-24'. The strategy does not account for maternal age groups above 24 years, which could introduce missingness and bias if these older age groups are relevant.

- The variable CIG_REC is documented with levels '.B=DK/BLANK', '1=NO', '2=YES'. Cases where the response is 'DK/BLANK' (don't know/blanks) may be misclassified as non-smokers, leading to potential measurement issues and missingness.

- The variable COMBGEST is documented with a level '99=UNKNOWN'. This could introduce likely missingness if many cases have unknown gestational age.

Not assessed by MMF: statistical power; causal validity / confounding adequacy; actual missingness rates (documentation only; no row-level data read).
