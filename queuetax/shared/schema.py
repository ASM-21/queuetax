"""Canonical project schema.

Every track consumes this schema and nothing else, so a change in the LBNL file
layout breaks in one place instead of eight. Field names and semantics mirror
LBNL "Queued Up" exactly where a matching field exists, so real data drops in
without translation.

Provenance of every column is tagged:
    REAL      -- read directly from the LBNL release
    DERIVED   -- computed deterministically from REAL columns
    MODELED   -- produced by queuetax.shared.costgen, i.e. NOT observed
                 (see the substitution note at the top of costgen.py)
"""

from __future__ import annotations

# --- columns read straight from LBNL "Queued Up" -----------------------------
REAL_COLUMNS = {
    "q_id": "LBNL queue ID (not unique across entities; see ingest.project_id)",
    "region": "ISO/RTO or non-ISO region label",
    "entity": "transmission provider (ISO/RTO or utility)",
    "utility": "utility name",
    "state": "state",
    "county": "county",
    "poi_name": "point of interconnection name",
    "technology": "standardized resource type (LBNL type_clean)",
    "mw": "requested capacity, MW (sum of mw1..mw3 for hybrids)",
    "q_date": "interconnection request date",
    "q_year": "year of interconnection request",
    "wd_date": "withdrawal date, where reported",
    "on_date": "commercial operation date, where reported",
    "ia_date": "interconnection agreement date, where reported",
    "status": "LBNL q_status: active / withdrawn / operational / suspended",
    "cluster": "queue cluster label where the entity publishes one",
    "service": "ERIS / NRIS / both",
}

# --- columns queuetax derives ------------------------------------------------
DERIVED_COLUMNS = {
    "project_id": "entity + q_id + row ordinal; unique within the dataset",
    "outcome": "withdrawn / completed / pending, classified from STATUS not dates",
    "locus": "entity + county, the electrical study area proxy (see ingest)",
    "cluster_key": "study group key under the active study methodology",
    "tenure_days": "days from q_date to wd_date / on_date / dataset end",
    "tenure_observed": "True if the tenure endpoint is a reported date",
}

# --- columns the cost model invents ------------------------------------------
MODELED_COLUMNS = {
    "poi_cost_usd": "direct-assignment interconnection facilities cost",
    "network_cost_usd": "assigned share of shared network upgrade cost",
    "total_cost_usd": "poi_cost_usd + network_cost_usd",
    "cost_per_kw": "total_cost_usd / (mw * 1000)",
}

CANONICAL_COLUMNS = list(REAL_COLUMNS) + list(DERIVED_COLUMNS)

#: LBNL region labels, used as the balancing-authority axis in track 6.
REGIONS = [
    "CAISO",
    "ERCOT",
    "ISO-NE",
    "MISO",
    "NYISO",
    "PJM",
    "SPP",
    "Southeast",
    "West",
]

#: Outcome classes. "pending" covers active + suspended: neither resolved.
OUTCOMES = ["withdrawn", "completed", "pending"]

#: LBNL status -> queuetax outcome. Classified from STATUS, never from dates:
#: fewer than half of withdrawn projects carry a withdrawal date, so a
#: date-based rule silently understates withdrawal roughly two-fold.
STATUS_TO_OUTCOME = {
    "withdrawn": "withdrawn",
    "operational": "completed",
    "active": "pending",
    "suspended": "pending",
    "unknown": "pending",
}

#: Excel stores these as serial day numbers. openpyxl hands them back as ints,
#: and the 1900 leap-year bug means the correct origin is 1899-12-30, not
#: 1900-01-01. Getting this wrong turns every duration into NaN or nonsense.
EXCEL_EPOCH = "1899-12-30"

#: Technology labels retained as their own class; everything rarer is folded
#: into "Other" so per-technology cells in track 4 stay large enough to test.
MAJOR_TECHNOLOGIES = [
    "Solar",
    "Wind",
    "Battery",
    "Solar+Battery",
    "Gas",
    "Offshore Wind",
]


def check_schema(df, required=("project_id", "region", "mw", "q_date", "outcome")):
    """Raise if a frame is missing canonical columns a track depends on."""
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise KeyError(f"frame is missing canonical columns: {missing}")
    return True


def as_text(series):
    """Cast a column to text the way pandas 2's ``astype(str)`` did.

    Missing values become the literal string ``"nan"`` (``pd.NA`` becomes
    ``"<NA>"``). pandas 3 changed ``astype(str)`` to keep missing values
    missing, which silently turned every locus with no reported county into
    NaN and dropped those projects from every groupby. Several call sites also
    test for the ``"nan"`` sentinel on purpose (track 8's POI fallback, track
    9's unknown-utility filter), so the documented figures depend on it. Use
    this instead of ``astype(str)`` wherever the column can hold a gap.
    """
    return series.astype(object).map(str).astype(object)
