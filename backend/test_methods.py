"""Run with:  pytest -v   (checks that each method finds the true effect we built into the data)"""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import causal_methods
import stats_methods
from generate_data import AB_LIFT, LOYALTY_EFFECT, make_data
from main import app

df = make_data()


def test_sample_size():
    assert 11_000 < stats_methods.sample_size(0.12, 0.10)["numbers"]["users_per_group"] < 13_000


def test_ab_tests_detect_lift():
    r = stats_methods.chi_square(df)
    assert r["numbers"]["p_value"] < 0.05
    assert abs(r["numbers"]["relative_lift"] - AB_LIFT) < 0.06
    assert stats_methods.ttest(df)["numbers"]["p_value"] < 0.05


def test_multiple_testing_keeps_only_real_effects():
    rows = stats_methods.multiple_testing(df)["numbers"]["table"]
    significant = {r["metric"] for r in rows if r["bh_p"] < 0.05}
    assert significant == {"converted", "revenue"}


def test_sequential_stops_early():
    assert stats_methods.sequential(df)["numbers"]["stop_day"] is not None


def test_bayesian():
    assert stats_methods.bayesian(df, draws=300)["numbers"]["prob_B_better"] > 0.95


def test_matching_removes_confounding():
    n = causal_methods.propensity_matching(df)["numbers"]
    assert abs(n["naive_difference"] - LOYALTY_EFFECT) > 15
    assert n["psm_effect"] == pytest.approx(LOYALTY_EFFECT, abs=10)
    assert n["dml_effect"] == pytest.approx(LOYALTY_EFFECT, abs=10)


def test_policy_methods_find_positive_effect():
    assert causal_methods.difference_in_differences(df)["numbers"]["effect"] > 0.01
    assert causal_methods.synthetic_control(df)["numbers"]["effect"] > 0.01


def test_api():
    client = TestClient(app)
    assert client.get("/analyze/ttest").status_code == 400   # no data yet
    csv = df.to_csv(index=False).encode()
    assert client.post("/upload", files={"file": ("shop_data.csv", csv)}).status_code == 200
    assert "conclusion" in client.get("/analyze/chi_square").json()
    assert client.post("/power", json={"baseline": 0.1, "mde": 0.1}).status_code == 200
