#!/usr/bin/env bash
# Build or update the public `release` branch from the current commit of main.
#
# `release` is an orphan branch (no development history): the package, tests, examples, evaluation and benchmark
# code and the method docs. It leaves out runs/, legacy/, and the project's handoff, plans and reports, and moves the
# SUID data dictionaries from data/ into examples/suid/data/. The public README and docs/method.md come from
# release_overlay/. The first run creates the branch; later runs add one commit on top. Nothing is pushed:
#   git push origin release
#
# It works in a temporary git worktree, so the working tree of main is never touched.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "commit your changes on main first"; exit 1; }
SRC=$(git rev-parse --short HEAD)
WT=$(mktemp -d)/release
trap 'git worktree remove --force "$WT" 2>/dev/null || true' EXIT

if git show-ref --verify --quiet refs/heads/release; then
  git worktree add -q "$WT" release
  git -C "$WT" rm -rq --ignore-unmatch . >/dev/null
else
  git worktree add -q --detach "$WT" HEAD
  git -C "$WT" checkout -q --orphan release
  git -C "$WT" rm -rfq . >/dev/null
fi

KEEP=(src tests examples evaluation scripts benchmarks docs/architecture.md docs/evaluation_protocol.md
      LICENSE CITATION.cff Makefile pyproject.toml uv.lock .gitignore .pre-commit-config.yaml .env.example
      .python-version .github)
git archive HEAD "${KEEP[@]}" | tar -x -C "$WT"
git archive HEAD data | tar -x -C "$WT/examples/suid"          # data/ -> examples/suid/data/
git archive HEAD release_overlay | tar -x -C "$WT" --strip-components=1
rm -f "$WT/scripts/make_release.sh"

cd "$WT"
MAIN=https://github.com/rickerazo/Nexus/blob/main
# paths and links that differ on the release branch
sed -i.bak 's#path: data/#path: examples/suid/data/#' examples/suid/config.yaml
sed -i.bak '/^# The codebooks stay in data\/ on the main branch/,/^# runs (runs\/), so moving them would re-run C3\.$/d' examples/suid/config.yaml
python3 - "$MAIN" <<'PY'
import json, re, sys
from pathlib import Path
main = sys.argv[1]
# manifest: data/... -> examples/suid/data/...
m = Path("examples/suid/data/manifest.json")
d = json.loads(m.read_text())
m.write_text(json.dumps({(f"examples/suid/{k}" if k.startswith("data/") else k): v for k, v in d.items()}, indent=2) + "\n")
r = Path("examples/suid/data/README.md"); t = r.read_text()
t = t.replace("# data/", "# examples/suid/data/", 1)
t = re.sub(r"The codebooks stay here rather than.*?`examples/suid/data/`\.\n\n", "", t, flags=re.S)
t = t.replace("--out data/manifest.json $(find data examples/suid/tuning/papers", "--out examples/suid/data/manifest.json $(find examples/suid/data examples/suid/tuning/papers")
r.write_text(t)
s = Path("examples/suid/README.md"); t = s.read_text()
t = t.replace("On the main branch they are in `data/` (see `data/README.md` for each file's provenance).", "In `data/` (see `data/README.md` for each file's provenance).")
s.write_text(t)
# links to files that exist only on main
for p in [Path("docs/architecture.md"), Path("docs/evaluation_protocol.md"), Path("benchmarks/biomni/README.md"),
          Path("evaluation/rubric.md")]:
    t = p.read_text()
    t = re.sub(r"\]\((?:\.\./)*(?:docs/)?(HANDOFF\.md|plans/[^)#]+|reports/[^)#]+|specific_aims\.md|outline\.md)(#[^)]*)?\)",
               lambda mo: f"]({main}/docs/{mo.group(1)}{mo.group(2) or ''})", t)
    p.write_text(t)
PY
find . -name '*.bak' -delete
printf '\n# your own runs (the main branch tracks the runs reported in the paper)\nruns/\n' >> .gitignore
sed -i.bak 's#^CONFIG ?= .*#CONFIG ?= examples/minimal/config.yaml#' Makefile && rm -f Makefile.bak

git add -A
if git diff --cached --quiet; then echo "release is already up to date with $SRC"; exit 0; fi
if git rev-parse -q --verify HEAD >/dev/null 2>&1; then MSG="Update from main $SRC"; else MSG="MMF public release (from main $SRC)"; fi
git -c core.hooksPath=/dev/null commit -q -m "$MSG" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
echo "release: $(git log --oneline -1)"
