"""Tests for the Power BI export (src/11_powerbi_export.py).

Unit tests use small synthetic frames; integration tests check the exported
files in data/powerbi/ (run src/11_powerbi_export.py first; they skip otherwise).

Usage: python -m pytest -q tests
"""
import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
ex = importlib.import_module("11_powerbi_export")
OUT = ROOT / "data" / "powerbi"


def test_dim_date_covers_every_fact_date_once():
    d = ex.build_dim_date(["2018-01-30", "2018-03-02", "2018-02-10"])
    assert d.Date.iloc[0] == "2018-01-30" and d.Date.iloc[-1] == "2018-03-02"
    assert d.Date.is_unique and len(d) == 32
    assert set(d.YearMonth) == {"2018-01", "2018-02", "2018-03"}


def test_checks_detect_duplicates_orphans_and_mismatch():
    c = ex.Checks()
    c.unique(pd.DataFrame({"k": [1, 1, 2]}), ["k"], "T")
    c.fk(pd.DataFrame({"a": ["x", "y"]}), "a", pd.DataFrame({"a": ["x"]}), "a", "T->D")
    c.close("values", [1.0, 2.0], [1.0, 2.1])
    c.equal("count", 3, 3)
    assert [r["passed"] for r in c.rows] == [False, False, False, True]


def test_close_fails_on_mismatched_missing_values():
    nan = float("nan")
    c = ex.Checks()
    c.close("missing on one side", [1.0, nan], [1.0, 2.0])
    c.close("missing on the other side", [1.0, 2.0], [nan, 2.0])
    c.close("missing in the same position", [1.0, nan], [1.0, nan])
    c.close("all missing on one side", [nan, nan], [1.0, 2.0])
    c.close("different lengths", [1.0], [1.0, 2.0])
    assert [r["passed"] for r in c.rows] == [False, False, True, False, False]


def test_holdout_policy_grain_and_labels():
    base = pd.DataFrame({
        "population": ["common", "all evaluable"], "policy": ["category P90", "vendor-else-category P95"],
        **{c: [1, 1] for c in ["items", "within", "beyond", "no_receipt_late", "insufficient",
                                "deleted_ambiguous"]},
        **{c: [0.9, 0.8] for c in ["coverage_received_only", "coverage_evaluable", "mean_horizon_days",
                                    "mean_early_dev_days", "mean_late_dev_days", "share_late_over_7d",
                                    "unresolved_late_lower_bound_mean"]}})
    h = ex.build_holdout_policy(base, base)
    assert len(h) == 4 and h.PolicyRowKey.is_unique
    assert set(h.PolicyFamily) == {"Category", "Vendor-else-category"}
    assert set(h.Percentile) == {"P90", "P95"} and set(h.PercentileValue) == {0.9, 0.95}
    assert set(h.TestRetroRule) == {"Retro excluded (primary)", "Retro retained (sensitivity)"}


def test_holdout_horizon_is_long_format():
    hz = pd.DataFrame({"spend_area": ["A"], "P50": [1.0], "P75": [2.0], "P90": [3.0], "P95": [4.0],
                       "train_items": [40], "train_documents": [25]})
    h = ex.build_holdout_horizon(hz)
    assert list(h.Percentile) == ["P50", "P75", "P90", "P95"] and list(h.HorizonDays) == [1, 2, 3, 4]


# ---------- integration: exported files ----------------------------------
@pytest.fixture(scope="module")
def exported():
    if not (OUT / "_manifest.json").exists():
        pytest.skip("run src/11_powerbi_export.py first")
    m = json.loads((OUT / "_manifest.json").read_text(encoding="utf-8"))
    return m, {n: pd.read_csv(OUT / f"{n}.csv", low_memory=False) for n in m}


def test_manifest_matches_files(exported):
    m, t = exported
    for name, meta in m.items():
        assert len(t[name]) == meta["rows"] and list(t[name].columns) == meta["columns"]


def test_export_check_log_all_passed():
    p = ROOT / "reports" / "tables" / "powerbi_export_checks.csv"
    if not p.exists():
        pytest.skip("run src/11_powerbi_export.py first")
    c = pd.read_csv(p)
    assert len(c) >= 40 and c.passed.all()


def test_population_counts(exported):
    _, t = exported
    fi = t["FactItem"]
    assert len(fi) == 220_186
    assert int(fi.InFollowUpCohort.sum()) == 182_524 and int(fi.InLeadTimeCohort.sum()) == 171_983
    assert int((fi.InLeadTimeCohort & fi.IsComparable).sum()) == 170_306
    vc = t["VendorCell"]
    assert len(vc) == 460 and int((vc.QualifiesPrimary & vc.BenchmarkOK).sum()) == 417
    ok = vc[vc.QualifiesPrimary & vc.BenchmarkOK]
    assert (int(ok.FlagSlower.sum()), int(ok.FlagFaster.sum()), int(ok.FlagHorizon.sum()),
            int(ok.FlagWiderSpread.sum())) == (184, 129, 86, 16)


def test_booleans_and_dates_parse_cleanly(exported):
    _, t = exported
    fi = t["FactItem"]
    for c in ["InFollowUpCohort", "InLeadTimeCohort", "IsComparable", "RetroCandidate"]:
        assert fi[c].dtype == bool                      # written as True/False, no blanks
    assert pd.to_datetime(fi.POCreatedDate, format="%Y-%m-%d").notna().all()


def test_holdout_primary_rows_match_source(exported):
    _, t = exported
    h = t["HoldoutPolicy"]
    r = h[(h.Population == "Common population") & (h.TestRetroRule == "Retro excluded (primary)")
          & (h.PolicyFamily == "Category") & (h.Percentile == "P90")].iloc[0]
    src = pd.read_csv(ROOT / "reports" / "tables" / "holdout_policy_eval.csv")
    s = src[(src.population == "common") & (src.policy == "category P90")].iloc[0]
    assert r.Items == s["items"] and np.isclose(r.CoverageReceivedOnly, s.coverage_received_only)
    assert np.isclose(r.CoverageEvaluable, s.coverage_evaluable)
