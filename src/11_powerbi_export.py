"""Step 11 - Export the Power BI tables and validate them.

Input : data/processed/item_facts.csv.gz and the committed result tables in reports/tables/
Output: data/powerbi/*.csv            (git-ignored; Power BI reads only these files)
        data/powerbi/_manifest.json   (row counts and SHA-256 per file)
        reports/tables/powerbi_export_checks.csv (committed evidence of the checks)

Nothing is recomputed statistically here: descriptive columns come from the fact
table, statistical results are copied from the validated tables. The checks
cover table grains, unique dimension keys, relationship integrity, missing-value
rules and population counts, and they re-derive the category percentiles and
vendor-cell P90s from the exported item rows (type 7, = DAX PERCENTILE.INC).
The script stops with an error if any check fails.

Usage: python src/11_powerbi_export.py
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "reports" / "tables"
OUT = ROOT / "data" / "powerbi"
CHECKS = TABLES / "powerbi_export_checks.csv"
PCTS = {"P50": 0.50, "P75": 0.75, "P90": 0.90, "P95": 0.95}


# --------------------------------------------------------------------- builders
def build_fact_item(f):
    """FactItem: one row per Standard purchase-order item (decision approved for the report)."""
    s = f[f.is_standard]
    return pd.DataFrame({
        "ItemKey": s.case_id,
        "PODocument": s.po_document.astype(str),
        "VendorID": s.vendor_id,
        "SpendArea": s.spend_area,
        "SubSpendArea": s.sub_spend_area,
        "POCreatedDate": pd.to_datetime(s.po_created_ts, utc=True).dt.strftime("%Y-%m-%d"),
        "LeadTimeDays": s.lead_time_days,                     # blank unless a valid receipt exists
        "ReceiptStatus": s.receipt_status,
        "InFollowUpCohort": s.in_primary_followup_cohort,
        "InLeadTimeCohort": s.in_primary_leadtime_cohort,
        "IsComparable": s.comparable_category,
        "RetroCandidate": s.retro_candidate,
        "MultiDayReceiptPosting": s.multiday_receipt_24h,
        "PriceChangeBeforeReceipt": s.n_price_changes_before_receipt > 0,
        "QtyChangeBeforeReceipt": s.n_qty_changes_before_receipt > 0,
        "RecordedValueEUR": s.item_value_eur,
    }).reset_index(drop=True)


def build_dim_date(dates):
    d = pd.to_datetime(pd.Series(dates))
    cal = pd.DataFrame({"Date": pd.date_range(d.min(), d.max(), freq="D")})
    cal["Year"] = cal.Date.dt.year
    cal["MonthNumber"] = cal.Date.dt.month
    cal["YearMonth"] = cal.Date.dt.strftime("%Y-%m")
    cal["YearMonthSort"] = cal.Year * 100 + cal.MonthNumber
    cal["MonthStart"] = cal.Date.dt.to_period("M").dt.start_time
    for c in ["Date", "MonthStart"]:
        cal[c] = cal[c].dt.strftime("%Y-%m-%d")
    return cal


def build_vendor_cell(boot, cand):
    rank_cols = {"rank_horizon_x_items": "GlobalRankHorizonXItems", "rank_value_days": "GlobalRankValueDays",
                 "rank_horizon": "GlobalRankExcessHorizon", "rank_variability": "GlobalRankExcessSpread"}
    extra = ["score_horizon_x_items", "score_value_days", "sub_spend_area", "excess_horizon_sub",
             "excess_horizon_sub_lo", "excess_horizon_sub_hi", "subspend_status",
             "excess_horizon_item", "excess_horizon_doc", "doc_weight_status"] + list(rank_cols)
    k = ["spend_area", "vendor_id"]
    v = boot.merge(cand[k + extra], on=k, how="left")
    v["IsCandidate"] = v.qualifies_primary & v.benchmark_ok & v.flag_horizon
    out = pd.DataFrame({
        "CellKey": v.spend_area + " | " + v.vendor_id,
        "SpendArea": v.spend_area, "VendorID": v.vendor_id,
        "Items": v["items"], "Documents": v.documents, "RecordedValueEUR": v.recorded_value_eur,
        "PeerItems": v.peer_items, "PeerDocuments": v.peer_documents, "PeerVendors": v.peer_vendors,
        "VendorShareOfArea": v.vendor_share_of_area,
        "VendorP50": v.v_p50, "VendorP90": v.v_p90, "VendorSpread": v.v_spread,
        "PeerP50": v.peer_p50, "PeerP90": v.peer_p90, "PeerSpread": v.peer_spread,
        "ExcessMedian": v.excess_median, "ExcessMedianLo": v.excess_median_lo, "ExcessMedianHi": v.excess_median_hi,
        "ExcessHorizon": v.excess_horizon, "ExcessHorizonLo": v.excess_horizon_lo,
        "ExcessHorizonHi": v.excess_horizon_hi,
        "ExcessSpread": v.excess_variability, "ExcessSpreadLo": v.excess_variability_lo,
        "ExcessSpreadHi": v.excess_variability_hi,
        "FlagSlower": v.flag_slow, "FlagFaster": v.flag_faster, "FlagHorizon": v.flag_horizon,
        "FlagWiderSpread": v.flag_variability, "Profile": v.profile,
        "QualifiesPrimary": v.qualifies_primary, "BenchmarkOK": v.benchmark_ok, "IsCandidate": v.IsCandidate,
        "ScoreHorizonXItems": v.score_horizon_x_items, "ScoreValueDays": v.score_value_days,
        **{new: v[old].astype("Int64") for old, new in rank_cols.items()},
        "SubSpendArea": v.sub_spend_area, "SubSpendExcessHorizon": v.excess_horizon_sub,
        "SubSpendExcessHorizonLo": v.excess_horizon_sub_lo, "SubSpendExcessHorizonHi": v.excess_horizon_sub_hi,
        "SubSpendStatus": v.subspend_status,
        "ExcessHorizonItemInvCDF": v.excess_horizon_item, "ExcessHorizonDocWeighted": v.excess_horizon_doc,
        "DocWeightStatus": v.doc_weight_status,
    })
    return out


def build_holdout_policy(primary, retained):
    parts = []
    for df, rule in [(primary, "Retro excluded (primary)"), (retained, "Retro retained (sensitivity)")]:
        d = df.copy()
        d["TestRetroRule"] = rule
        parts.append(d)
    h = pd.concat(parts, ignore_index=True)
    fam = h.policy.str.rsplit(" ", n=1)
    out = pd.DataFrame({
        "Population": h.population.map({"common": "Common population", "all evaluable": "All evaluable"}),
        "TestRetroRule": h.TestRetroRule,
        "PolicyFamily": fam.str[0].map({"category": "Category", "vendor-else-category": "Vendor-else-category"}),
        "Percentile": fam.str[1],
        "Items": h["items"], "Within": h.within, "Beyond": h.beyond, "NoReceiptLate": h.no_receipt_late,
        "Insufficient": h.insufficient, "DeletedAmbiguous": h.deleted_ambiguous,
        "CoverageReceivedOnly": h.coverage_received_only, "CoverageEvaluable": h.coverage_evaluable,
        "MeanHorizonDays": h.mean_horizon_days, "MeanEarlyDevDays": h.mean_early_dev_days,
        "MeanLateDevDays": h.mean_late_dev_days, "ShareLateOver7d": h.share_late_over_7d,
        "UnresolvedLateLowerBoundDays": h.unresolved_late_lower_bound_mean,
    })
    out["PercentileValue"] = out.Percentile.map(PCTS)
    # slicer sort orders: the primary analysis comes first, so a single-select slicer defaults to it
    out["PopulationOrder"] = out.Population.map({"Common population": 1, "All evaluable": 2})
    out["TestRetroRuleOrder"] = out.TestRetroRule.map({"Retro excluded (primary)": 1,
                                                       "Retro retained (sensitivity)": 2})
    out.insert(0, "PolicyRowKey", out.Population + " | " + out.TestRetroRule + " | " + out.PolicyFamily
               + " | " + out.Percentile)
    return out


def build_holdout_category(cat):
    return pd.DataFrame({
        "SpendArea": cat.spend_area, "TestLines": cat["items"], "Within": cat.within, "Beyond": cat.beyond,
        "NoReceiptLate": cat.no_receipt_late, "Insufficient": cat.insufficient,
        "DeletedAmbiguous": cat.deleted_ambiguous,
        "CoverageReceivedOnly": cat.coverage_received_only, "CoverageEvaluable": cat.coverage_evaluable,
        "TrainP90Days": cat.train_P90, "TrainItems": cat.train_items,
    })


def build_holdout_horizon(hz):
    long = hz.melt(id_vars=["spend_area", "train_items", "train_documents"], value_vars=list(PCTS),
                   var_name="Percentile", value_name="HorizonDays")
    return pd.DataFrame({"SpendArea": long.spend_area, "Percentile": long.Percentile,
                         "HorizonDays": long.HorizonDays, "TrainItems": long.train_items,
                         "TrainDocuments": long.train_documents})


def build_funnel(f):
    steps = [
        ("All items in the event log", len(f)),
        ("Standard items", int(f.is_standard.sum())),
        ("… with ≥ 90 days follow-up", int(f.in_primary_followup_cohort.sum())),
        ("… with a valid recorded receipt",
         int((f.in_primary_followup_cohort & (f.receipt_status == "received")).sum())),
        ("… not a retroactive candidate (primary lead-time cohort)", int(f.in_primary_leadtime_cohort.sum())),
        ("… in a classified spend area (vendor comparisons)",
         int((f.in_primary_leadtime_cohort & f.comparable_category).sum())),
    ]
    return pd.DataFrame({"StepOrder": range(1, len(steps) + 1), "Step": [s for s, _ in steps],
                         "Items": [n for _, n in steps]})


RANKING_METHODS = pd.DataFrame({
    "RankingKey": ["horizon_x_items", "value_days", "horizon", "spread"],
    "RankingMethod": ["Excess horizon × items (default)", "Value-days (economic)", "Excess horizon (days)",
                      "Excess spread (days)"],
    "Description": [
        "Excess P90 (days, floored at 0) × lead-time items: extra buffer across many order lines.",
        "Excess P90 (days, floored at 0) × recorded value (EUR): a prioritisation weight, not a loss.",
        "Vendor P90 − peer P90 in days.",
        "Vendor (P90 − P50) − peer (P90 − P50) in days.",
    ],
    "SortOrder": [1, 2, 3, 4],
})


def build_ref_category(k):
    return pd.DataFrame({
        "SpendArea": k.spend_area, "LeadTimeItems": k.lt_items, "LeadTimePOs": k.lt_documents,
        "P50": k.p50, "P75": k.p75, "P90": k.p90, "P95": k.p95, "PlanningSpread": k.planning_spread,
        "FollowUpItems": k.fu_items, "ReceivedRate": k.received_rate, "DeletedRate": k.deleted_rate,
        "OpenRate": k.open_rate, "MultiDayRate": k.multiday_rate, "RecordedValueEUR": k.recorded_value_eur,
    })


def build_dim_spend_area(fact, others, cat_kpis):
    areas = sorted(set(fact.SpendArea).union(*[set(o.SpendArea) for o in others]))
    order = cat_kpis.set_index("spend_area").lt_items.reindex(areas).fillna(0)
    d = pd.DataFrame({"SpendArea": areas})
    d["IsComparable"] = d.SpendArea != "Unclassified"
    d["LeadTimeItemsAllPeriods"] = order.values.astype(int)       # for default sort only
    d["SortOrder"] = d.LeadTimeItemsAllPeriods.rank(ascending=False, method="first").astype(int)
    return d


# ----------------------------------------------------------------------- checks
class Checks:
    def __init__(self):
        self.rows = []

    def add(self, name, ok, detail=""):
        self.rows.append({"check": name, "passed": bool(ok), "detail": str(detail)})

    def unique(self, df, cols, label):
        dup = int(df.duplicated(cols).sum())
        self.add(f"{label}: grain {cols} unique", dup == 0, f"{len(df):,} rows, {dup} duplicates")

    def no_nulls(self, df, cols, label):
        n = int(df[cols].isna().sum().sum())
        self.add(f"{label}: no missing values in {cols}", n == 0, f"{n} missing")

    def fk(self, child, col, parent, pcol, label):
        missing = set(child[col].dropna()) - set(parent[pcol])
        self.add(f"{label}: every {col} exists in dimension", not missing, f"{len(missing)} orphan keys")

    def equal(self, name, a, b):
        self.add(name, a == b, f"{a} vs {b}")

    def close(self, name, a, b, tol=1e-9):
        """Numerical agreement. Missing values must sit in the same positions: a value
        missing on one side only is a failure, not something to skip."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        if a.shape != b.shape:
            self.add(name, False, f"shape {a.shape} vs {b.shape}")
            return
        na, nb = np.isnan(a), np.isnan(b)
        nan_mismatch = int((na != nb).sum())
        both = ~na & ~nb
        diff = float(np.abs(a[both] - b[both]).max()) if both.any() else 0.0
        self.add(name, nan_mismatch == 0 and diff <= tol,
                 f"max abs difference {diff:.2e}; {nan_mismatch} missing-value position mismatches; "
                 f"{int((na & nb).sum())} missing on both sides")


def q7(x, p):
    return float(np.quantile(np.asarray(x, float), p))


def validate(t, f, k):
    """t: dict of exported tables; f: fact table; k: category_kpis (validated Python/SQL reference)."""
    c = Checks()
    fi, ds, dv, dd, vc = t["FactItem"], t["DimSpendArea"], t["DimVendor"], t["DimDate"], t["VendorCell"]
    # grains and keys
    c.unique(fi, ["ItemKey"], "FactItem")
    c.unique(ds, ["SpendArea"], "DimSpendArea")
    c.unique(dv, ["VendorID"], "DimVendor")
    c.unique(dd, ["Date"], "DimDate")
    c.unique(vc, ["CellKey"], "VendorCell")
    c.unique(vc, ["SpendArea", "VendorID"], "VendorCell")
    c.unique(t["HoldoutPolicy"], ["Population", "TestRetroRule", "PolicyFamily", "Percentile"], "HoldoutPolicy")
    c.unique(t["HoldoutCategoryP90"], ["SpendArea"], "HoldoutCategoryP90")
    c.unique(t["HoldoutHorizon"], ["SpendArea", "Percentile"], "HoldoutHorizon")
    c.unique(t["RefCategoryKPI"], ["SpendArea"], "RefCategoryKPI")
    c.unique(t["RankingMethod"], ["RankingKey"], "RankingMethod")
    for name, cols in [("FactItem", ["ItemKey", "PODocument", "VendorID", "SpendArea", "SubSpendArea",
                                     "POCreatedDate", "ReceiptStatus", "RecordedValueEUR"]),
                       ("DimSpendArea", ["SpendArea"]), ("DimVendor", ["VendorID"]), ("DimDate", ["Date"]),
                       ("VendorCell", ["CellKey", "SpendArea", "VendorID", "ExcessHorizon", "Profile"])]:
        c.no_nulls(t[name], cols, name)
    # relationships (many-to-one, every child key present in the dimension)
    for child, col, parent, pcol in [("FactItem", "SpendArea", "DimSpendArea", "SpendArea"),
                                     ("FactItem", "VendorID", "DimVendor", "VendorID"),
                                     ("FactItem", "POCreatedDate", "DimDate", "Date"),
                                     ("VendorCell", "SpendArea", "DimSpendArea", "SpendArea"),
                                     ("VendorCell", "VendorID", "DimVendor", "VendorID"),
                                     ("HoldoutCategoryP90", "SpendArea", "DimSpendArea", "SpendArea"),
                                     ("HoldoutHorizon", "SpendArea", "DimSpendArea", "SpendArea"),
                                     ("RefCategoryKPI", "SpendArea", "DimSpendArea", "SpendArea")]:
        c.fk(t[child], col, t[parent], pcol, f"{child} -> {parent}")
    # missing-value rule: lead time present exactly for received items
    rec = fi.ReceiptStatus == "received"
    c.equal("FactItem: LeadTimeDays present iff received", int((fi.LeadTimeDays.notna() != rec).sum()), 0)
    c.equal("FactItem: no lead time missing in lead-time cohort",
            int(fi.loc[fi.InLeadTimeCohort, "LeadTimeDays"].isna().sum()), 0)
    # population counts against the fact table and the validated KPI tables
    c.equal("FactItem rows = Standard items", len(fi), int(f.is_standard.sum()))
    c.equal("Lead-time cohort = sum of category lead-time items", int(fi.InLeadTimeCohort.sum()),
            int(k.lt_items.sum()))
    c.equal("Follow-up cohort = sum of category follow-up items", int(fi.InFollowUpCohort.sum()),
            int(k.fu_items.sum()))
    c.equal("Lead-time cohort is a subset of follow-up cohort",
            int((fi.InLeadTimeCohort & ~fi.InFollowUpCohort).sum()), 0)
    funnel = t["CohortFunnel"]
    c.equal("Funnel is non-increasing", bool((funnel.Items.diff().dropna() <= 0).all()), True)
    c.equal("Funnel lead-time step = FactItem lead-time cohort", int(funnel.Items.iloc[4]),
            int(fi.InLeadTimeCohort.sum()))
    c.equal("VendorCell rows (>= 30 items, >= 10 POs)", len(vc), 460)
    c.equal("VendorCell primary cells", int(vc.QualifiesPrimary.sum()), 419)
    c.equal("VendorCell benchmark-adequate primary cells", int((vc.QualifiesPrimary & vc.BenchmarkOK).sum()), 417)
    c.equal("VendorCell candidates", int(vc.IsCandidate.sum()), 86)
    for rc in ["GlobalRankHorizonXItems", "GlobalRankValueDays", "GlobalRankExcessHorizon",
               "GlobalRankExcessSpread"]:
        cand_ranks = vc.loc[vc.IsCandidate, rc]
        ok = cand_ranks.notna().all() and vc.loc[~vc.IsCandidate, rc].isna().all() and cand_ranks.min() == 1
        c.add(f"VendorCell: {rc} set for candidates only, starting at 1", ok,
              f"range {cand_ranks.min()}-{cand_ranks.max()}")
    c.equal("VendorCell: every candidate has both robustness statuses",
            int(vc.loc[vc.IsCandidate, ["SubSpendStatus", "DocWeightStatus"]].isna().sum().sum()), 0)
    c.equal("HoldoutPolicy rows (2 populations x 2 retro rules x 2 families x 4 percentiles)",
            len(t["HoldoutPolicy"]), 32)
    # descriptive re-derivation from exported rows (what DAX will compute)
    lt = fi[fi.InLeadTimeCohort]
    ref = t["RefCategoryKPI"].set_index("SpendArea")
    for name, p in PCTS.items():
        mine = lt.groupby("SpendArea").LeadTimeDays.apply(lambda x: q7(x, p)).reindex(ref.index)
        c.close(f"Category {name} from exported rows = validated KPI table", mine, ref[name])
    fu = fi[fi.InFollowUpCohort]
    rr = fu.groupby("SpendArea").ReceiptStatus.apply(lambda s: (s == "received").mean()).reindex(ref.index)
    c.close("Category received rate from exported rows = validated KPI table", rr, ref.ReceivedRate)
    ltc = lt[lt.IsComparable]
    p90 = ltc.groupby(["SpendArea", "VendorID"]).LeadTimeDays.apply(lambda x: q7(x, .9))
    vp = vc.set_index(["SpendArea", "VendorID"]).VendorP90
    c.close("Vendor-cell P90 from exported rows = bootstrap table point estimate", p90.reindex(vp.index), vp)
    return pd.DataFrame(c.rows)


# ------------------------------------------------------------------------- main
def write(t):
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, df in t.items():
        p = OUT / f"{name}.csv"
        df.to_csv(p, index=False, encoding="utf-8", lineterminator="\n")
        manifest[name] = {"rows": len(df), "columns": list(df.columns),
                          "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    (OUT / "_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main():
    f = pd.read_csv(ROOT / "data" / "processed" / "item_facts.csv.gz", low_memory=False)
    k = pd.read_csv(TABLES / "category_kpis.csv")
    fact = build_fact_item(f)
    t = {
        "FactItem": fact,
        "VendorCell": build_vendor_cell(pd.read_csv(TABLES / "vendor_bootstrap.csv"),
                                        pd.read_csv(TABLES / "candidates_ranked.csv")),
        "HoldoutPolicy": build_holdout_policy(pd.read_csv(TABLES / "holdout_policy_eval.csv"),
                                              pd.read_csv(TABLES / "holdout_policy_eval_retro_retained.csv")),
        "HoldoutCategoryP90": build_holdout_category(pd.read_csv(TABLES / "holdout_category_p90.csv")),
        "HoldoutHorizon": build_holdout_horizon(pd.read_csv(TABLES / "holdout_horizons.csv")),
        "CohortFunnel": build_funnel(f),
        "RankingMethod": RANKING_METHODS,
        "RefCategoryKPI": build_ref_category(k),
    }
    t["DimSpendArea"] = build_dim_spend_area(
        fact, [t["VendorCell"], t["HoldoutCategoryP90"], t["HoldoutHorizon"], t["RefCategoryKPI"]], k)
    t["DimVendor"] = pd.DataFrame({"VendorID": sorted(set(fact.VendorID) | set(t["VendorCell"].VendorID))})
    t["DimDate"] = build_dim_date(fact.POCreatedDate)

    checks = validate(t, f, k)
    checks.to_csv(CHECKS, index=False, lineterminator="\n")
    failed = checks[~checks.passed]
    print(checks.to_string(index=False))
    if len(failed):
        sys.exit(f"{len(failed)} export check(s) failed; nothing written to {OUT}")
    write(t)
    print(f"\n{len(checks)} checks passed; {len(t)} tables written to {OUT}")


if __name__ == "__main__":
    main()
