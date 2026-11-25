# Minimal example

A made-up manuscript, a made-up research agenda and a ten-variable codebook: every stage runs on the local model in
minutes. `make smoke` runs it end to end, approving the review stops.

| Path | What it is |
|---|---|
| `config.yaml` | One source playing two roles (case series and denominator), small context and few ideas |
| `tuning/goals.md` | One goal sentence |
| `tuning/tuning.yaml` | Only the keys that differ from the package defaults; everything else falls back |
| `tuning/papers/ground_truth/mini_manuscript.md` | What is already known |
| `tuning/papers/future_directions/mini_agenda.md` | Open questions that steer C1 and C4 |
| `data/mini_codebook.txt` | The data dictionary |

```bash
uv run mmf run examples/minimal/config.yaml                    # stops for review after B (the schema map)
uv run mmf approve runs/<run> B                                # after checking runs/<run>/review_B.md
uv run mmf run examples/minimal/config.yaml --run-dir runs/<run>      # C0-C5; stops at the shortlist
#   tick the gaps you want in runs/<run>/review_C_shortlist.md:  ## [x] G2 ...
uv run mmf approve runs/<run> C_shortlist
uv run mmf run examples/minimal/config.yaml --run-dir runs/<run>      # D and E on your picks; writes report.md
```
