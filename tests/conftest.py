"""Shared fixtures.

Tests that only need arithmetic build tiny frames by hand. Tests that need the
real queue use a regional slice, which keeps the suite under a couple of
minutes while still running against real LBNL records rather than mocks.
Headline numbers are checked against results/*.json, which the pipeline wrote,
so the guard tests do not have to re-run a Monte Carlo to notice drift.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


@pytest.fixture(scope="session")
def full_frame() -> pd.DataFrame:
    from queuetax.shared.data import queue_frame

    return queue_frame()


@pytest.fixture(scope="session")
def small_frame(full_frame: pd.DataFrame) -> pd.DataFrame:
    """ISO-NE plus ERCOT: two regions, both with reported withdrawal dates."""
    return full_frame[full_frame["region"].isin(["ISO-NE", "ERCOT"])].copy()


@pytest.fixture(scope="session")
def results() -> dict:
    if not RESULTS.exists():
        pytest.skip("results/ not built; run python -m queuetax.run_all")
    out = {}
    for path in RESULTS.glob("*.json"):
        out[path.stem] = json.loads(path.read_text())
    return out


def toy_frame(rows: list[dict]) -> pd.DataFrame:
    """Build a minimal frame that run_study and enumerate_groups accept."""
    df = pd.DataFrame(rows)
    df["q_date"] = pd.to_datetime(df["q_date"])
    defaults = {
        "region": "PJM",
        "entity": "TESTCO",
        "technology": "Solar",
        "outcome": "pending",
        "q_year": df["q_date"].dt.year,
        "poi_cost_usd": 0.0,
        "locus_cost_factor": 1.0,
    }
    for col, val in defaults.items():
        if col not in df.columns:
            df[col] = val
    if "cluster_key" not in df.columns:
        df["cluster_key"] = df["locus"] + "|W0"
    return df
