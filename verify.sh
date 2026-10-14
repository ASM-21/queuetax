#!/usr/bin/env bash
# Build a throwaway environment, install QueueTax, run the pipeline, the tests
# and the claims guard. This is what "it works" means for this repo.
#
#   ./verify.sh          full run, about 35 minutes
#   ./verify.sh --quick  fewer Monte Carlo draws, roughly half that
set -euo pipefail

MODE="${1:-}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$(mktemp -d)/venv"

echo "== building a clean venv in $VENV"
# --copies so this works on filesystems without symlinks.
python3 -m venv --copies "$VENV"
# shellcheck disable=SC1091
source "$VENV/bin/activate"
pip install --quiet --upgrade pip
pip install --quiet -e "$REPO[dev]"

cd "$REPO"
echo "== fetching the LBNL workbook if needed"
python tools/fetch_data.py

echo "== running the pipeline"
if [ "$MODE" = "--quick" ]; then
  python -m queuetax.run_all --quick
else
  python -m queuetax.run_all
fi

echo "== tests"
pytest -q

echo "== recording repo counts"
python tools/collect_meta.py

if [ "$MODE" = "--quick" ]; then
  echo "== SKIPPING the exponent table and the claims guard"
  echo "   Documented figures come from the full pipeline; a reduced-draw run"
  echo "   cannot reproduce them, and check_claims will say so if you try."
else
  echo "== exponent robustness"
  python tools/exponent_robustness.py 0.70 0.90 --draws 60
  python tools/anchor_sensitivity.py

  echo "== claims guard"
  python tools/check_claims.py
fi

echo "== ALL GREEN"
