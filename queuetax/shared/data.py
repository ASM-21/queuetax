"""One entry point every track uses to get an analysis-ready frame.

Reading and normalizing the LBNL workbook costs about ten seconds, so the
canonical frame is cached under data/cache/. The cache key covers everything
the frame is built from: the cost parameters, the cluster window, the SHA-256
of the workbook actually read, and the source of the modules that build it.

An earlier version keyed the cache on the cost parameters alone. Pointing
QUEUETAX_DATA at a different workbook, which the data notes invited readers to
do, silently returned the frame built from the old one, and so did any change
to the ingest code. The key also carries the pandas version: a pickle written by
pandas 3 crashed pandas 2 on read. The cache is a disposable local artifact;
deleting it only costs time.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from . import costgen, ingest
from .costgen import DEFAULT_PARAMS, CostParams

CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"

#: Modules whose code determines the cached frame. Editing any of them must
#: invalidate the cache rather than wait for someone to delete it.
FRAME_MODULES = ("ingest.py", "costgen.py", "schema.py", "data.py")


def _code_digest() -> str:
    here = Path(__file__).resolve().parent
    digest = hashlib.blake2b(digest_size=8)
    for name in FRAME_MODULES:
        digest.update((here / name).read_bytes())
    return digest.hexdigest()


def _cache_key(params: CostParams, window_months: int, input_sha256: str) -> str:
    payload = (
        repr(sorted(asdict(params).items()))
        + f"|w{window_months}|in:{input_sha256}|code:{_code_digest()}"
        # The cache is a pickle, which pandas does not promise to read across
        # versions, and pandas 2 and 3 build different frames from the same
        # code if a cast is left version-dependent.
        + f"|pandas:{pd.__version__}"
    )
    return hashlib.blake2b(payload.encode(), digest_size=8).hexdigest()


def queue_frame(
    params: CostParams = DEFAULT_PARAMS,
    window_months: int = 12,
    use_cache: bool = True,
) -> pd.DataFrame:
    """Real LBNL queue plus modeled cost inputs and study-group keys."""
    source = ingest.require_data(ingest.data_path())
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = _cache_key(params, window_months, ingest.file_sha256(source))
    path = CACHE_DIR / f"queue_{key}.pkl"
    if use_cache and path.exists():
        return pd.read_pickle(path)
    df = ingest.load_queue(source)
    df = costgen.attach_cost_inputs(df, params)
    df["cluster_key"] = ingest.assign_cluster_windows(df, window_months=window_months)
    df["real_cluster_key"] = ingest.real_cluster_key(df)
    if use_cache:
        df.to_pickle(path)
    return df
