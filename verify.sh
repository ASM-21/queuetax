#!/usr/bin/env bash
# Build a throwaway environment, install QueueTax, run the pipeline, the tests
# and the claims guard. This is what "it works" means for this repo.
#
#   ./verify.sh          full run, about 8 minutes
#   ./verify.sh --quick  fewer Monte Carlo draws, about 4 minutes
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

echo "== exponent robustness"
python tools/exponent_robustness.py 0.70 0.90 --draws 60

echo "== recording repo counts"
python tools/collect_meta.py

echo "== claims guard"
python tools/check_claims.py

echo "== ALL GREEN"
