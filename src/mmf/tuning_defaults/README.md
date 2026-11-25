# Tuning folder

Everything you bring to an MMF run besides the data dictionaries lives here: the stance the model reasons from,
your goals and assumptions, the study designs, the ideas you judge important, the examples shown in prompts, which
optional checks run, and the papers. Point a run at this folder with `tuning:` in the config.

Every file and every key is optional. Whatever you leave out falls back to the package defaults. Text inside
`<!-- -->` comments is removed before use, so the guidance in these files never reaches the model.

| File | What it holds | Stages it reaches |
|---|---|---|
| `papers/ground_truth/` | Established findings: your own and others' published work. Novelty and prior art are measured against these. | A, B, C0 (used concepts), C1, C3, C4 novelty, D |
| `papers/future_directions/` | Papers whose open questions should steer new ideas: reviews, research agendas, calls. They are never counted as prior art. | A, C1, C3 (as support), C4 importance, D |
| `primer.md` | The scientific stance (system message). | C1, C3, C4 |
| `goals.md` | What the research should serve. | C1, C3, C4 |
| `assumptions.md` | Facts and rules taken as given. | C1, C3, C4, D |
| `designs.yaml` | The study designs ideas are generated and checked in. | C1, C3 |
| `importance_anchors.md` | Ideas you judge important (calibration). | C4 |
| `tuning.yaml` | Prompt examples, strategy-schema examples, reviewer, importance scale, checks, shortlist size and pick, paper order. | A, C0, C1, C3, C4, D, E |

Papers can be PDF, Word (.docx), Markdown or plain text. Files starting with `.` or `_` are ignored.

**Which edit re-runs what.** Every prompt is hashed after your tuning is filled in, and every stage is cached on
those hashes. Editing an example used by A re-runs A on every paper (the slowest stage); editing the primer, goals
or assumptions re-runs C1, C3 and C4; adding a future-directions paper runs A on it and re-runs C1, C3 and C4.

**Evaluation runs.** Goals, assumptions and example phrases steer the model. For a benchmark or a blinded
evaluation, fix the tuning before the first scored run and report it with the results.

The source roles (case series, denominator, population reference) are declared per data source in the config
(`codebooks[].roles`), not here: they are part of the method.
