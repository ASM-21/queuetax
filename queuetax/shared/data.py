"""One entry point every track uses to get an analysis-ready frame.

Reading and normalizing the LBNL workbook costs about ten seconds, so the
canonical frame is cached under data/cache/. The cache key includes the cost
parameters, so changing a cost assumption cannot silently reuse a stale frame.
The cache is a disposable local artifact; deleting it only costs time.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from . import costgen, ingest
from .costgen import DEFAULT_PARAMS, CostParams

CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"


def _cache_key(params: CostParams, window_months: int) -> str:
    payload = repr(sorted(asdict(params).items())) + f"|w{window_months}"
    return hashlib.blake2b(payload.encode(), digest_size=8).hexdigest()


def queue_frame(
    params: CostParams = DEFAULT_PARAMS,
    window_months: int = 12,
    use_cache: bool = True,
) -> pd.DataFrame:
    """Real LBNL queue plus modeled cost inputs and study-group keys."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"queue_{_cache_key(params, window_months)}.pkl"
    if use_cache and path.exists():
        return pd.read_pickle(path)
    df = ingest.load_queue()
    df = costgen.attach_cost_inputs(df, params)
    df["cluster_key"] = ingest.assign_cluster_windows(df, window_months=window_months)
    df["real_cluster_key"] = ingest.real_cluster_key(df)
    if use_cache:
        df.to_pickle(path)
    return df
