"""Step 7 - Vendor vs leave-one-out peer comparison with a document-level bootstrap.

For every vendor x spend-area cell with >= 30 items and >= 10 documents
(the sensitivity rule; the primary rule >= 20 documents is a flag):
  * point estimates (item-weighted, type 7) for the vendor and for its
    leave-one-out (LOO) peers = all OTHER vendors in the same spend area,
    small vendors included; the pooled benchmark is item-weighted;
  * 1,000 document-level bootstrap resamples per spend area: purchase
    documents (all their items in that area) are drawn with replacement and
    the SAME resample is used for the vendor and its peers, so the difference
    accounts for uncertainty on both sides. Each document has one vendor, so
    vendor and peer documents never overlap;
  * 95% percentile intervals for the excess median (speed), excess P90
    (planning horizon) and excess spread (variability).

Population: primary lead-time cohort, comparable categories.
Variant 'retro_retained' repeats everything with retroactive candidates kept (D8).

Output: reports/tables/vendor_bootstrap.csv, vendor_bootstrap_retro_retained.csv

Usage: python src/07_vendor_bootstrap.py primary
       python src/07_vendor_bootstrap.py retro_retained
"""
from pathlib import Path

import numpy as np
import pandas as pd

import prlib as R
import prstats as S

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "reports" / "tables"
CHUNK = 250                                   # resamples per batch (memory)


def boot_area(area_df, vendors, seed):
    """Bootstrap one spend area. Returns {vendor: dict of point estimates + resample arrays}."""
    # Exact compression: items of the same document with the same lead time are
    # interchangeable in every quantile, so they become one row with a multiplicity.
    d = (area_df.groupby(["po_document", "vendor_id", "lead_time_days"]).size()
         .rename("mult").reset_index().sort_values("lead_time_days", kind="stable"))
    xs = d.lead_time_days.to_numpy()
    mult = d.mult.to_numpy().astype(np.int32)
    docs, doc_idx = np.unique(d.po_document.to_numpy(), return_inverse=True)
    vend = d.vendor_id.to_numpy()
    rng = np.random.default_rng(seed)
    masks = {v: vend == v for v in vendors}
    out = {v: {"v50": [], "v90": [], "p50": [], "p90": []} for v in vendors}
    for start in range(0, R.N_BOOT, CHUNK):
        b = min(CHUNK, R.N_BOOT - start)
        W = S.resample_doc_counts(len(docs), b, rng)[:, doc_idx] * mult   # b x rows (item weights)
        for v, m in masks.items():
            cw_v = np.cumsum(W[:, m], axis=1, dtype=np.int32)
            cw_p = np.cumsum(W[:, ~m], axis=1, dtype=np.int32)
            o = out[v]
            o["v50"].append(S.q7_sorted_counts(xs[m], cw_v, .5))
            o["v90"].append(S.q7_sorted_counts(xs[m], cw_v, .9))
            o["p50"].append(S.q7_sorted_counts(xs[~m], cw_p, .5))
            o["p90"].append(S.q7_sorted_counts(xs[~m], cw_p, .9))
    return {v: {k: np.concatenate(a) for k, a in o.items()} for v, o in out.items()}


def ci(a):
    a = a[~np.isnan(a)]
    return np.percentile(a, 2.5), np.percentile(a, 97.5)


def run(pop, label):
    pop = pop[pop.comparable_category]
    cells = pop.groupby(["spend_area", "vendor_id"]).agg(
        items=("case_id", "size"), documents=("po_document", "nunique"),
        recorded_value_eur=("item_value_eur", "sum"))
    cells = cells[(cells["items"] >= R.MIN_CELL_ITEMS) & (cells.documents >= R.SENS_CELL_DOCS)]
    areas = sorted(cells.index.get_level_values(0).unique())
    rows = []
    for ai, area in enumerate(areas):
        a = pop[pop.spend_area == area]
        vendors = list(cells.loc[area].index)
        res = boot_area(a, vendors, seed=[R.SEED, ai])
        area_items, area_docs = len(a), a.po_document.nunique()
        for v in vendors:
            m = a.vendor_id == v
            xv, xp = a.lead_time_days[m], a.lead_time_days[~m]
            r = res[v]
            ex_med = r["v50"] - r["p50"]
            ex_hor = r["v90"] - r["p90"]
            ex_var = (r["v90"] - r["v50"]) - (r["p90"] - r["p50"])
            c = cells.loc[(area, v)]
            row = {
                "spend_area": area, "vendor_id": v, "items": int(c["items"]), "documents": int(c.documents),
                "recorded_value_eur": c.recorded_value_eur,
                "peer_items": int((~m).sum()), "peer_documents": a.po_document[~m].nunique(),
                "peer_vendors": a.vendor_id[~m].nunique(), "vendor_share_of_area": m.mean(),
                "v_p50": xv.quantile(.5), "v_p90": xv.quantile(.9),
                "peer_p50": xp.quantile(.5), "peer_p90": xp.quantile(.9),
                "boot_missing": int(np.isnan(ex_hor).sum()),
            }
            row["v_spread"] = row["v_p90"] - row["v_p50"]
            row["peer_spread"] = row["peer_p90"] - row["peer_p50"]
            row["excess_median"] = row["v_p50"] - row["peer_p50"]
            row["excess_horizon"] = row["v_p90"] - row["peer_p90"]
            row["excess_variability"] = row["v_spread"] - row["peer_spread"]
            for name, arr in [("excess_median", ex_med), ("excess_horizon", ex_hor),
                              ("excess_variability", ex_var), ("v_p90", r["v90"])]:
                row[f"{name}_lo"], row[f"{name}_hi"] = ci(arr)
            rows.append(row)
    t = pd.DataFrame(rows)
    t["qualifies_primary"] = (t["items"] >= R.MIN_CELL_ITEMS) & (t.documents >= R.MIN_CELL_DOCS)
    t["benchmark_ok"] = ((t.peer_items >= R.MIN_PEER_ITEMS) & (t.peer_documents >= R.MIN_PEER_DOCS)
                         & (t.vendor_share_of_area < R.DOMINANT_SHARE))
    t["flag_slow"] = t.excess_median_lo > 0
    t["flag_horizon"] = t.excess_horizon_lo > 0
    t["flag_variability"] = t.excess_variability_lo > 0
    t["flag_faster"] = t.excess_median_hi < 0
    # D24: labels describe detected flags only. The absence of a flag is not evidence of
    # consistency or equality, so no label claims "consistent" or "no difference".
    t["profile"] = np.select(
        [t.flag_slow & t.flag_variability, t.flag_slow & ~t.flag_variability,
         ~t.flag_slow & t.flag_variability, t.flag_horizon],
        ["slower; wider spread", "slower; no detected increase in spread",
         "wider spread; not detected slower", "longer horizon only"], default="no detected excess")
    t["variant"] = label
    return t


def main(variant="primary"):
    """variant: 'primary' or 'retro_retained' (run separately; a few minutes each)."""
    f = pd.read_csv(ROOT / "data" / "processed" / "item_facts.csv.gz", low_memory=False)
    if variant == "primary":
        t = run(f[f.in_primary_leadtime_cohort], "primary")
        t.to_csv(TABLES / "vendor_bootstrap.csv", index=False)
    else:   # retroactive candidates kept (D8 sensitivity)
        t = run(f[f.in_primary_followup_cohort & (f.receipt_status == "received")], "retro_retained")
        t.to_csv(TABLES / "vendor_bootstrap_retro_retained.csv", index=False)
    p = t[t.qualifies_primary]
    print(f"cells: {len(t)} (primary {len(p)}); benchmark ok {p.benchmark_ok.sum()}; "
          f"horizon flags {p.flag_horizon.sum()}, variability {p.flag_variability.sum()}, slow {p.flag_slow.sum()}")
    print(p.profile.value_counts().to_string())


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else "primary")
