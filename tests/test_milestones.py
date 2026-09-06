"""Milestone tests.

These numbers replaced two invented parameters, so the guards are about the
measurement being honest: right window, right cohort, and coverage reported
rather than hidden.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from queuetax.shared import milestones


def test_request_to_agreement_is_measured_not_assumed(full_frame):
    out = milestones.request_to_agreement(full_frame)
    assert 700 < out["median_days"] < 900
    assert out["n"] > 1_500
    # Coverage is thin and the module must say so rather than imply otherwise.
    assert out["coverage"] < 0.10
    assert len(out["regions"]) < 9


def test_request_to_operation_is_cohort_specific(full_frame):
    every = milestones.request_to_operation(full_frame)
    cohort = milestones.request_to_operation(full_frame, min_year=2015)
    assert cohort["n"] < every["n"]
    # The pipeline got slower, so a cohort-blind median calibrates the wrong
    # decade. This is why track 3 passes min_year.
    assert cohort["median_days"] > every["median_days"]
    assert 1_000 < cohort["median_days"] < 1_600


def test_implausible_durations_are_dropped():
    df = pd.DataFrame(
        {
            "q_date": pd.to_datetime(["2015-01-01"] * 3),
            # Negative (data error) and 40-year (parse error) durations both
            # have to be dropped, not clipped into the sample.
            "on_date": pd.to_datetime(["2010-01-01", "2018-01-01", "2060-01-01"]),
            "outcome": ["completed"] * 3,
            "q_year": [2015] * 3,
        }
    )
    out = milestones.request_to_operation(df)
    assert out["n"] == 1


def test_scoping_window_brackets_the_default_scope_day(full_frame):
    """Track 2's scoping milestone must sit inside the observed window."""
    from queuetax.tracks.track2_cascade import CascadeConfig

    window = milestones.summary(full_frame)["scoping_window_days"]
    assert window[0] <= CascadeConfig().scope_day <= window[1]


def test_summary_carries_every_anchor(full_frame):
    out = milestones.summary(full_frame)
    for key in ("request_to_agreement", "request_to_operation_all",
                "request_to_operation_cohort", "scoping_window_days"):
        assert key in out
