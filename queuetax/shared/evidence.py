"""Published real-world figures the model is parameterized or checked against.

One sourced ledger, data/external/evidence.csv, so a figure has exactly one
definition. Every row carries its source, URL, date, and whether the source is
primary (an ISO, FERC, Berkeley Lab, or the paper itself) or secondary (an
analyst's reading of primary data). Secondary figures are usable as
validation targets and should not be quoted as fact without checking the
primary document they summarize.

These are small, public, individually cited facts. Nothing here redistributes
Berkeley Lab's data files.
"""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "data" / "external" / "evidence.csv"


@lru_cache(maxsize=1)
def ledger() -> dict[str, dict]:
    with PATH.open(newline="") as f:
        rows = {r["id"]: r for r in csv.DictReader(f)}
    for r in rows.values():
        r["value"] = float(r["value"])
    return rows


def value(key: str) -> float:
    return ledger()[key]["value"]


def cite(key: str) -> str:
    r = ledger()[key]
    return f"{r['source']}, {r['date']} ({r['source_type']}): {r['url']}"


def destination_share(year: int) -> float:
    """Share of forfeited funds CAISO sent to still-needed network upgrades."""
    return value(f"caiso_{year}_to_upgrades") / value(f"caiso_{year}_forfeit_total")
