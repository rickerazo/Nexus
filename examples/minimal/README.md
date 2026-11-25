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
uv run mmf run examples/minimal/config.yaml
uv run mmf approve runs/<run> B && uv run mmf run examples/minimal/config.yaml --run-dir runs/<run>
uv run mmf ideate examples/minimal/config.yaml --run-dir runs/<run>
```
