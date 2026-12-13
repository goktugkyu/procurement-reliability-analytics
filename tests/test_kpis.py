"""Tests for estimators, bootstrap mechanics, holdout outcomes and SQL/Python agreement.

Usage: python -m pytest -q tests
"""
import importlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import prlib as R  # noqa: E402
import prstats as S  # noqa: E402

boot = importlib.import_module("07_vendor_bootstrap")
hold = importlib.import_module("08_holdout")


def test_integer_weighted_q7_equals_replicated_sample():
    rng = np.random.default_rng(0)
    x = np.sort(rng.exponential(10, 80))
    for _ in range(100):
        w = rng.integers(0, 4, len(x))
        if w.sum() == 0:
            continue
        for p in (.5, .75, .9, .95):
            assert S.q7_sorted_counts(x, np.cumsum(w)[None, :], p)[0] == pytest.approx(np.quantile(np.repeat(x, w), p))


def test_unit_weights_match_pandas_quantile():
    x = np.sort(np.random.default_rng(1).gamma(2, 5, 333))
    cw = np.arange(1, len(x) + 1)[None, :]
    assert S.q7_sorted_counts(x, cw, .9)[0] == pytest.approx(pd.Series(x).quantile(.9))


def test_inverse_cdf_weighted_quantile():
    x = np.array([1., 2., 3., 4.])
    assert S.wq_inverse_cdf(x, np.ones(4), .5) == np.quantile(x, .5, method="inverted_cdf")
    # one heavy document of three items at 1.0 vs three single-item documents
    vals = np.array([1., 1., 1., 5., 6., 7.])
    docs = np.array(["A", "A", "A", "B", "C", "D"])
    w = S.doc_weights(docs)
    assert w.sum() == pytest.approx(4)                    # one unit per document
    assert S.wq_inverse_cdf(vals, np.ones(6), .5) == 1.0  # item-weighted median
    assert S.wq_inverse_cdf(vals, w, .5) == 5.0           # document-weighted median


def test_resample_counts_reproducible_and_complete():
    a = S.resample_doc_counts(50, 10, np.random.default_rng(R.SEED))
    b = S.resample_doc_counts(50, 10, np.random.default_rng(R.SEED))
    assert (a == b).all() and (a.sum(axis=1) == 50).all()


def _toy_area():
    rows = []
    for d in range(40):                          # vendor V: 40 documents, 2 items each, lead time 50
        rows += [{"case_id": f"v{d}_{i}", "po_document": f"V{d}", "vendor_id": "V", "lead_time_days": 50.0}
                 for i in range(2)]
    for d in range(60):                          # peers: 60 documents, lead times 1..60
        rows.append({"case_id": f"p{d}", "po_document": f"P{d}", "vendor_id": f"P{d % 3}",
                     "lead_time_days": float(d + 1)})
    return pd.DataFrame(rows)


def test_leave_one_out_peer_excludes_vendor_and_shares_resample():
    a = _toy_area()
    old = R.N_BOOT
    R.N_BOOT = 200
    try:
        r = boot.boot_area(a, ["V"], seed=[1, 2])["V"]
    finally:
        R.N_BOOT = old
    assert np.allclose(r["v90"], 50.0) and np.allclose(r["v50"], 50.0)
    assert np.nanmax(r["p90"]) <= 60.0           # vendor's 50-day items never enter the peer set
    assert len(r["p90"]) == 200


def test_compressed_rows_reproduce_item_weighted_estimate():
    a = _toy_area()
    d = a.groupby(["po_document", "vendor_id", "lead_time_days"]).size().rename("mult").reset_index()
    d = d.sort_values("lead_time_days")
    cw = np.cumsum(d.mult.values)[None, :]
    assert S.q7_sorted_counts(d.lead_time_days.values, cw, .9)[0] == pytest.approx(a.lead_time_days.quantile(.9))


@pytest.mark.parametrize("status,lt,fu,h,expected", [
    ("received", 10.0, 200.0, 12.0, "within"),
    ("received", 12.0, 200.0, 12.0, "within"),
    ("received", 15.0, 20.0, 12.0, "beyond"),
    ("open_no_receipt", np.nan, 30.0, 12.0, "no_receipt_late"),
    ("open_no_receipt", np.nan, 5.0, 12.0, "insufficient"),
    ("deleted_no_receipt", np.nan, 300.0, 12.0, "deleted_ambiguous"),
    ("cancel_without_receipt", np.nan, 300.0, 12.0, "deleted_ambiguous"),
    ("receipt_cancelled", np.nan, 300.0, 12.0, "deleted_ambiguous"),
])
def test_holdout_outcome_classification(status, lt, fu, h, expected):
    out = hold.outcome(np.array([status]), np.array([lt]), np.array([fu]), np.array([h]))
    assert out[0] == expected


def test_sql_and_python_kpis_agree():
    p, s = ROOT / "reports/tables/category_kpis.csv", ROOT / "reports/tables/sql_kpi_category.csv"
    if not (p.exists() and s.exists()):
        pytest.skip("run src/05_sql_kpis.py and src/06_kpis.py first")
    py, sql = pd.read_csv(p), pd.read_csv(s)
    m = py.merge(sql, on="spend_area", suffixes=("_py", "_sql"))
    assert len(m) == len(sql)
    for c in ["p50", "p75", "p90", "p95", "planning_spread", "received_rate", "open_rate"]:
        assert np.allclose(m[f"{c}_py"], m[f"{c}_sql"], atol=1e-9)


def test_training_uses_asof_lead_times_only():
    p = ROOT / "data" / "processed" / "item_facts.csv.gz"
    if not p.exists():
        pytest.skip("run src/03_build_items.py first")
    f = pd.read_csv(p, low_memory=False, usecols=["in_train_cohort", "asof_first_valid_receipt_ts"])
    t = f[f.in_train_cohort]
    assert (pd.to_datetime(t.asof_first_valid_receipt_ts, utc=True) <= R.DECISION_DATE).all()
