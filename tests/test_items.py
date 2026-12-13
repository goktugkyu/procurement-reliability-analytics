"""Focused tests for the item fact table.

Unit tests use small hand-made event sequences; integration tests check
invariants and known real cases on data/processed/item_facts.csv.gz
(run src/03_build_items.py first).

Usage: python -m pytest -q tests
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import prlib as R  # noqa: E402

T = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731


# ---------- receipt cancellation matching (D7) ---------------------------
def test_single_receipt():
    st = R.receipt_state([R.GR], [T("2018-03-01 10:00")])
    assert st.first_valid == T("2018-03-01 10:00") and st.n_valid == 1 and not st.all_cancelled


def test_cancel_then_rerecord_moves_first_valid_later():
    st = R.receipt_state([R.GR, R.CANCEL_GR, R.GR],
                         [T("2018-02-12 15:13"), T("2018-02-19 08:44"), T("2018-02-19 11:28")])
    assert st.first_raw == T("2018-02-12 15:13")
    assert st.first_valid == T("2018-02-19 11:28")
    assert not st.ambiguous_cancel


def test_all_receipts_cancelled():
    st = R.receipt_state([R.GR, R.CANCEL_GR], [T("2018-01-01"), T("2018-01-02")])
    assert st.all_cancelled and pd.isna(st.first_valid)


def test_cancel_reverses_most_recent_and_flags_ambiguity():
    st = R.receipt_state([R.GR, R.GR, R.CANCEL_GR],
                         [T("2018-01-01"), T("2018-01-10"), T("2018-01-11")])
    assert st.first_valid == T("2018-01-01")      # LIFO keeps the earlier receipt
    assert st.ambiguous_cancel                    # two open receipts with different times


def test_same_minute_receipts_not_ambiguous():
    st = R.receipt_state([R.GR, R.GR, R.CANCEL_GR],
                         [T("2018-01-01 09:00"), T("2018-01-01 09:00"), T("2018-01-05")])
    assert not st.ambiguous_cancel and st.n_valid == 1


def test_orphan_cancel_flagged():
    st = R.receipt_state([R.CANCEL_GR, R.GR], [T("2018-01-01"), T("2018-01-02")])
    assert st.orphan_cancel and st.first_valid == T("2018-01-02")


# ---------- receipt span (D9) ---------------------------------------------
def test_span_and_calendar_days():
    st = R.receipt_state([R.GR, R.GR], [T("2018-01-01 23:00"), T("2018-01-02 01:00")])
    assert (st.last_valid - st.first_valid) == pd.Timedelta(hours=2)
    assert st.n_valid_days == 2                   # two calendar days, but span < 24 h


# ---------- deletion and reactivation (D6) --------------------------------
@pytest.mark.parametrize("seq,expected", [
    ([R.DELETE], True),
    ([R.DELETE, R.REACTIVATE], False),
    ([R.DELETE, R.REACTIVATE, R.DELETE], True),
    ([R.REACTIVATE], False),
])
def test_deletion_state(seq, expected):
    ts = [T("2018-01-01") + pd.Timedelta(days=i) for i in range(len(seq))]
    assert R.deletion_state(seq, ts)[0] is expected


@pytest.mark.parametrize("valid,canc,dele,status", [
    (True, False, True, "received"),
    (False, True, True, "receipt_cancelled"),
    (False, False, True, "deleted_no_receipt"),
    (False, False, False, "open_no_receipt"),
])
def test_status_precedence(valid, canc, dele, status):
    assert R.receipt_status(valid, canc, dele) == status


def test_cancel_without_any_receipt_is_its_own_status():
    st = R.receipt_state([R.CANCEL_GR], [T("2018-01-04 10:55")])
    assert st.orphan_cancel and st.n_receipts == 0
    assert R.receipt_status(False, st.all_cancelled, False, True) == "cancel_without_receipt"
    assert R.receipt_status(False, False, True, True) == "deleted_no_receipt"


# ---------- historical as-of reconstruction (D16) -------------------------
def test_asof_ignores_future_receipt_and_cancel():
    acts = [R.GR, R.CANCEL_GR, R.GR]
    tss = [T("2018-06-20"), T("2018-07-05"), T("2018-07-06")]
    st = R.receipt_state(acts, tss, as_of=R.DECISION_DATE)
    assert st.first_valid == T("2018-06-20")      # the later cancellation is not yet known
    assert R.deletion_state([R.DELETE], [T("2018-07-02")], as_of=R.DECISION_DATE)[0] is False


# ---------- point-in-time retro flag (D19 revised) -------------------------
def test_asof_retro_multiple_invoices_with_future_backdated_one():
    po = T("2018-03-01")
    # invoice 1: dated after PO, recorded before decision; invoice 2: dated 30 days
    # before PO (backdated) but recorded only after the decision date
    vdates = [T("2018-03-10"), T("2018-01-30")]
    recs = [T("2018-03-12"), T("2018-08-01")]
    flag, amb = R.asof_retro(vdates, recs, po, R.DECISION_DATE)
    assert flag is False and amb is True         # future information must not flag it
    flag_end, amb_end = R.asof_retro(vdates, recs, po, R.LOG_END)
    assert flag_end is True and amb_end is False  # by log end both are known


def test_asof_retro_exact_single_invoice():
    po = T("2018-03-01")
    assert R.asof_retro([T("2018-02-01")], [T("2018-03-05")], po, R.DECISION_DATE) == (True, False)
    assert R.asof_retro([T("2018-02-01")], [T("2018-07-05")], po, R.DECISION_DATE) == (False, False)
    assert R.asof_retro([T("2018-02-27")], [T("2018-03-05")], po, R.DECISION_DATE) == (False, False)


def test_asof_retro_count_mismatch_is_ambiguous():
    po = T("2018-03-01")
    assert R.asof_retro([T("2018-02-01"), T("2018-02-02")], [T("2018-03-05")], po, R.DECISION_DATE) == (False, True)


# ---------- retro classification (D8) -------------------------------------
@pytest.mark.parametrize("gap,cls", [(None, "no_vendor_invoice"), (3, "normal"), (7, "normal"),
                                     (8, "retro_candidate"), (365, "retro_candidate"),
                                     (400, "implausible_invoice_date")])
def test_retro_class(gap, cls):
    assert R.retro_class(float("nan") if gap is None else gap) == cls


# ---------- integration: the real fact table -------------------------------
@pytest.fixture(scope="module")
def facts():
    p = ROOT / "data" / "processed" / "item_facts.csv.gz"
    if not p.exists():
        pytest.skip("run src/03_build_items.py first")
    f = pd.read_csv(p, low_memory=False)
    for c in [c for c in f.columns if c.endswith("_ts")]:
        f[c] = pd.to_datetime(f[c], utc=True)
    return f.set_index("case_id")


def test_one_row_per_case(facts):
    assert len(facts) == 251_734 and facts.index.is_unique


def test_timestamps_consistent(facts):
    rec = facts[facts.receipt_status == "received"]
    assert rec.first_valid_receipt_ts.notna().all()
    assert (rec.lead_time_days >= 0).all()
    assert (rec.first_valid_receipt_ts >= rec.first_receipt_raw_ts).all()
    assert (rec.last_valid_receipt_ts >= rec.first_valid_receipt_ts).all()
    assert (facts.po_created_ts <= R.LOG_END).all()


def test_missing_receipts_have_no_lead_time(facts):
    nr = facts[facts.receipt_status != "received"]
    assert nr.lead_time_days.isna().all()


def test_known_cancel_case(facts):
    r = facts.loc["2000000157_00001"]
    assert r.first_valid_receipt_ts == T("2018-02-19 11:28")
    assert r.first_receipt_raw_ts == T("2018-02-12 15:13")


def test_known_split_posting_case(facts):
    r = facts.loc["4507000556_00020"]
    assert r.n_valid_receipts == 2 and r.receipt_span_hours == 0 and not r.multiday_receipt_24h


def test_cohort_eligibility(facts):
    c = facts[facts.in_primary_leadtime_cohort]
    assert (c.item_type == "Standard").all() and (c.followup_days >= 90).all()
    assert (c.receipt_status == "received").all() and not c.retro_candidate.any()


def test_train_cohort_uses_only_past(facts):
    t = facts[facts.in_train_cohort]
    assert (t.po_created_ts <= R.DECISION_DATE - pd.Timedelta(days=90)).all()
    assert (t.asof_first_valid_receipt_ts <= R.DECISION_DATE).all()
    assert not (facts.is_train_candidate & facts.is_test_candidate).any()
