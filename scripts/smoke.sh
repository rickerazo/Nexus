#!/usr/bin/env bash
# End-to-end smoke run on the minimal example (examples/minimal) with the local model, auto-approving the review
# checkpoints (B, then the C shortlist with its top gap ticked).
set -euo pipefail
cd "$(dirname "$0")/.."
RD=${1:-runs/smoke_$(date -u +%Y%m%dT%H%M%S)}
CFG=${2:-examples/minimal/config.yaml}
for attempt in 1 2 3 4; do
  set +e; uv run mmf run "$CFG" --run-dir "$RD"; rc=$?; set -e
  if [ "$rc" -eq 0 ]; then echo "smoke OK: $RD/report.md"; exit 0; fi
  [ "$rc" -eq 2 ] || { echo "run failed rc=$rc"; exit 1; }
  uv run mmf approve "$RD" next --pick-top 1
done
echo "still stopping for review after 3 approvals"; exit 1
