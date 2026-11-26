# data/

The SUID example's data dictionaries: codebooks and user guides. The SUID papers are in `examples/suid/tuning/papers/ground_truth/` and the PubMed records in `examples/suid/literature/`. Everything is documentation. There is no row-level or patient data in this folder, and MMF never reads any. All files are tracked in git.

`manifest.json` records the sha256 of every file, so a run can be traced to the exact documents. Regenerate it with:

```bash
uv run mmf manifest --out data/manifest.json $(find data examples/suid/tuning/papers examples/suid/literature -type f \
  ! -name README.md ! -name manifest.json ! -name .DS_Store ! -name .gitkeep ! -name '*.py' | sort)
```

The codebooks stay here rather than in `examples/suid/` on the main branch: each source's path is part of the C3
cache key of the November 2026 runs, so moving them would re-run C3. On the public `release` branch they are in
`examples/suid/data/`.

Which files a run uses, and the role of each source, is set in `examples/suid/config.yaml`.

## codebooks/

Public documentation, downloaded from CDC.

| File | Source id | What it is |
|---|---|---|
| `LinkCO15Guide.pdf` | `cdc_linkco15` | NCHS user guide for the 2015 linked birth/infant death public-use file. Case series and births denominator. |
| `PRAMS_Phase_7_ARF_Codebook.pdf` | `prams_p7_arf` | CDC PRAMS Phase 7 (2012–2015) Analytic Research File codebook. Population reference. |
| `PRAMS_Phase_8_ARF_Codebook.pdf` | `prams_p8_arf` | CDC PRAMS Phase 8 (2016–2021) Analytic Research File codebook. Population reference. |
| `PRAMS_Phase_8_Standard_Section_II_Codebook.pdf` | `prams_p8_std2` | CDC PRAMS Phase 8 Standard Section II codebook. Population reference. A one-page document with five variables (`ID` and four weight-gain items); four are parsed. |

## documentation/

Documentation the investigator supplied from the team's analysis projects.

| File | Source id | What it is |
|---|---|---|
| `Codebook_Version5-1_031122.xlsx` | `ncfrp_v51` | National Fatality Review Case Reporting System (NFR-CRS) codebook v5.1 (file dated 031122), from the National Center for Fatality Review and Prevention. Case series. |
| `natl2015.pdf` | `cdc_natl15` | NCHS user guide for the 2015 natality public-use file. Births denominator. |
| `CDC_database_codeNames.xlsx` | `cdc_codenames` | Variable names and labels for the CDC birth and death files, from the team's analysis extract. A lookup list, not a dataset (no roles). |
| `LinkCO15Guide.pdf` | | Same file as `codebooks/LinkCO15Guide.pdf` (identical sha256). Not used by the config. |
| `INFRrace_AI.txt` | | The team's notes on recoding race categories (AI/AN, Asian, Black, NHPI, white, multirace, unknown) for analysis. Not a pipeline input. |
