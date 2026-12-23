"""Ingest tests. The two traps here silently corrupt everything downstream."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from queuetax.shared import ingest, schema


def test_excel_serial_origin_is_1899_12_30():
    # 43511 is the serial for 2019-02-15 under the Excel epoch. Parsing with
    # the naive 1900-01-01 origin shifts every date by two days, and parsing
    # the integers as strings produces NaT, which turns every duration in the
    # repo into NaN without raising anything.
    out = ingest.parse_excel_serial(pd.Series([43511]))
    assert out.iloc[0] == pd.Timestamp("2019-02-15")
    naive = pd.to_datetime(pd.Series([43511]), unit="D", origin="1900-01-01")
    assert naive.iloc[0] != out.iloc[0]


def test_excel_serial_rejects_implausible_dates():
    out = ingest.parse_excel_serial(pd.Series([1, 43511, 10**7]))
    assert pd.isna(out.iloc[0]) and pd.isna(out.iloc[2])
    assert out.iloc[1] == pd.Timestamp("2019-02-15")


def test_excel_serial_handles_text_and_missing():
    out = ingest.parse_excel_serial(pd.Series(["", None, "not a date", 43511]))
    assert out.isna().sum() == 3


def test_outcome_comes_from_status_not_dates(full_frame):
    withdrawn = full_frame[full_frame["outcome"] == "withdrawn"]
    dated = full_frame["wd_date"].notna().sum()
    # Classifying withdrawal by the presence of a withdrawal date would find
    # roughly half the withdrawals that STATUS reports.
    assert dated < 0.75 * len(withdrawn)
    assert len(withdrawn) > 15_000


def test_status_map_covers_every_status_in_the_file(full_frame):
    assert set(full_frame["status"]).issubset(set(schema.STATUS_TO_OUTCOME))
    assert set(full_frame["outcome"]).issubset(set(schema.OUTCOMES))


def test_population_shape_is_the_published_release(full_frame):
    assert 32_000 < len(full_frame) < 33_000
    assert full_frame["q_year"].between(2000, 2024).all()
    assert (full_frame["mw"] > 0).all()
    assert set(full_frame["region"]).issubset(set(schema.REGIONS))


def test_hybrid_capacity_is_summed_across_mw_columns():
    raw = pd.DataFrame(
        {
            "q_id": ["A"],
            "q_status": ["active"],
            "q_date": [43511],
            "prop_date": [np.nan],
            "on_date": [np.nan],
            "wd_date": [np.nan],
            "ia_date": [np.nan],
            "county_state_pairs": ["Berks, PA"],
            "state": ["PA"],
            "poi_name": ["X"],
            "type_clean": ["Solar+Battery"],
            "mw1": [100.0],
            "mw2": [50.0],
            "mw3": [np.nan],
            "region": ["PJM"],
            "entity": ["PJM"],
            "utility": ["AEP"],
            "cluster": [None],
            "service": ["NRIS"],
            "project_type": ["Generation"],
            "q_year": [2019],
        }
    )
    out = ingest.normalize(raw)
    assert out["mw"].iloc[0] == 150.0


def test_a_project_with_no_reported_county_keeps_its_locus():
    """pandas 3 changed ``astype(str)`` to leave missing values missing, which
    made the locus of the 123 projects with no reported county NaN, so their
    cluster key was NaN and every groupby dropped them. The documented figures
    were computed with them in, keyed as ``"<entity> | nan"``."""
    raw = pd.DataFrame(
        {
            "q_id": ["A", "B"],
            "q_status": ["withdrawn", "active"],
            "q_date": [43511, 43600],
            "prop_date": [np.nan, np.nan],
            "on_date": [np.nan, np.nan],
            "wd_date": [np.nan, np.nan],
            "ia_date": [np.nan, np.nan],
            "county_state_pairs": [np.nan, "Berks, PA"],
            "state": ["PA", "PA"],
            "poi_name": [np.nan, "X"],
            "type_clean": ["Solar", "Wind"],
            "mw1": [100.0, 50.0],
            "mw2": [np.nan, np.nan],
            "mw3": [np.nan, np.nan],
            "region": ["PJM", "PJM"],
            "entity": ["PJM", "PJM"],
            "utility": [np.nan, "AEP"],
            "cluster": ["C1", None],
            "service": ["NRIS", "NRIS"],
            "project_type": ["Generation", "Generation"],
            "q_year": [2019, 2019],
        }
    )
    out = ingest.normalize(raw)
    assert out["locus"].tolist() == ["PJM | nan", "PJM | Berks, PA"]
    assert out["utility"].iloc[0] == "nan"  # track 9 filters on this sentinel
    keys = ingest.assign_cluster_windows(out)
    assert keys.notna().all()
    assert ingest.real_cluster_key(out).iloc[0] == "PJM | C1 | nan"


def test_as_text_matches_the_pandas_2_cast():
    s = pd.Series(["a", np.nan, None, pd.NA], dtype=object)
    assert schema.as_text(s).tolist() == ["a", "nan", "None", "<NA>"]
    assert schema.as_text(pd.Series([1, 2])).tolist() == ["1", "2"]


def test_tenure_is_censored_not_invented(full_frame):
    w = full_frame[full_frame["outcome"] == "withdrawn"]
    assert w["tenure_observed"].mean() < 0.7
    # Censored rows must run to the dataset end, never past it.
    assert (full_frame["tenure_days"] >= 0).all()
    censored = full_frame[~full_frame["tenure_observed"]]
    horizon = (ingest.DATA_END - censored["q_date"]).dt.days
    assert (censored["tenure_days"] <= horizon + 1).all()


def test_cluster_windows_group_by_locus_and_time(full_frame):
    keys = ingest.assign_cluster_windows(full_frame, window_months=12)
    wide = ingest.assign_cluster_windows(full_frame, window_months=24)
    assert keys.nunique() > wide.nunique()
    assert (keys.str.rsplit(" | W", n=1).str[0] == full_frame["locus"]).all()


def test_real_cluster_key_only_where_published(full_frame):
    key = ingest.real_cluster_key(full_frame)
    assert key.notna().sum() == full_frame["cluster"].notna().sum()
    assert 0.2 < key.notna().mean() < 0.4


def test_mature_cohort_rates_reproduce_grid_lab_pjm(full_frame):
    # gatingfactor track 1 reported PJM withdrawal at 68% and completion at 24%.
    # Recomputed here on mature cohorts rather than imported blindly: the
    # numbers land close, and the small gap is a cohort-window difference, not
    # a data disagreement.
    tab = ingest.cohort_outcome_rates(full_frame)
    pjm = tab.loc["PJM"]
    assert 0.65 <= pjm["withdrawn"] <= 0.75
    assert 0.20 <= pjm["completed"] <= 0.30


def test_missing_data_file_gives_an_actionable_error(tmp_path):
    with pytest.raises(FileNotFoundError) as err:
        ingest.load_queue(tmp_path / "nope.xlsx")
    assert "fetch_data" in str(err.value)
