#!/usr/bin/env bash
# Build the public repository as a fresh history: one commit holding the tree of the curated branch (default `main`),
# authored by the author. Refuses to build if a forbidden name or a course report is found.
# Usage: FORBIDDEN_RE='<regex of names that must not appear>' scripts/make_public_snapshot.sh <empty output dir> [ref]
# The names are passed in the environment so that they never appear in a public file.
set -euo pipefail
: "${FORBIDDEN_RE:?set FORBIDDEN_RE to the names that must not appear}"
OUT=${1:?usage: make_public_snapshot.sh <empty output dir> [ref]}
REF=${2:-main}
AUTHOR_NAME="Aravapalli Sai Chaithr Choudary"
AUTHOR_EMAIL="187167678+chaithr45@users.noreply.github.com"   # GitHub's private noreply address for the account
REPO=$(git rev-parse --show-toplevel)
SHA=$(git -C "$REPO" rev-parse --short "$REF")
mkdir -p "$OUT"
[ -z "$(ls -A "$OUT")" ] || { echo "output dir must be empty"; exit 1; }
git -C "$REPO" archive --format=tar "$REF" | tar -x -C "$OUT"
cd "$OUT"
# checks: no forbidden names in text files, no course reports, no agent instruction files
if grep -rIl -iE "$FORBIDDEN_RE" . ; then echo "forbidden name found"; exit 1; fi
for p in CLAUDE.md reports/ec418 reports/bisp reports/presentation reports/comparison reports/phase1 reports/phase1_nitw paper paper_v2; do
  [ ! -e "$p" ] || { echo "not allowed in the public snapshot: $p"; exit 1; }
done
git init -q -b main
git add -A
git -c user.name="$AUTHOR_NAME" -c user.email="$AUTHOR_EMAIL" commit -q -m "SeizeLUT: public snapshot of the research repository ($REF $SHA)"
echo "built $(git rev-parse --short HEAD) in $OUT from $REF $SHA: $(git ls-files | wc -l) files"
