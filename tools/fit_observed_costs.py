"""Fit the cost curve to observed cost workbooks and write pipeline parameters.

The last step of replacing this repository's modeled dollars:

    python tools/fetch_cost_data.py
    python tools/fit_observed_costs.py data/costs/*.xlsx
    QUEUETAX_COST_PARAMS=data/costs/params.json python -m queuetax.run_all

Accepts .xlsx or .csv. Column names are matched against the aliases in
shared.observed_costs, and anything unrecognized is named rather than dropped
silently, because a cost table whose network-upgrade column was not recognized
will otherwise fit cheerfully to nothing.

The report printed at the end is the part to read. A workbook that joins to 4%
of the queue still produces parameters; `join_rate_of_queue` and
`matched_mw_share` are what tell you whether to believe them.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from queuetax.shared import observed_costs  # noqa: E402
from queuetax.shared.data import queue_frame  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "costs" / "params.json"


def read_any(path: Path) -> pd.DataFrame:
    """Read a cost table from a spreadsheet or a CSV, then canonicalize it."""
    if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        book = pd.read_excel(path, sheet_name=None)
        # Published workbooks carry documentation sheets alongside the data.
        # Take the sheet that actually looks like a cost table.
        best, best_score = None, -1
        for name, sheet in book.items():
            lower = {c.lower().strip() for c in sheet.columns}
            score = sum(
                any(a in lower for a in aliases)
                for aliases in observed_costs.COLUMN_ALIASES.values()
            )
            if score > best_score:
                best, best_score = (name, sheet), score
        if best is None:
            raise ValueError(f"{path}: no sheets found")
        print(f"  using sheet {best[0]!r} ({best_score} recognized column groups)")
        frame = best[1]
    else:
        frame = pd.read_csv(path)
    tmp = path.with_suffix(".canonical.csv")
    frame.to_csv(tmp, index=False)
    try:
        return observed_costs.load_observed_costs(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    paths = [Path(a) for a in (argv or sys.argv[1:])]
    if not paths:
        print(__doc__)
        return 2
    missing = [p for p in paths if not p.exists()]
    if missing:
        print(f"not found: {missing}. Run tools/fetch_cost_data.py first.", file=sys.stderr)
        return 1

    tables = []
    for path in paths:
        print(f"reading {path}")
        tables.append(read_any(path))
    costs = pd.concat(tables, ignore_index=True)
    print(f"\n{len(costs):,} cost records across {len(paths)} file(s)")

    params, report = observed_costs.fit_cost_curve(queue_frame(), costs)
    print(json.dumps(report, indent=2, default=str))

    DEFAULT_OUT.parent.mkdir(parents=True, exist_ok=True)
    observed_costs.write_params(params, DEFAULT_OUT)
    print(f"\nwrote {DEFAULT_OUT.relative_to(ROOT)}")
    print(f"next: QUEUETAX_COST_PARAMS={DEFAULT_OUT.relative_to(ROOT)} python -m queuetax.run_all")
    if report["join_rate_of_queue"] < 0.10:
        print(
            "\nWARNING: these costs cover under a tenth of the queue. The fit will "
            "still run; whether it means anything is a judgement you now have to make."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
