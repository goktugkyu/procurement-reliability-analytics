"""Shared definitions for the Procurement Reliability project.

Every analytical rule lives here as a constant or a small pure function, so
that the fact-table build, the tests and the decision log refer to one
definition. Functions take a case's events already sorted in log order
(event_idx) and an optional `as_of` timestamp: only events at or before
`as_of` are used, which is how historical (as-of) states are reconstructed.
"""
from dataclasses import dataclass, field

import pandas as pd

# --- Observation window -------------------------------------------------
# Last event recorded by the system (vendor-entered document dates excluded).
LOG_END = pd.Timestamp("2019-01-18 13:34", tz="UTC")
FOLLOW_UP_DAYS = (60, 90, 120)       # D5: primary 90, sensitivity 60 / 120
PRIMARY_FOLLOW_UP = 90

# --- Historical planning simulation (D16) --------------------------------
DECISION_DATE = pd.Timestamp("2018-07-01 00:00", tz="UTC")
TRAIN_FOLLOW_UP_DAYS = 90             # training POs need >= 90 days before decision

# --- Retroactive orders (D8) ---------------------------------------------
RETRO_MIN_DAYS = 7                    # vendor invoice dated > 7 days before PO
RETRO_IMPLAUSIBLE_DAYS = 365          # > 1 year before PO: treat date as unreliable

# --- Sample-size rules (D12, D20) ----------------------------------------
MIN_CELL_ITEMS = 30          # vendor x spend-area cell, primary and sensitivity
MIN_CELL_DOCS = 20           # primary
SENS_CELL_DOCS = 10          # sensitivity
MIN_PEER_ITEMS = 100         # leave-one-out peer benchmark
MIN_PEER_DOCS = 40
DOMINANT_SHARE = 0.5         # vendor holds >= 50% of category items -> benchmark warning

# --- Bootstrap (D15) --------------------------------------------------------
N_BOOT = 1000
SEED = 20181231
QUANTILES = (0.50, 0.75, 0.90, 0.95)

# --- Receipt span (D9) ----------------------------------------------------
MULTIDAY_HOURS = 24

# --- Activity names -------------------------------------------------------
PO_CREATE = "Create Purchase Order Item"
GR = "Record Goods Receipt"
CANCEL_GR = "Cancel Goods Receipt"
DELETE = "Delete Purchase Order Item"
REACTIVATE = "Reactivate Purchase Order Item"
VENDOR_INVOICE = "Vendor creates invoice"
RECORD_INVOICE = "Record Invoice Receipt"
CHANGE_PRICE = "Change Price"
CHANGE_QTY = "Change Quantity"


@dataclass
class ReceiptState:
    first_raw: pd.Timestamp = pd.NaT       # first receipt ignoring cancellations
    first_valid: pd.Timestamp = pd.NaT     # first receipt not later cancelled
    last_valid: pd.Timestamp = pd.NaT
    n_receipts: int = 0
    n_cancels: int = 0
    n_valid: int = 0
    n_valid_days: int = 0                  # distinct calendar days (UTC) of valid receipts
    all_cancelled: bool = False            # had receipts, all of them cancelled
    orphan_cancel: bool = False            # a cancellation with no open receipt to reverse
    ambiguous_cancel: bool = False         # a cancellation when >1 open receipts had different times
    valid_times: list = field(default_factory=list)


def receipt_state(activities, timestamps, as_of=None):
    """Match receipt cancellations to receipts (D7).

    Heuristic: a 'Cancel Goods Receipt' reverses the most recent receipt that
    is still open (last in, first out). The log has no document IDs linking a
    cancellation to a receipt, so a match is *ambiguous* when more than one
    receipt with different timestamps is open at that moment; it is flagged.
    """
    st = ReceiptState()
    open_receipts = []
    for act, ts in zip(activities, timestamps):
        if as_of is not None and ts > as_of:
            continue
        if act == GR:
            st.n_receipts += 1
            if pd.isna(st.first_raw):
                st.first_raw = ts
            open_receipts.append(ts)
        elif act == CANCEL_GR:
            st.n_cancels += 1
            if not open_receipts:
                st.orphan_cancel = True
                continue
            if len(set(open_receipts)) > 1:
                st.ambiguous_cancel = True
            open_receipts.pop()
    st.valid_times = sorted(open_receipts)
    st.n_valid = len(open_receipts)
    if open_receipts:
        st.first_valid = st.valid_times[0]
        st.last_valid = st.valid_times[-1]
        st.n_valid_days = len({t.date() for t in open_receipts})
    st.all_cancelled = st.n_receipts > 0 and st.n_valid == 0
    return st


def deletion_state(activities, timestamps, as_of=None):
    """Final deletion status accounting for reactivations (D6).

    The item counts as deleted if its latest delete/reactivate event is a
    deletion. Returns (deleted, n_deletes, n_reactivations).
    """
    deleted, n_del, n_react = False, 0, 0
    for act, ts in zip(activities, timestamps):
        if as_of is not None and ts > as_of:
            continue
        if act == DELETE:
            deleted, n_del = True, n_del + 1
        elif act == REACTIVATE:
            deleted, n_react = False, n_react + 1
    return deleted, n_del, n_react


def receipt_status(has_valid, all_cancelled, deleted, cancel_without_receipt=False):
    """One mutually exclusive status per item; precedence documented in D6/D17.

    received > receipt_cancelled > deleted_no_receipt > cancel_without_receipt > open_no_receipt.
    'cancel_without_receipt' = a receipt cancellation exists but no receipt was ever
    recorded for the item: a recording anomaly, kept apart from genuinely open items.
    """
    if has_valid:
        return "received"
    if all_cancelled:
        return "receipt_cancelled"
    if deleted:
        return "deleted_no_receipt"
    if cancel_without_receipt:
        return "cancel_without_receipt"
    return "open_no_receipt"


def asof_retro(vendor_invoice_dates, invoice_record_times, po_ts, as_of):
    """Point-in-time retroactive flag (D19, revised).

    The log has no invoice IDs, so a vendor invoice date cannot be tied to the
    moment its invoice was recorded. The flag is therefore *exact* only when
    every invoice of the item was recorded by `as_of` and the counts of
    vendor-invoice and invoice-recording events agree: then all vendor dates
    were knowable. Otherwise, if any invoice was recorded by `as_of`, the case
    is *ambiguous* and conservatively NOT flagged (returned flag False).

    Returns (flag, ambiguous).
    """
    known = [t for t in invoice_record_times if t <= as_of]
    if not known or not vendor_invoice_dates:
        return False, False
    complete = len(known) == len(invoice_record_times) == len(vendor_invoice_dates)
    if not complete:
        return False, True
    gap = (po_ts - min(vendor_invoice_dates)).total_seconds() / 86400
    return retro_class(gap) == "retro_candidate", False


def retro_class(gap_days):
    """Classify (PO creation - first vendor invoice date) in days (D8)."""
    if pd.isna(gap_days):
        return "no_vendor_invoice"
    if gap_days > RETRO_IMPLAUSIBLE_DAYS:
        return "implausible_invoice_date"
    if gap_days > RETRO_MIN_DAYS:
        return "retro_candidate"
    return "normal"
