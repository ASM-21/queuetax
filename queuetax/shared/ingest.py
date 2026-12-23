"""Load the LBNL "Queued Up" 2025 release into the canonical schema.

Source: Lawrence Berkeley National Laboratory, "Queued Up" data file through
2024 (v2). emp.lbl.gov is outside this build environment's network allowlist,
which is a property of the sandbox and not of Berkeley Lab, so the file
is obtained from the GitHub mirror keanuhea/interconnection-queue-analysis and
cached under data/. Nothing is re-cleaned: the sheet is read as published.

The exact file is pinned in data/queue_source.json: the mirror commit, the
byte count and the SHA-256. tools/fetch_data.py refuses anything else, the
pipeline records the digest of the file it actually read, and the claims guard
refuses results computed from a different one.

Two ingest traps are load-bearing and both are pinned by tests:

1. Dates are Excel serial day numbers with origin 1899-12-30. Parsing them with
   the default pandas origin, or with to_datetime's string parser, silently
   produces NaT and every duration in the repo becomes NaN.

2. Outcome must be classified from q_status, never from the presence of a date.
   Only about half of withdrawn projects carry a wd_date, so a date-based rule
   understates withdrawal by roughly two-fold.
"""

from __future__ import annotations

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import schema

SHEET = "03. Complete Queue Data"
SOURCE_PIN = Path(__file__).resolve().parents[2] / "data" / "queue_source.json"


@lru_cache(maxsize=1)
def pinned_source() -> dict:
    """The input file the documented results were computed from."""
    return json.loads(SOURCE_PIN.read_text())


DEFAULT_FILE = pinned_source()["file"]

#: Dataset closes at the end of 2024; pending projects are censored here.
DATA_END = pd.Timestamp("2024-12-31")

#: Analysis window. Pre-2000 requests are a thin, structurally different tail
#: (1,069 requests over 30 years) and are dropped rather than pooled.
MIN_QUEUE_YEAR = 2000


def data_path(filename: str = DEFAULT_FILE) -> Path:
    """Locate the cached LBNL workbook."""
    env = os.environ.get("QUEUETAX_DATA")
    if env:
        return Path(env)
    here = Path(__file__).resolve().parents[2]
    return here / "data" / filename


def require_data(path: Path) -> Path:
    """Fail with instructions, not a bare traceback, when the workbook is missing."""
    if not path.exists():
        pin = pinned_source()
        raise FileNotFoundError(
            f"{path} not found. Run tools/fetch_data.py, which downloads it from "
            f"{pin['mirror']['repository']} at commit {pin['mirror']['commit'][:12]} "
            "and checks its SHA-256."
        )
    return path


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def input_fingerprint(path: str | Path | None = None) -> dict:
    """Which file a run actually read, and whether it is the pinned one."""
    path = require_data(Path(path) if path is not None else data_path())
    digest = file_sha256(path)
    return {
        "file": path.name,
        "bytes": int(path.stat().st_size),
        "sha256": digest,
        "matches_pinned": digest == pinned_source()["sha256"],
    }


def parse_excel_serial(series: pd.Series) -> pd.Series:
    """Convert an LBNL date column (Excel serial days) to timestamps.

    Values outside a plausible queue-era window are dropped rather than
    silently wrapped, which is what catches a wrong-origin regression.
    """
    numeric = pd.to_numeric(series, errors="coerce")
    out = pd.to_datetime(numeric, unit="D", origin=schema.EXCEL_EPOCH, errors="coerce")
    implausible = out.notna() & ((out < "1960-01-01") | (out > "2100-01-01"))
    out[implausible] = pd.NaT
    return out


def _total_mw(df: pd.DataFrame) -> pd.Series:
    """Hybrid projects report capacity across mw1..mw3; sum them."""
    parts = [pd.to_numeric(df[c], errors="coerce").fillna(0.0) for c in ("mw1", "mw2", "mw3")]
    return parts[0] + parts[1] + parts[2]


def load_queue(
    path: str | Path | None = None,
    min_year: int = MIN_QUEUE_YEAR,
    generation_only: bool = True,
) -> pd.DataFrame:
    """Read the LBNL workbook and return the canonical project frame."""
    path = require_data(Path(path) if path is not None else data_path())
    raw = pd.read_excel(path, sheet_name=SHEET, skiprows=1)
    return normalize(raw, min_year=min_year, generation_only=generation_only)


def normalize(
    raw: pd.DataFrame, min_year: int = MIN_QUEUE_YEAR, generation_only: bool = True
) -> pd.DataFrame:
    """Map the published sheet onto the canonical schema."""
    df = pd.DataFrame(index=raw.index)
    df["q_id"] = schema.as_text(raw["q_id"])
    df["region"] = schema.as_text(raw["region"])
    df["entity"] = schema.as_text(raw["entity"])
    df["utility"] = schema.as_text(raw["utility"])
    df["state"] = schema.as_text(raw["state"])
    df["county"] = schema.as_text(raw["county_state_pairs"])
    df["poi_name"] = schema.as_text(raw["poi_name"])
    df["technology"] = schema.as_text(raw["type_clean"])
    df["mw"] = _total_mw(raw)
    df["q_date"] = parse_excel_serial(raw["q_date"])
    df["q_year"] = pd.to_numeric(raw["q_year"], errors="coerce")
    df["wd_date"] = parse_excel_serial(raw["wd_date"])
    df["on_date"] = parse_excel_serial(raw["on_date"])
    df["ia_date"] = parse_excel_serial(raw["ia_date"])
    df["status"] = schema.as_text(raw["q_status"]).str.lower()
    df["cluster"] = raw["cluster"]
    df["service"] = raw["service"]
    df["project_type"] = schema.as_text(raw["project_type"])

    # Outcome from STATUS. See module docstring, trap 2.
    df["outcome"] = df["status"].map(schema.STATUS_TO_OUTCOME).fillna("pending")

    df["project_id"] = (
        df["entity"].str.replace(r"\s+", "", regex=True)
        + "-"
        + df.index.astype(str)
        + "-"
        + df["q_id"].str.replace(r"\s+", "", regex=True).str.slice(0, 20)
    )

    if generation_only:
        df = df[df["project_type"] == "Generation"]
    df = df[df["q_year"].between(min_year, 2024)]
    df = df[df["mw"] > 0]
    df = df[df["q_date"].notna()]
    df = df[df["region"].isin(schema.REGIONS)]

    df["technology"] = np.where(
        df["technology"].isin(schema.MAJOR_TECHNOLOGIES), df["technology"], "Other"
    )
    df["locus"] = df["entity"] + " | " + df["county"]
    df = _add_tenure(df)
    return df.reset_index(drop=True)


def _add_tenure(df: pd.DataFrame) -> pd.DataFrame:
    """Days in queue, with an explicit observed/censored flag.

    Withdrawn projects without a wd_date and pending projects are censored at
    the dataset end. Track 2's hazard estimate uses the flag; anything that
    treats censored tenure as observed will overstate time-to-withdrawal.
    """
    end = pd.Series(DATA_END, index=df.index)
    endpoint = pd.Series(pd.NaT, index=df.index)
    endpoint = endpoint.where(df["outcome"] != "withdrawn", df["wd_date"])
    endpoint = endpoint.where(df["outcome"] != "completed", df["on_date"])
    df = df.copy()
    df["tenure_observed"] = endpoint.notna()
    endpoint = endpoint.fillna(end)
    df["tenure_days"] = (endpoint - df["q_date"]).dt.days.clip(lower=0)
    return df


def assign_cluster_windows(
    df: pd.DataFrame, window_months: int = 12, anchor_year: int = 2000
) -> pd.Series:
    """Assign each project to a cluster window at its locus.

    A cluster window is an arbitrary modeling choice: the entities that publish
    cluster labels use windows from six months (CAISO) to two years (some
    non-ISO queues). The default 12 months is stated, not derived, and track 8
    re-runs track 1 at 24 months to see whether the direction survives.
    """
    months = (df["q_date"].dt.year - anchor_year) * 12 + (df["q_date"].dt.month - 1)
    window_index = (months // window_months).astype(int)
    return df["locus"] + " | W" + window_index.astype(str)


def real_cluster_key(df: pd.DataFrame) -> pd.Series:
    """Study-group key from the entity's OWN published cluster label.

    Only available where the entity publishes one (CAISO, MISO, SPP mostly).
    Used in track 1 to check whether the simulated window is a fair stand-in
    for a real cluster, rather than assuming it.
    """
    has = df["cluster"].notna()
    key = pd.Series(pd.NA, index=df.index, dtype="object")
    key[has] = (
        schema.as_text(df.loc[has, "entity"])
        + " | "
        + schema.as_text(df.loc[has, "cluster"])
        + " | "
        + schema.as_text(df.loc[has, "county"])
    )
    return key


def cohort_outcome_rates(df: pd.DataFrame, mature_through: int = 2018) -> pd.DataFrame:
    """Withdrawal / completion shares by region for mature cohorts.

    Mature = requested in or before `mature_through`, so the cohort has had
    time to resolve. Rates computed over recent cohorts are dominated by
    still-active projects and are not comparable to gatingfactor's published
    figures.
    """
    mature = df[df["q_year"] <= mature_through]
    tab = (
        mature.groupby("region")["outcome"]
        .value_counts(normalize=True)
        .unstack()
        .reindex(columns=schema.OUTCOMES)
        .fillna(0.0)
    )
    tab["n"] = mature.groupby("region").size()
    return tab
