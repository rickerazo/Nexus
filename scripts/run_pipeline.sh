#!/usr/bin/env bash
# Run the pipeline for a config. With --auto-approve, the review checkpoints (B, then the C shortlist with its
# top gaps ticked, or C in legacy mode) are approved without human inspection (for unattended/evaluation runs); the
# review files remain in the run directory and the report must be read as UNREVIEWED. Without it, the run stops at
# each checkpoint. PICK = how many shortlisted gaps an auto-approval ticks (default 5).
#   scripts/run_pipeline.sh examples/suid/config.yaml [run_dir] [--auto-approve]
set -euo pipefail
cd "$(dirname "$0")/.."
CFG=$1; RD=${2:-runs/$(basename "$CFG" .yaml)_$(date -u +%Y%m%dT%H%M%S)}; AUTO=${3:-}
PICK=${PICK:-5}
for attempt in 1 2 3 4; do
  # caffeinate keeps the Mac from idle-sleeping mid-call (a closed lid still sleeps unless on power with a display).
  set +e; caffeinate -is uv run mmf run "$CFG" --run-dir "$RD" > "$RD.log" 2>&1; rc=$?; set -e
  grep -v "^INFO httpx" "$RD.log" | tail -40
  if [ "$rc" -eq 0 ]; then
    echo "DONE $(date -u +%H:%M:%S): $RD/report.md"; exit 0
  elif [ "$rc" -eq 2 ] && [ "$AUTO" = "--auto-approve" ]; then
    uv run mmf approve "$RD" next --pick-top "$PICK"; echo "[auto-approved at $(date -u +%H:%M:%S)]"
  elif [ "$rc" -eq 2 ]; then
    echo "Stopped for review: $RD (see the review_*.md file named above)"; exit 2
  else
    echo "run failed (rc=$rc); see $RD.log"; exit 1
  fi
done
echo "still stopping for review after 3 approvals; see $RD.log"; exit 1
