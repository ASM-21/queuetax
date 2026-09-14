"""Tests for the observed-cost seam.

This is the interface a researcher uses to replace the repo's central
limitation, so it is tested as an interface: recovery of a known curve,
informative failure on a bad table, and honest reporting of join quality.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from queuetax.shared import costgen, observed_costs


@pytest.fixture()
def synthetic_costs(full_frame, tmp_path):
    """A cost table generated from a KNOWN curve, so the fit has a right answer."""
    rng = np.random.default_rng(0)
    sample = full_frame.sample(4000, random_state=1)
    truth = {"exponent": 0.82, "scale": 2.5e5, "sigma": 0.9}
    cost = (
        truth["scale"]
        * sample["mw"].to_numpy(float) ** truth["exponent"]
        * np.exp(rng.normal(0, truth["sigma"], len(sample)))
    )
    path = tmp_path / "costs.csv"
    pd.DataFrame(
        {
            "entity": sample["entity"],
            "queue_id": sample["q_id"],
            "network_upgrade_cost": cost,
            "capacity_mw": sample["mw"],
        }
    ).to_csv(path, index=False)
    return path, truth


def test_a_known_curve_is_recovered(full_frame, synthetic_costs):
    """If the fitter cannot recover a curve it was given, nobody should trust
    it on real data."""
    path, truth = synthetic_costs
    costs = observed_costs.load_observed_costs(path)
    params, report = observed_costs.fit_cost_curve(full_frame, costs)
    assert params.exponent == pytest.approx(truth["exponent"], abs=0.02)
    assert params.locus_sigma == pytest.approx(truth["sigma"], abs=0.05)
    assert params.scale_usd == pytest.approx(truth["scale"], rel=0.10)


def test_column_aliases_cover_published_spellings(full_frame, synthetic_costs):
    """The table used here spells its columns the way a published cost file
    does, not the way this repo does."""
    path, _ = synthetic_costs
    raw = pd.read_csv(path)
    assert "network_cost_usd" not in raw.columns
    costs = observed_costs.load_observed_costs(path)
    assert "network_cost_usd" in costs.columns


def test_unrecognized_columns_are_reported_not_dropped_silently(tmp_path, capsys):
    path = tmp_path / "c.csv"
    pd.DataFrame(
        {"entity": ["PJM"], "q_id": ["A1"], "network_cost_usd": [1.0], "mystery": [2]}
    ).to_csv(path, index=False)
    observed_costs.load_observed_costs(path)
    assert "mystery" in capsys.readouterr().out


def test_a_missing_required_column_says_which_aliases_would_work(tmp_path):
    path = tmp_path / "c.csv"
    pd.DataFrame({"entity": ["PJM"], "q_id": ["A1"]}).to_csv(path, index=False)
    with pytest.raises(ValueError) as err:
        observed_costs.load_observed_costs(path)
    message = str(err.value)
    assert "network_cost_usd" in message
    assert "network_upgrade_cost" in message


def test_join_quality_is_reported(full_frame, synthetic_costs):
    """A cost table covering a sliver of the queue still fits. The report is
    what stops that from being invisible."""
    path, _ = synthetic_costs
    costs = observed_costs.load_observed_costs(path)
    _, report = observed_costs.fit_cost_curve(full_frame, costs)
    assert 0 < report["join_rate_of_queue"] < 1
    assert report["join_rate_of_costs"] > 0.9
    assert report["n_matched"] > 0
    assert "matched_mw_share" in report


def test_a_table_that_barely_joins_is_refused(full_frame, tmp_path):
    path = tmp_path / "c.csv"
    pd.DataFrame(
        {"entity": ["NOBODY"] * 5, "q_id": [f"X{i}" for i in range(5)],
         "network_cost_usd": [1e6] * 5}
    ).to_csv(path, index=False)
    costs = observed_costs.load_observed_costs(path)
    with pytest.raises(ValueError) as err:
        observed_costs.fit_cost_curve(full_frame, costs)
    assert "matched" in str(err.value)


def test_the_join_key_includes_the_provider(full_frame, tmp_path):
    """LBNL queue identifiers are not unique across transmission providers, so
    joining on q_id alone would scramble costs between regions."""
    queue = full_frame.head(200)
    path = tmp_path / "c.csv"
    pd.DataFrame(
        {
            "entity": ["WRONG_PROVIDER"] * len(queue),
            "q_id": queue["q_id"],
            "network_cost_usd": [1e6] * len(queue),
        }
    ).to_csv(path, index=False)
    costs = observed_costs.load_observed_costs(path)
    _, report = observed_costs.join_to_queue(queue, costs)[0], observed_costs.join_to_queue(
        queue, costs
    )[1]
    assert report["n_matched"] == 0


def test_fixed_cost_is_carried_over_and_says_so(full_frame, synthetic_costs):
    """A per-project table cannot identify a per-upgrade mobilization cost, and
    the report has to admit that rather than fitting noise."""
    path, _ = synthetic_costs
    costs = observed_costs.load_observed_costs(path)
    params, report = observed_costs.fit_cost_curve(full_frame, costs)
    assert params.fixed_usd == costgen.DEFAULT_PARAMS.fixed_usd
    assert "cannot identify" in report["fixed_usd_not_identified"]


def test_params_round_trip_through_the_environment(tmp_path, monkeypatch):
    """A fitted curve has to be usable by the whole pipeline without editing
    code, or nobody will use it."""
    params = costgen.DEFAULT_PARAMS.with_(exponent=0.83, scale_usd=1.23e5)
    path = observed_costs.write_params(params, tmp_path / "p.json")
    monkeypatch.setenv("QUEUETAX_COST_PARAMS", str(path))
    loaded = observed_costs.params_from_env()
    assert loaded.exponent == 0.83
    assert loaded.scale_usd == 1.23e5


def test_no_environment_variable_means_the_shipped_parameters(monkeypatch):
    monkeypatch.delenv("QUEUETAX_COST_PARAMS", raising=False)
    assert observed_costs.params_from_env() is None


def test_unknown_keys_in_a_params_file_are_ignored(tmp_path, monkeypatch):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"exponent": 0.9, "not_a_parameter": 1}))
    monkeypatch.setenv("QUEUETAX_COST_PARAMS", str(path))
    assert observed_costs.params_from_env().exponent == 0.9
