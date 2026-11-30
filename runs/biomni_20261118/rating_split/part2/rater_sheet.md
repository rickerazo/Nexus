# Blinded rater sheet, part 2 of 2 (13 questions)

Rate each question with the steps and rubric in docs/RATING.md.

## Q319

- **Question:** The proportion of mothers with pre-pregnancy hypertension among SUID cases is higher compared to the weighted prevalence in the general population.
- **Sources:** case: cdc_linkco15, ncfrp_v51; reference: prams_p7_arf, prams_p8_arf; years 2012–2021
- **Variables:** cdc_linkco15:RF_PHYPE; cdc_linkco15:RF_PDIAB; ncfrp_v51:ISSprechronicdiseasebef; prams_p7_arf:WTANAL; prams_p8_arf:WTANAL; prams_p7_arf:PRE_CKBP; prams_p8_arf:RF_PHYPE
- **Rationale:** This study aims to compare the prevalence of maternal pre-pregnancy health conditions between SUID cases and a representative sample of the general population. The design uses case-population comparison, which can establish whether there is an association but not causality or incidence rates.
- **Prior art:** suid_literature_abstracts.C10 suggests that maternal obesity increases SUID risk, but no research has systematically analyzed prepregnancy health conditions and their influence on SUID incidence. This study aims to fill this gap by focusing specifically on pre-pregnancy maternal health conditions.
- **Cannot establish:** The design cannot establish causality or incidence rates; it can only compare proportions between cases and a population reference.

## Q697

- **Question:** How does preterm birth influence the incidence rate of SUID across different postconceptional age intervals?
- **Sources:** case: cdc_linkco15; denominator: cdc_natl15; years 2016–2021
- **Variables:** cdc_linkco15:GESTWK; cdc_natl15:LIVEBIRTH
- **Rationale:** Determining if prematurity affects risk differently depending on developmental timing can improve targeted prevention strategies.
- **Prior art:** The manuscript touches upon this but does not provide detailed analysis by specific postconceptional ages. Literature abstracts also lack focus here.
- **Cannot establish:** It cannot establish causation without further experimental designs.

## Q337

- **Question:** Is there an association between maternal smoking during pregnancy and SUID incidence?
- **Sources:** case: cdc_linkco15; reference: ncfrp_v51; denominator: cdc_linkco15; years 2016–2020
- **Variables:** cdc_linkco15:SMOKING; ncfrp_v51:MOM_SMOKE
- **Rationale:** Maternal smoking is known to be a risk factor for several adverse health outcomes in infants.
- **Prior art:** No similar work found in existing literature focusing specifically on this relationship using the available data sources.
- **Cannot establish:** Cannot establish causality without additional longitudinal data.

## Q605

- **Question:** Does infant feeding method impact SUID incidence?
- **Sources:** case: cdc_linkco15; denominator: cdc_linkco15; years 2016–2020
- **Variables:** cdc_linkco15:INFANTFEED
- **Rationale:** Infant feeding methods can influence nutrition and health outcomes.
- **Prior art:** No similar work found in existing literature focusing specifically on this relationship using the available data sources.
- **Cannot establish:** Cannot establish causality without additional longitudinal data.

## Q152

- **Question:** Does prenatal care influence SUID incidence?
- **Sources:** case: cdc_linkco15; denominator: cdc_linkco15; years 2016–2020
- **Variables:** cdc_linkco15:PREGCARE
- **Rationale:** Prenatal care can affect the health of both mother and infant.
- **Prior art:** No similar work found in existing literature focusing specifically on this relationship using the available data sources.
- **Cannot establish:** Cannot establish causality without additional longitudinal data.

## Q978

- **Question:** The proportion of mothers who had pre-pregnancy health checks for chronic diseases, high blood pressure, diabetes, and depression/anxiety is compared between SUID cases and PRAMS mothers from 2012-2015.
- **Sources:** case: ncfrp_v51; reference: prams_p7_arf; years 2012–2015
- **Variables:** ncfrp_v51:ISSprechronicdiseasebef; ncfrp_v51:ISSprechronicdiseasedur; prams_p7_arf:PRE_CKBP; prams_p7_arf:PRE_CKD; prams_p7_arf:PRE_DEPR; prams_p7_arf:WTANAL
- **Rationale:** This study design compares the use of pre-pregnancy health checks between SUID cases and a population reference using available data sources. The variables are measurable in both datasets, allowing for a valid comparison.
- **Prior art:** None in the inputs; existing manuscripts focus on developmental windows, bed sharing, smoking during pregnancy, and prematurity but do not address pre-pregnancy health checks specifically.
- **Cannot establish:** The design cannot establish causality or incidence rates; it can only compare proportions of pre-pregnancy health checks between SUID cases and the general population.

## Q576

- **Question:** Is preterm birth associated with an increased risk of SUID?
- **Sources:** case: ncfrp_v51; reference: prams_p7_arf, prams_p8_arf; denominator: cdc_linkco15; years 2016–2019
- **Variables:** ncfrp_v51:PRETERM_BIRTH; prams_p7_arf:GESTATIONAL_AGE
- **Rationale:** Is preterm birth associated with an increased risk of SUID?
- **Prior art:** The closest work is the manuscript on developmental timing of SUID and bed sharing, which did not explore PRETERM_BIRTH, GESTATIONAL_AGE.
- **Cannot establish:**

## Q939

- **Question:** Is there an association between socioeconomic status and SUID incidence?
- **Sources:** case: cdc_linkco15; denominator: cdc_linkco15; years 2016–2020
- **Variables:** cdc_linkco15:SES
- **Rationale:** Socioeconomic factors may influence access to healthcare and environmental risks.
- **Prior art:** No similar work found in existing literature focusing specifically on this relationship using the available data sources.
- **Cannot establish:** Cannot establish causality without additional longitudinal data.

## Q361

- **Question:** The proportion of mothers reporting smoking during pregnancy differs between PRAMS Phase 7 and Phase 8.
- **Sources:** reference: prams_p8_arf, prams_p7_arf; years 2012–2021
- **Variables:** prams_p8_arf:CIG_PRIOR; prams_p8_arf:MOMSMOKE; prams_p7_arf:CIG_PRIOR; prams_p7_arf:MOMSMOKE; prams_p8_arf:WTANAL; prams_p7_arf:WTANAL
- **Rationale:** This design fits the available sources and can compare how maternal smoking is recorded differently in PRAMS Phase 7 versus Phase 8. The study aims to understand potential biases introduced by changes in measurement methods over different phases.
- **Prior art:** SUID_manuscript_v9_clean.C10 and bedsharing_ms_v7.C23 both mention the impact of missing maternal smoking data, but do not address differences between PRAMS phases, leaving this question open.
- **Cannot establish:** incidence or risk, only proportions among cases.

## Q511

- **Question:** Is the risk of SUID associated with bed sharing different across postconceptional age windows?
- **Sources:** case: ncfrp_v51; reference: prams_p7_arf, prams_p8_arf; denominator: cdc_linkco15; years 2016–2019
- **Variables:** ncfrp_v51:BED_SHARING; prams_p7_arf:BED_SHARING
- **Rationale:** Is the risk of SUID associated with bed sharing different across postconceptional age windows?
- **Prior art:** The closest work is the manuscript on developmental timing of SUID and bed sharing, which did not explore BED_SHARING, BED_SHARING.
- **Cannot establish:**

## Q484

- **Question:** The proportion of mothers reporting pregnancy weight gain differs between PRAMS Phase 8 Analytic Research File and Standard Section II.
- **Sources:** reference: prams_p8_arf, prams_p8_std2; years 2016–2021
- **Variables:** prams_p8_arf:MAT_PRWT; prams_p8_arf:PG_GDB8; prams_p8_arf:TLK_WT_RAW; prams_p8_arf:WTANAL; prams_p8_std2:PGWTGN8_DK; prams_p8_std2:PGWTGNU8
- **Rationale:** This design can be carried out using the provided data sources as they enable a direct comparison between PRAMS_P8_ARF and PRAMS_P8_STD2 on recording pregnancy weight gain related to SUID risk factors.
- **Prior art:** None in the inputs. The manuscript claims do not address discrepancies between PRAMS Phase 8 ARF and Standard Section II, leaving this question open for investigation.
- **Cannot establish:** incidence rates or risk ratios since it does not have a denominator source; can only compare proportions among cases.

## Q836

- **Question:** The proportion of SUID cases with recorded pregnancy weight gain differs between NCFR-P v5.1 and PRAMS Phase 8 ARF.
- **Sources:** case: ncfrp_v51; reference: prams_p8_arf, prams_p8_std2; years 2008–2021
- **Variables:** ncfrp_v51:INF4momwtgn; ncfrp_v51:INF4mompregwt; prams_p8_arf:MOMLBS; prams_p8_arf:MAT_PRWT; prams_p8_arf:PG8_NAUS; prams_p8_std2:PGWTGN8; prams_p8_arf:WTANAL
- **Rationale:** This design compares how the same concept (pregnancy weight gain) is measured differently across two distinct sources (NCFR-P case series vs. PRAMS population reference).
- **Prior art:** The manuscripts have not addressed the comparability or differences in recording pregnancy weight gain between case series and population reference datasets, which could influence risk factor analysis for SUID.
- **Cannot establish:** incidence or risk, only proportions among cases.

## Q164

- **Question:** Does maternal age impact SUID incidence?
- **Sources:** case: cdc_linkco15; denominator: cdc_linkco15; years 2016–2020
- **Variables:** cdc_linkco15:MOMAGE
- **Rationale:** Maternal age is associated with various health outcomes in infants.
- **Prior art:** No similar work found in existing literature focusing specifically on this relationship using the available data sources.
- **Cannot establish:** Cannot establish causality without additional longitudinal data.
