"""Step 12 - Generate the Power BI project (PBIP: TMDL semantic model + PBIR report).

Input : data/powerbi/_manifest.json (columns of the exported tables, from step 11)
Output: powerbi/ProcurementReliability.pbip
        powerbi/ProcurementReliability.SemanticModel/   (TMDL: tables, Power Query, relationships, measures)
        powerbi/ProcurementReliability.Report/          (PBIR: theme, three pages and a hidden validation page)
        powerbi/.generated.json                         (SHA-256 of every generated file, for the safeguard)

The formats match what Power BI Desktop 2.161 writes for a new PBIP project
(TMDL compatibility level 1606, PBIR report schema 3.5.0, page schema 2.2.0).

Data folder: by default the DataFolder parameter is a documented placeholder, so no
machine-specific path is committed. Set the real path once in Power BI Desktop
(Transform data > Edit parameters), or generate with --data-folder. The value must end
with a path separator (backslash on Windows), because file names are appended to it.

Overwrite safeguard: the project is the version-controlled source once it has been
saved from Power BI Desktop. This script therefore
  - refuses to write if the project exists, unless --overwrite is given;
  - with --overwrite, still refuses if any project file differs from what this script
    last generated (recorded in powerbi/.generated.json), i.e. after manual edits in
    Desktop, unless --discard-manual-edits is also given.

Usage: python src/12_build_powerbi_project.py [--data-folder PATH] [--overwrite [--discard-manual-edits]]
"""
import argparse
import hashlib
import sys
import json
import shutil
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "powerbi"
PBI = ROOT / "powerbi"
NAME = "ProcurementReliability"
SM = PBI / f"{NAME}.SemanticModel"
RP = PBI / f"{NAME}.Report"
PBIP = PBI / f"{NAME}.pbip"
GEN = PBI / ".generated.json"
PLACEHOLDER = "C:\\path\\to\\procurement-reliability-analytics\\data\\powerbi\\"
NS = uuid.UUID("6f1c2a3e-6a51-4c7f-9a7e-2b0d6c1f4e11")
VC_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.13.0/schema.json"
PAGE_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.2.0/schema.json"
M = "_Measures"


def tag(*parts):
    """Deterministic lineage tag, so regenerating does not churn the diff."""
    return str(uuid.uuid5(NS, "/".join(parts)))


# =============================================================== semantic model
TEXT, INT, DEC, BOOL, DATE = "string", "int64", "double", "boolean", "dateTime"
M_TYPE = {TEXT: "type text", INT: "Int64.Type", DEC: "type number", BOOL: "type logical", DATE: "type date"}

TYPES = {
    "FactItem": {"POCreatedDate": DATE, "LeadTimeDays": DEC, "RecordedValueEUR": DEC},
    "DimDate": {"Date": DATE, "MonthStart": DATE},
}
TEXT_COLS = {"ItemKey", "PODocument", "VendorID", "SpendArea", "SubSpendArea", "ReceiptStatus", "CellKey",
             "Profile", "SubSpendStatus", "DocWeightStatus", "PolicyRowKey", "Population", "TestRetroRule",
             "PolicyFamily", "Percentile", "Step", "RankingKey", "RankingMethod", "Description", "YearMonth"}
INT_COLS = {"Items", "Documents", "PeerItems", "PeerDocuments", "PeerVendors", "Within", "Beyond", "NoReceiptLate",
            "Insufficient", "DeletedAmbiguous", "TestLines", "TrainItems", "TrainDocuments", "StepOrder",
            "SortOrder", "LeadTimeItems", "LeadTimePOs", "FollowUpItems", "LeadTimeItemsAllPeriods", "Year",
            "MonthNumber", "YearMonthSort", "PopulationOrder", "TestRetroRuleOrder"}
SORT_BY = {("DimDate", "YearMonth"): "YearMonthSort", ("CohortFunnel", "Step"): "StepOrder",
           ("RankingMethod", "RankingMethod"): "SortOrder", ("HoldoutPolicy", "Population"): "PopulationOrder",
           ("HoldoutPolicy", "TestRetroRule"): "TestRetroRuleOrder", ("DimSpendArea", "SpendArea"): "SortOrder"}
HIDDEN_COLS = {("FactItem", c) for c in ["ItemKey", "SpendArea", "VendorID", "POCreatedDate"]} | {
    ("DimDate", "YearMonthSort"), ("CohortFunnel", "StepOrder"), ("RankingMethod", "SortOrder"),
    ("RankingMethod", "RankingKey"), ("HoldoutPolicy", "PopulationOrder"), ("HoldoutPolicy", "TestRetroRuleOrder"),
    ("DimSpendArea", "SortOrder"), ("DimSpendArea", "LeadTimeItemsAllPeriods")}
HIDDEN_TABLES = {"RefCategoryKPI"}
FORMATS = {DEC: "0.0", INT: "#,0", DATE: "yyyy-mm-dd"}


def col_type(table, col):
    if col in TYPES.get(table, {}):
        return TYPES[table][col]
    if col in TEXT_COLS:
        return TEXT
    if col in INT_COLS or col.startswith("GlobalRank"):
        return INT
    if col.startswith(("Flag", "In", "Is", "Qualifies", "Benchmark")) or col.endswith("BeforeReceipt") \
            or col in {"RetroCandidate", "MultiDayReceiptPosting"}:
        return BOOL
    return DEC


def m_source(table, cols):
    typed = ", ".join(f'{{"{c}", {M_TYPE[col_type(table, c)]}}}' for c in cols)
    return [
        "let",
        f'    Source = Csv.Document(File.Contents(DataFolder & "{table}.csv"), '
        '[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'    Typed = Table.TransformColumnTypes(Promoted, {{{typed}}}, "en-US")',
        "in",
        "    Typed",
    ]


def table_tmdl(table, cols):
    L = [f"table {table}"]
    if table in HIDDEN_TABLES:
        L.append("\tisHidden")
    if table == "DimDate":
        L.append("\tdataCategory: Time")
    L += [f"\tlineageTag: {tag(table)}", ""]
    for c in cols:
        t = col_type(table, c)
        L.append(f"\tcolumn {c}")
        L.append(f"\t\tdataType: {t}")
        if t in FORMATS:
            L.append(f"\t\tformatString: {FORMATS[t]}")
        if (table, c) in HIDDEN_COLS:
            L.append("\t\tisHidden")
        if table == "DimDate" and c == "Date":
            L.append("\t\tisKey")
        L.append(f"\t\tlineageTag: {tag(table, c)}")
        L.append("\t\tsummarizeBy: none")
        L.append(f"\t\tsourceColumn: {c}")
        if (table, c) in SORT_BY:
            L.append(f"\t\tsortByColumn: {SORT_BY[(table, c)]}")
        L.append("")
        if t == DATE:
            L += ["\t\tannotation UnderlyingDateTimeDataType = Date", ""]
        L += ["\t\tannotation SummarizationSetBy = User", ""]
    L.append(f"\tpartition {table} = m")
    L.append("\t\tmode: import")
    L.append("\t\tsource =")
    L += ["\t\t\t\t" + s for s in m_source(table, cols)]
    L += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- DAX measures
# (name, folder, format, expression, description). Folders: 1 dynamic, 2-3 precomputed, 9 validation.
F1, F2, F3, F9 = "1 Descriptive (dynamic)", "2 Supplier statistics (precomputed)", \
    "3 Holdout (precomputed)", "9 Validation"
PCT, DAYS, CNT = "0.0%", "0.0", "#,0"


def cnt(*filters):
    return "CALCULATE ( COUNTROWS ( FactItem ), " + ", ".join(filters) + " )"


FU, LT = "FactItem[InFollowUpCohort] = TRUE ()", "FactItem[InLeadTimeCohort] = TRUE ()"
RECEIVED = 'FactItem[ReceiptStatus] = "received"'


def status_rate(status):
    return f'DIVIDE ( {cnt(FU, f"FactItem[ReceiptStatus] = \"{status}\"")}, [Follow-up items] )'


def pct_measure(p):
    return (f"IF ( [Sample adequate], CALCULATE ( PERCENTILE.INC ( FactItem[LeadTimeDays], {p} ), {LT} ) )")


def cell(col, fmt=DAYS, name=None, desc=""):
    return (name, F2, fmt, f"IF ( [One cell in context], SELECTEDVALUE ( VendorCell[{col}] ) )", desc)


def hold(col, name, fmt, desc=""):
    return (name, F3, fmt, f"IF ( COUNTROWS ( HoldoutPolicy ) = 1, SELECTEDVALUE ( HoldoutPolicy[{col}] ) )", desc)


def hcat(col, name, fmt):
    return (name, F3, fmt, f"IF ( COUNTROWS ( HoldoutCategoryP90 ) = 1, SELECTEDVALUE ( HoldoutCategoryP90[{col}] ) )",
            "Category P90 policy, all evaluable test lines, retroactive candidates excluded. Not the common "
            "population and not affected by the population or retro-rule slicers.")


def mismatch(table, value_col, dax_expr, extra=""):
    return (f"SUMX ( {table}, VAR sa = {table}[SpendArea] {extra} VAR refValue = {table}[{value_col}] "
            f"VAR daxValue = {dax_expr} RETURN IF ( ISBLANK ( daxValue ) <> ISBLANK ( refValue ) "
            "|| ABS ( daxValue - refValue ) > 0.000001, 1, 0 ) )")


MEASURES = [
    ("Follow-up items", F1, CNT, cnt(FU), "Standard items with at least 90 days potential follow-up "
     "(denominator of all receipt-status rates)."),
    ("Lead-time items", F1, CNT, cnt(LT), "Primary lead-time cohort: follow-up cohort, valid receipt, "
     "not a retroactive candidate."),
    ("Lead-time POs", F1, CNT, f"CALCULATE ( DISTINCTCOUNT ( FactItem[PODocument] ), {LT} )",
     "Distinct purchase documents in the lead-time cohort."),
    ("Sample adequate", F1, None, "[Lead-time items] >= 30 && [Lead-time POs] >= 20",
     "D12 guard: percentiles are shown only with at least 30 items and 20 purchase documents."),
    ("Sample note", F1, None,
     'IF ( [Lead-time items] = 0, "No lead-time items in the current filter", '
     'IF ( [Sample adequate], FORMAT ( [Lead-time items], "#,0" ) & " items · " '
     '& FORMAT ( [Lead-time POs], "#,0" ) & " POs", '
     '"Percentiles hidden (< 30 items or < 20 POs)" ) )', ""),
    ("Lead time P50 (days)", F1, DAYS, pct_measure(0.50), "Median order-to-first-valid-receipt time, "
     "type 7 percentile (PERCENTILE.INC), BLANK below the sample rule."),
    ("Lead time P75 (days)", F1, DAYS, pct_measure(0.75), ""),
    ("Lead time P90 (days)", F1, DAYS, pct_measure(0.90), "Planning horizon: 90th percentile of lead time."),
    ("Lead time P95 (days)", F1, DAYS, pct_measure(0.95), ""),
    ("Planning spread (days)", F1, DAYS,
     "IF ( [Sample adequate], [Lead time P90 (days)] - [Lead time P50 (days)] )",
     "P90 minus P50; BLANK below the sample rule."),
    ("Received rate", F1, PCT, f'DIVIDE ( {cnt(FU, RECEIVED)}, [Follow-up items] )',
     "Share of follow-up-cohort items with a valid recorded receipt."),
    ("Deleted (no receipt) rate", F1, PCT,
     status_rate("deleted_no_receipt"), ""),
    ("Open (no receipt) rate", F1, PCT,
     status_rate("open_no_receipt"),
     "May reflect a missed receipt booking rather than goods not delivered."),
    ("Cancel-without-receipt rate", F1, PCT,
     status_rate("cancel_without_receipt"),
     "Recording anomaly: a receipt cancellation without any recorded receipt (D17)."),
    ("Receipt-cancelled rate", F1, PCT,
     status_rate("receipt_cancelled"), ""),
    ("Retroactive candidate rate", F1, PCT, f"DIVIDE ( {cnt(FU, 'FactItem[RetroCandidate] = TRUE ()')}, [Follow-up items] )",
     "Heuristic (vendor invoice dated more than 7 days before the PO); not proof of after-the-fact ordering."),
    ("Multi-day receipt posting rate", F1, PCT,
     f"DIVIDE ( {cnt(LT, 'FactItem[MultiDayReceiptPosting] = TRUE ()')}, [Lead-time items] )",
     "Valid receipt postings spanning more than 24 h: a recording pattern, not proof of partial delivery."),
    ("Price change before receipt rate", F1, PCT,
     f"DIVIDE ( {cnt(LT, 'FactItem[PriceChangeBeforeReceipt] = TRUE ()')}, [Lead-time items] )", ""),
    ("Qty change before receipt rate", F1, PCT,
     f"DIVIDE ( {cnt(LT, 'FactItem[QtyChangeBeforeReceipt] = TRUE ()')}, [Lead-time items] )", ""),
    ("Recorded value (EUR)", F1, CNT, f"CALCULATE ( SUM ( FactItem[RecordedValueEUR] ), {LT} )",
     "Item value at PO creation; a prioritisation weight, not spend or loss."),
    # ---- precomputed supplier statistics
    ("Benchmark-adequate cells", F2, CNT,
     "CALCULATE ( COUNTROWS ( VendorCell ), VendorCell[QualifiesPrimary] = TRUE (), VendorCell[BenchmarkOK] = TRUE () )",
     "Vendor x spend-area cells with >= 30 items, >= 20 POs and an adequate leave-one-out benchmark (417)."),
    ("Cells flagged slower", F2, CNT, "CALCULATE ( [Benchmark-adequate cells], VendorCell[FlagSlower] = TRUE () )",
     "Excess median 95% interval above 0. Exploratory flag."),
    ("Cells flagged faster", F2, CNT, "CALCULATE ( [Benchmark-adequate cells], VendorCell[FlagFaster] = TRUE () )", ""),
    ("Cells flagged longer horizon", F2, CNT,
     "CALCULATE ( [Benchmark-adequate cells], VendorCell[FlagHorizon] = TRUE () )", ""),
    ("Cells flagged wider spread", F2, CNT,
     "CALCULATE ( [Benchmark-adequate cells], VendorCell[FlagWiderSpread] = TRUE () )", ""),
    ("Illustrative global-null count", F2, DAYS, "[Benchmark-adequate cells] * 0.025",
     "2.5% of cells: one-sided flags expected if no vendor differed and intervals were exactly calibrated. "
     "Not an estimate of false discoveries."),
    ("Investigation candidates", F2, CNT, "CALCULATE ( COUNTROWS ( VendorCell ), VendorCell[IsCandidate] = TRUE () )", ""),
    ("One cell in context", F2, None, "HASONEVALUE ( VendorCell[CellKey] )",
     "Guard: cell-level values are shown only when exactly one vendor cell is in context."),
    cell("Items", CNT, "Cell items"),
    cell("Documents", CNT, "Cell POs"),
    cell("RecordedValueEUR", CNT, "Cell recorded value (EUR)"),
    cell("VendorP90", DAYS, "Cell vendor P90 (days)"),
    cell("PeerP90", DAYS, "Cell peer P90 (days)"),
    cell("ExcessMedian", DAYS, "Excess median (days)", "Vendor P50 minus leave-one-out peer P50."),
    cell("ExcessHorizon", DAYS, "Excess horizon (days)", "Vendor P90 minus leave-one-out peer P90."),
    cell("ExcessSpread", DAYS, "Excess spread (days)", "Vendor (P90-P50) minus peer (P90-P50)."),
    ("Excess horizon 95% CI", F2, None,
     'IF ( [One cell in context], FORMAT ( SELECTEDVALUE ( VendorCell[ExcessHorizonLo] ), "0.0" ) & " to " '
     '& FORMAT ( SELECTEDVALUE ( VendorCell[ExcessHorizonHi] ), "0.0" ) )',
     "Document-level bootstrap percentile interval (1,000 resamples)."),
    cell("SubSpendExcessHorizon", DAYS, "Sub-spend excess horizon (days)",
         "Excess P90 within the vendor's main sub-spend area."),
    ("Sub-spend 95% CI", F2, None,
     'IF ( [One cell in context] && NOT ISBLANK ( SELECTEDVALUE ( VendorCell[SubSpendExcessHorizonLo] ) ), '
     'FORMAT ( SELECTEDVALUE ( VendorCell[SubSpendExcessHorizonLo] ), "0.0" ) & " to " '
     '& FORMAT ( SELECTEDVALUE ( VendorCell[SubSpendExcessHorizonHi] ), "0.0" ) )', ""),
    cell("ExcessHorizonDocWeighted", DAYS, "Equal-PO excess horizon (days)",
         "Inverse-CDF P90 with each PO weighted once; weighting sensitivity, not a causal effect."),
    ("Selected ranking method", F2, None,
     'SELECTEDVALUE ( RankingMethod[RankingMethod], "Excess horizon × items (default)" )', ""),
    ("Global rank (selected method)", F2, "0",
     'VAR m = SELECTEDVALUE ( RankingMethod[RankingKey], "horizon_x_items" ) RETURN IF ( [One cell in context], '
     'SWITCH ( m, "horizon_x_items", SELECTEDVALUE ( VendorCell[GlobalRankHorizonXItems] ), '
     '"value_days", SELECTEDVALUE ( VendorCell[GlobalRankValueDays] ), '
     '"horizon", SELECTEDVALUE ( VendorCell[GlobalRankExcessHorizon] ), '
     '"spread", SELECTEDVALUE ( VendorCell[GlobalRankExcessSpread] ) ) )',
     "Precomputed rank among all 86 candidates; filters hide rows but never re-rank."),
    # ---- precomputed holdout
    hold("Items", "Holdout test lines", CNT),
    hold("CoverageReceivedOnly", "Coverage, received only", PCT, "within / (within + beyond)."),
    hold("CoverageEvaluable", "Coverage, evaluable", PCT,
         "within / (within + beyond + no receipt despite follow-up beyond the horizon)."),
    hold("MeanHorizonDays", "Mean horizon (days)", DAYS),
    hold("MeanEarlyDevDays", "Mean early deviation (days)", DAYS,
         "Common population only. Deviation from a hypothetical target, not inventory or cost."),
    hold("MeanLateDevDays", "Mean late deviation (days)", DAYS, "Common population only."),
    hold("ShareLateOver7d", "Share more than 7 days late", PCT, "Common population only."),
    hold("UnresolvedLateLowerBoundDays", "Unresolved lateness lower bound (days)", DAYS,
         "Mean of follow-up minus horizon for lines never received; a lower bound, true lateness unknown."),
    ("Holdout selection", F3, None,
     'IF ( HASONEVALUE ( HoldoutPolicy[Population] ) && HASONEVALUE ( HoldoutPolicy[TestRetroRule] ), '
     'SELECTEDVALUE ( HoldoutPolicy[Population] ) & "  ·  " & SELECTEDVALUE ( HoldoutPolicy[TestRetroRule] ), '
     '"Select one population and one retro rule" )', ""),
    hcat("TestLines", "Category P90 test lines", CNT),
    hcat("TrainP90Days", "Training P90 (days)", DAYS),
    hcat("CoverageReceivedOnly", "Category P90 coverage, received only", PCT),
    hcat("CoverageEvaluable", "Category P90 coverage, evaluable", PCT),
    # ---- validation (hidden page)
    ("Ref P50 (Python)", F9, "0.000", "IF ( COUNTROWS ( RefCategoryKPI ) = 1, SELECTEDVALUE ( RefCategoryKPI[P50] ) )", ""),
    ("Ref P90 (Python)", F9, "0.000", "IF ( COUNTROWS ( RefCategoryKPI ) = 1, SELECTEDVALUE ( RefCategoryKPI[P90] ) )", ""),
    ("Ref received rate (Python)", F9, "0.0000%",
     "IF ( COUNTROWS ( RefCategoryKPI ) = 1, SELECTEDVALUE ( RefCategoryKPI[ReceivedRate] ) )", ""),
    ("DAX P50 unguarded", F9, "0.000", f"CALCULATE ( PERCENTILE.INC ( FactItem[LeadTimeDays], 0.5 ), {LT} )", ""),
    ("DAX P90 unguarded", F9, "0.000", f"CALCULATE ( PERCENTILE.INC ( FactItem[LeadTimeDays], 0.9 ), {LT} )", ""),
    ("Diff P50", F9, "0.000000", "[DAX P50 unguarded] - [Ref P50 (Python)]", ""),
    ("Diff P90", F9, "0.000000", "[DAX P90 unguarded] - [Ref P90 (Python)]", ""),
    ("Diff received rate", F9, "0.000000", "[Received rate] - [Ref received rate (Python)]", ""),
    ("Category P50 mismatches", F9, "0", mismatch(
        "RefCategoryKPI", "P50",
        f"CALCULATE ( PERCENTILE.INC ( FactItem[LeadTimeDays], 0.5 ), {LT}, DimSpendArea[SpendArea] = sa )"),
     "Spend areas where DAX P50 differs from the validated Python table by more than 1e-6, or is blank on one side only (expected 0)."),
    ("Category P90 mismatches", F9, "0", mismatch(
        "RefCategoryKPI", "P90",
        f"CALCULATE ( PERCENTILE.INC ( FactItem[LeadTimeDays], 0.9 ), {LT}, DimSpendArea[SpendArea] = sa )"), ""),
    ("Category received-rate mismatches", F9, "0", mismatch(
        "RefCategoryKPI", "ReceivedRate",
        f'CALCULATE ( DIVIDE ( {cnt(FU, RECEIVED)}, [Follow-up items] ), DimSpendArea[SpendArea] = sa )'), ""),
    ("Vendor-cell P90 mismatches", F9, "0", mismatch(
        "VendorCell", "VendorP90",
        f"CALCULATE ( PERCENTILE.INC ( FactItem[LeadTimeDays], 0.9 ), {LT}, FactItem[IsComparable] = TRUE (), "
        "DimSpendArea[SpendArea] = sa, DimVendor[VendorID] = v )", "VAR v = VendorCell[VendorID]"),
     "Cells where the DAX P90 differs from the precomputed bootstrap point estimate, or is blank on one side only (expected 0 of 460)."),
    ("Vendor cells checked", F9, "0", "COUNTROWS ( VendorCell )", ""),
]


def measures_tmdl():
    L = [f"table {M}", f"\tlineageTag: {tag(M)}", ""]
    for name, folder, fmt, expr, desc in MEASURES:
        if desc:
            L.append(f"\t/// {desc}")
        L.append(f"\tmeasure '{name}' = {expr}")
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        L.append(f"\t\tdisplayFolder: {folder}")
        L.append(f"\t\tlineageTag: {tag(M, name)}")
        L.append("")
    L += ["\tcolumn Placeholder", "\t\tdataType: string", "\t\tisHidden", f"\t\tlineageTag: {tag(M, 'Placeholder')}",
          "\t\tsummarizeBy: none", "\t\tsourceColumn: Placeholder", "",
          "\t\tannotation SummarizationSetBy = Automatic", "",
          f"\tpartition {M} = m", "\t\tmode: import", "\t\tsource =",
          '\t\t\t\t#table(type table [Placeholder = text], {})', "",
          "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(L) + "\n"


RELATIONSHIPS = [  # (from = many side, to = one side); all single direction, dimension filters fact
    ("FactItem", "SpendArea", "DimSpendArea", "SpendArea"),
    ("FactItem", "VendorID", "DimVendor", "VendorID"),
    ("FactItem", "POCreatedDate", "DimDate", "Date"),
    ("VendorCell", "SpendArea", "DimSpendArea", "SpendArea"),
    ("VendorCell", "VendorID", "DimVendor", "VendorID"),
    ("HoldoutCategoryP90", "SpendArea", "DimSpendArea", "SpendArea"),
    ("HoldoutHorizon", "SpendArea", "DimSpendArea", "SpendArea"),
    ("RefCategoryKPI", "SpendArea", "DimSpendArea", "SpendArea"),
]


def write_semantic_model(manifest, data_folder):
    d = SM / "definition"
    (d / "tables").mkdir(parents=True)
    (d / "cultures").mkdir()
    (SM / "definition.pbism").write_text(json.dumps({"version": "4.2", "settings": {}}, indent=2), encoding="utf-8")
    (SM / ".platform").write_text(json.dumps(platform("SemanticModel"), indent=2), encoding="utf-8")
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1606\n\n", encoding="utf-8")
    order = ["FactItem", "DimSpendArea", "DimVendor", "DimDate", "VendorCell", "HoldoutPolicy",
             "HoldoutCategoryP90", "HoldoutHorizon", "CohortFunnel", "RankingMethod", "RefCategoryKPI"]
    model = ["model Model", "\tculture: en-GB", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-GB", "\tvalueFilterBehavior: independent", "\tdataAccessOptions",
             "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
             "annotation __PBI_TimeIntelligenceEnabled = 0", "",
             'annotation PBI_ProTooling = ["DevMode"]', "",
             f"annotation PBI_QueryOrder = {json.dumps(['DataFolder'] + order + [M])}", ""]
    model += [f"ref table {t}" for t in [M] + order] + ["", "ref cultureInfo en-GB", ""]
    (d / "model.tmdl").write_text("\n".join(model) + "\n", encoding="utf-8")
    (d / "cultures" / "en-GB.tmdl").write_text("cultureInfo en-GB\n\n", encoding="utf-8")
    folder = data_folder.replace('"', '""')
    (d / "expressions.tmdl").write_text(
        f'expression DataFolder = "{folder}" meta [IsParameterQuery = true, Type = "Text", '
        f'IsParameterQueryRequired = true]\n\tlineageTag: {tag("DataFolder")}\n\n'
        "\tannotation PBI_ResultType = Text\n\n", encoding="utf-8")
    for t in order:
        (d / "tables" / f"{t}.tmdl").write_text(table_tmdl(t, manifest[t]["columns"]), encoding="utf-8")
    (d / "tables" / f"{M}.tmdl").write_text(measures_tmdl(), encoding="utf-8")
    rel = []
    for fr, fc, to, tc in RELATIONSHIPS:
        rel += [f"relationship {tag('rel', fr, fc)}", f"\tfromColumn: {fr}.{fc}", f"\ttoColumn: {to}.{tc}", ""]
    (d / "relationships.tmdl").write_text("\n".join(rel) + "\n", encoding="utf-8")


def platform(kind):
    return {"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": kind, "displayName": "Procurement Reliability"},
            "config": {"version": "2.0", "logicalId": tag("platform", kind)}}


# ======================================================================= report
NAVY, STEEL, TEAL, AMBER, GREY, INK, MUTED, BG = ("#1F3A5F", "#2F6E9E", "#2A9D8F", "#D08C2E", "#8A939B",
                                                  "#1F2933", "#5B6670", "#F3F5F7")
THEME = {
    "name": "Industrial Analytics",
    "dataColors": [STEEL, AMBER, TEAL, NAVY, GREY, "#7A4E9E", "#B5473A", "#5C8A3A"],
    "foreground": INK, "foregroundNeutralSecondary": MUTED, "background": "#FFFFFF",
    "backgroundLight": BG, "tableAccent": NAVY, "good": TEAL, "neutral": GREY, "bad": "#B5473A",
    "textClasses": {
        "title": {"fontFace": "Segoe UI Semibold", "fontSize": 11, "color": INK},
        "header": {"fontFace": "Segoe UI Semibold", "fontSize": 10, "color": INK},
        "label": {"fontFace": "Segoe UI", "fontSize": 9, "color": MUTED},
        "callout": {"fontFace": "Segoe UI Semibold", "fontSize": 20, "color": NAVY},
    },
    "visualStyles": {
        "page": {"*": {"background": [{"color": {"solid": {"color": BG}}, "transparency": 0}]}},
        "*": {"*": {
            "background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
            "border": [{"show": True, "color": {"solid": {"color": "#DDE2E7"}}, "radius": 4}],
            "title": [{"show": True, "fontSize": 11, "fontColor": {"solid": {"color": INK}}}],
        }},
    },
}


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def s(text):
    return lit("'" + text.replace("'", "''") + "'")


def color(hexv):
    return {"solid": {"color": s(hexv)}}


def fcol(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def fmeas(prop, entity=M):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def proj(field, display=None):
    kind = "Column" if "Column" in field else "Measure"
    e, p = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
    out = {"field": field, "queryRef": f"{e}.{p}", "nativeQueryRef": p}
    if display:
        out["displayName"] = display
    return out


def bool_filter(name, entity, prop, value=True):
    return {"name": name, "field": fcol(entity, prop), "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}],
                       "Where": [{"Condition": {"In": {
                           "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop}}],
                           "Values": [[{"Literal": {"Value": "true" if value else "false"}}]]}}}]},
            "howCreated": "User"}


class Page:
    def __init__(self, pid, title, hidden=False):
        self.pid, self.title, self.hidden, self.visuals, self.z = pid, title, hidden, [], 0

    def add(self, key, x, y, w, h, visual, filters=None):
        self.z += 1
        vid = hashlib.md5(f"{self.pid}/{key}".encode()).hexdigest()[:20]
        c = {"$schema": VC_SCHEMA, "name": vid,
             "position": {"x": x, "y": y, "z": self.z * 1000, "height": h, "width": w, "tabOrder": self.z * 1000},
             "visual": visual}
        if filters:
            c["filterConfig"] = {"filters": filters}
        self.visuals.append(c)


def title_objs(text, sub=None):
    t = {"title": [{"properties": {"show": lit("true"), "text": s(text)}}]}
    if sub:
        t["subTitle"] = [{"properties": {"show": lit("true"), "text": s(sub)}}]
    return t


def textbox(runs):
    """runs: list of paragraphs, each a list of (text, size_pt, bold, color)."""
    paras = [{"textRuns": [{"value": t, "textStyle": {"fontSize": f"{sz}pt", "color": c,
                                                       **({"fontWeight": "bold"} if b else {})}}
                           for t, sz, b, c in para]} for para in runs]
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paras}}]},
            "visualContainerObjects": {"background": [{"properties": {"show": lit("false")}}],
                                       "border": [{"properties": {"show": lit("false")}}]}}


def header(page, title, subtitle, note):
    page.add("header", 16, 8, 1248, 70, textbox([
        [(title, 18, True, NAVY)],
        [(subtitle, 10, False, MUTED)],
        [(note, 9, False, AMBER)]]))


def slicer(field, label, single=False, dropdown=True):
    objs = {"header": [{"properties": {"show": lit("true"), "text": s(label)}}]}
    if dropdown:
        objs["data"] = [{"properties": {"mode": s("Dropdown")}}]
    if single:
        objs["selection"] = [{"properties": {"strictSingleSelect": lit("true")}}]
    return {"visualType": "slicer", "query": {"queryState": {"Values": {"projections": [proj(field)]}}},
            "objects": objs, "drillFilterOtherVisuals": True}


def card(measure, label, size=18, show_label=True):
    return {"visualType": "card", "query": {"queryState": {"Values": {"projections": [proj(fmeas(measure), label)]}}},
            "objects": {"labels": [{"properties": {"fontSize": lit(f"{size}D"), "color": color(NAVY),
                                                   "labelDisplayUnits": lit("1D")}}],
                        "categoryLabels": [{"properties": {"show": lit("true" if show_label else "false"),
                                                           "fontSize": lit("9D")}}]},
            "visualContainerObjects": {"title": [{"properties": {"show": lit("false")}}]},
            "drillFilterOtherVisuals": True}


def table(projs, title, sub=None, sort=None, no_total=True):
    q = {"queryState": {"Values": {"projections": projs}}}
    if sort:
        q["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": True}
    return {"visualType": "tableEx", "query": q,
            "objects": {"columnHeaders": [{"properties": {"fontSize": lit("9D"), "wordWrap": lit("true")}}],
                        "values": [{"properties": {"fontSize": lit("9D")}}],
                        "total": [{"properties": {"totals": lit("false" if no_total else "true")}}]},
            "visualContainerObjects": title_objs(title, sub), "drillFilterOtherVisuals": True}


def chart(vtype, roles, title, sub=None, sort=None, extra_objects=None):
    q = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
    if sort:
        q["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": True}
    v = {"visualType": vtype, "query": q, "visualContainerObjects": title_objs(title, sub),
         "drillFilterOtherVisuals": True}
    if extra_objects:
        v["objects"] = extra_objects
    return v


def build_pages():
    SA, VEN, MON = fcol("DimSpendArea", "SpendArea"), fcol("DimVendor", "VendorID"), fcol("DimDate", "YearMonth")
    pages = []

    # ---------------------------------------------------------- 1. overview
    p = Page("overview", "Procurement overview")
    header(p, "Procurement overview",
           "Order-to-receipt lead time: PO creation to first valid recorded goods receipt (not confirmed physical "
           "delivery). Standard items, BPI Challenge 2019.",
           "Dynamic: every figure on this page recalculates for the slicers, except the fixed cohort funnel. "
           "Percentiles are hidden below 30 items or 20 POs.")
    sl = [(SA, "Spend area"), (fcol("FactItem", "SubSpendArea"), "Sub-spend area (this page only)"),
          (VEN, "Vendor"), (MON, "PO month")]
    for i, (f, lab) in enumerate(sl):
        p.add(f"slicer{i}", 16 + i * 252, 84, 244, 56, slicer(f, lab))
    p.add("samplenote", 1024, 84, 240, 56, card("Sample note", "Sample", size=10, show_label=False))
    cards = [("Lead-time items", "Lead-time items"), ("Lead time P50 (days)", "Median lead time (days)"),
             ("Lead time P90 (days)", "P90 planning horizon (days)"), ("Planning spread (days)", "Spread P90−P50 (days)"),
             ("Received rate", "Received (follow-up cohort)"), ("Retroactive candidate rate", "Retroactive candidates")]
    for i, (m, lab) in enumerate(cards):
        p.add(f"card{i}", 16 + i * 208, 148, 200, 80, card(m, lab))
    p.add("bars", 16, 234, 620, 250, chart(
        "clusteredBarChart", {"Category": [proj(SA)],
                              "Y": [proj(fmeas("Lead time P50 (days)"), "Median (P50)"),
                                    proj(fmeas("Lead time P90 (days)"), "P90 horizon")]},
        "Typical wait and planning horizon by spend area (days)",
        "Lead-time cohort; spend areas below 30 items or 20 POs are blank",
        sort=(fmeas("Lead time P90 (days)"), "Descending")))
    p.add("trend", 644, 234, 620, 250, chart(
        "lineChart", {"Category": [proj(MON)],
                      "Y": [proj(fmeas("Lead time P50 (days)"), "Median (P50)"),
                            proj(fmeas("Lead time P90 (days)"), "P90 horizon")]},
        "Lead time by PO creation month (days)",
        "Later months have less follow-up; the primary cohort ends 90 days before the log end",
        sort=(MON, "Ascending")))
    p.add("cattable", 16, 492, 852, 220, table(
        [proj(SA), proj(fmeas("Lead-time items"), "Lead-time items"),
         proj(fmeas("Lead time P50 (days)"), "P50 (d)"), proj(fmeas("Lead time P90 (days)"), "P90 (d)"),
         proj(fmeas("Planning spread (days)"), "Spread (d)"),
         proj(fmeas("Received rate"), "Received"), proj(fmeas("Deleted (no receipt) rate"), "Deleted"),
         proj(fmeas("Open (no receipt) rate"), "Open"),
         proj(fmeas("Multi-day receipt posting rate"), "Multi-day postings"),
         proj(fmeas("Qty change before receipt rate"), "Qty change")],
        "Spend-area KPIs",
        "Rates: follow-up cohort (≥ 90 days). Percentiles and posting/change rates: lead-time cohort",
        sort=(fmeas("Lead-time items"), "Descending"), no_total=False))
    p.add("funnel", 876, 492, 388, 220, table(
        [proj(fcol("CohortFunnel", "Step"), "Cohort step"), proj(fcol("CohortFunnel", "Items"), "Items")],
        "Cohort funnel (fixed, full dataset)", "Not filtered by any slicer",
        sort=(fcol("CohortFunnel", "Step"), "Ascending")))
    pages.append(p)

    # ---------------------------------------------- 2. supplier investigation
    p = Page("suppliers", "Supplier investigation")
    header(p, "Supplier investigation and robustness",
           "Each vendor × spend-area cell vs its leave-one-out peers (all other vendors in the spend area). "
           "Document-level bootstrap, 95% intervals.",
           "Precomputed for the fixed analysis period: date and sub-spend filters do not apply. Flags are exploratory "
           "investigation candidates, not proven underperformance.")
    p.add("sa", 16, 84, 300, 56, slicer(SA, "Spend area"))
    p.add("rank", 324, 84, 330, 56, slicer(fcol("RankingMethod", "RankingMethod"), "Ranking method", single=True))
    p.add("ranknote", 662, 84, 602, 56, textbox([
        [("Ranks are global among the 86 original candidates. Filtering by spend area hides rows but does not "
          "re-rank. Robustness statuses qualify a candidate; none removes it.", 9, False, MUTED)]]))
    cards = [("Benchmark-adequate cells", "Benchmark-adequate cells"), ("Cells flagged slower", "Flagged slower"),
             ("Cells flagged faster", "Flagged faster"), ("Cells flagged longer horizon", "Flagged longer horizon"),
             ("Cells flagged wider spread", "Flagged wider spread"),
             ("Illustrative global-null count", "Illustrative global-null count per flag")]
    for i, (m, lab) in enumerate(cards):
        p.add(f"card{i}", 16 + i * 208, 148, 200, 80, card(m, lab))
    p.add("scatter", 16, 234, 420, 478, chart(
        "scatterChart", {"Category": [proj(fcol("VendorCell", "CellKey"))],
                         "Series": [proj(fcol("VendorCell", "Profile"))],
                         "X": [proj(fmeas("Excess median (days)"))],
                         "Y": [proj(fmeas("Excess spread (days)"))],
                         "Tooltips": [proj(fmeas("Cell items"), "Items"),
                                      proj(fmeas("Excess horizon (days)"), "Excess horizon (d)")]},
        "Slower vs wider spread than peers (days)",
        "417 benchmark-adequate cells; colour = detected flags only"),
        filters=[bool_filter("fq", "VendorCell", "QualifiesPrimary"), bool_filter("fb", "VendorCell", "BenchmarkOK")])
    rank = fmeas("Global rank (selected method)")
    p.add("cands", 444, 234, 820, 478, table(
        [proj(rank, "Global rank"), proj(fcol("VendorCell", "SpendArea"), "Spend area"),
         proj(fcol("VendorCell", "VendorID"), "Vendor"), proj(fmeas("Cell items"), "Items"),
         proj(fmeas("Excess horizon (days)"), "Excess P90 (d)"),
         proj(fmeas("Excess horizon 95% CI"), "95% CI"),
         proj(fcol("VendorCell", "Profile"), "Profile"),
         proj(fmeas("Sub-spend excess horizon (days)"), "Sub-spend excess (d)"),
         proj(fcol("VendorCell", "SubSpendStatus"), "Sub-spend status"),
         proj(fmeas("Equal-PO excess horizon (days)"), "Equal-PO excess (d)"),
         proj(fcol("VendorCell", "DocWeightStatus"), "Equal-PO status"),
         proj(fmeas("Cell recorded value (EUR)"), "Recorded value (EUR)")],
        "Investigation candidates (longer-horizon flag, adequate benchmark)",
        "Sorted by the selected ranking method; recorded value is a prioritisation weight, not a loss",
        sort=(rank, "Ascending")),
        filters=[bool_filter("fc", "VendorCell", "IsCandidate")])
    pages.append(p)

    # ---------------------------------------------- 3. holdout
    p = Page("holdout", "Planning-policy evaluation")
    header(p, "Historical planning-policy evaluation",
           "Horizons frozen on 1 Jul 2018 from training POs (state as of that date) and tested on later POs. "
           "One decision date only.",
           "Precomputed. Retroactive test exclusion uses ex-post information; the sensitivity keeps those lines. "
           "Vendor P95 is a promising historical policy, not a validated optimum.")
    p.add("pop", 16, 84, 300, 56, slicer(fcol("HoldoutPolicy", "Population"), "Population", single=True))
    p.add("retro", 324, 84, 300, 56, slicer(fcol("HoldoutPolicy", "TestRetroRule"), "Retroactive test lines",
                                            single=True))
    p.add("sel", 632, 84, 632, 56, card("Holdout selection", "Showing", size=12, show_label=False))
    p.add("trade", 16, 148, 500, 300, chart(
        "scatterChart", {"Category": [proj(fcol("HoldoutPolicy", "Percentile"))],
                         "Series": [proj(fcol("HoldoutPolicy", "PolicyFamily"))],
                         "X": [proj(fmeas("Mean horizon (days)"))],
                         "Y": [proj(fmeas("Coverage, received only"))],
                         "Tooltips": [proj(fmeas("Coverage, evaluable")), proj(fmeas("Share more than 7 days late"))]},
        "Trade-off: average horizon vs coverage", "Each point = one policy at P50 / P75 / P90 / P95"))
    p.add("cov", 524, 148, 740, 300, chart(
        "clusteredColumnChart", {"Category": [proj(fcol("HoldoutPolicy", "Percentile"))],
                                 "Series": [proj(fcol("HoldoutPolicy", "PolicyFamily"))],
                                 "Y": [proj(fmeas("Coverage, received only"))]},
        "Coverage of received orders by percentile", "Category horizon vs vendor horizon with category fallback",
        sort=(fcol("HoldoutPolicy", "Percentile"), "Ascending")))
    p.add("poltable", 16, 456, 856, 256, table(
        [proj(fcol("HoldoutPolicy", "PolicyFamily"), "Policy"), proj(fcol("HoldoutPolicy", "Percentile"), "Pct"),
         proj(fmeas("Mean horizon (days)"), "Avg horizon (d)"),
         proj(fmeas("Coverage, received only"), "Coverage, received"),
         proj(fmeas("Coverage, evaluable"), "Coverage, evaluable"),
         proj(fmeas("Mean early deviation (days)"), "Early dev (d)"),
         proj(fmeas("Mean late deviation (days)"), "Late dev (d)"),
         proj(fmeas("Share more than 7 days late"), ">7 d late"),
         proj(fmeas("Unresolved lateness lower bound (days)"), "Unresolved ≥ (d)"),
         proj(fmeas("Holdout test lines"), "Test lines")],
        "Policy comparison (selected population)",
        "Deviations only for the common population; unresolved = lower bound for never-received lines",
        sort=(fcol("HoldoutPolicy", "PolicyFamily"), "Ascending")))
    p.add("cattab", 880, 456, 384, 256, table(
        [proj(SA, "Spend area"), proj(fmeas("Category P90 test lines"), "Test lines"),
         proj(fmeas("Training P90 (days)"), "Train P90 (d)"),
         proj(fmeas("Category P90 coverage, received only"), "Received only"),
         proj(fmeas("Category P90 coverage, evaluable"), "Evaluable")],
        "Per-category coverage, category P90 policy",
        "All evaluable test lines, retro excluded: a broader population; not affected by the slicers",
        sort=(fmeas("Category P90 test lines"), "Descending")))
    pages.append(p)

    # ---------------------------------------------- 9. validation (hidden)
    p = Page("validation", "Validation", hidden=True)
    header(p, "Validation (hidden in reading view)",
           "DAX results against the validated Python/SQL tables. Every mismatch count must be 0.",
           "Do not add slicers to this page.")
    for i, (m, lab) in enumerate([("Category P50 mismatches", "Category P50 mismatches"),
                                  ("Category P90 mismatches", "Category P90 mismatches"),
                                  ("Category received-rate mismatches", "Received-rate mismatches"),
                                  ("Vendor-cell P90 mismatches", "Vendor-cell P90 mismatches"),
                                  ("Vendor cells checked", "Vendor cells checked"),
                                  ("Lead-time items", "Lead-time items (171,983)")]):
        p.add(f"v{i}", 16 + i * 208, 84, 200, 78, card(m, lab))
    for i, (m, lab) in enumerate([("Follow-up items", "Follow-up items (182,524)"),
                                  ("Benchmark-adequate cells", "Benchmark-adequate cells (417)"),
                                  ("Investigation candidates", "Candidates (86)")]):
        p.add(f"w{i}", 16 + i * 208, 170, 200, 78, card(m, lab))
    p.add("matrix", 16, 256, 1248, 456, table(
        [proj(SA), proj(fmeas("DAX P50 unguarded")), proj(fmeas("Ref P50 (Python)")), proj(fmeas("Diff P50")),
         proj(fmeas("DAX P90 unguarded")), proj(fmeas("Ref P90 (Python)")), proj(fmeas("Diff P90")),
         proj(fmeas("Received rate")), proj(fmeas("Ref received rate (Python)")), proj(fmeas("Diff received rate"))],
        "Spend area: DAX vs Python reference (RefCategoryKPI related to DimSpendArea)"))
    pages.append(p)
    return pages


def write_report():
    d = RP / "definition"
    (d / "pages").mkdir(parents=True)
    base = Path(__file__).resolve().parent / "powerbi_assets" / "Fluent2-CY26SU12.json"
    sr = RP / "StaticResources"
    (sr / "SharedResources" / "BaseThemes").mkdir(parents=True)
    shutil.copy(base, sr / "SharedResources" / "BaseThemes" / base.name)
    (sr / "RegisteredResources").mkdir()
    (sr / "RegisteredResources" / "IndustrialAnalytics.json").write_text(json.dumps(THEME, indent=2), encoding="utf-8")
    (RP / "definition.pbir").write_text(json.dumps(
        {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}, indent=2),
        encoding="utf-8")
    (RP / ".platform").write_text(json.dumps(platform("Report"), indent=2), encoding="utf-8")
    (d / "version.json").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
        "version": "2.0.0"}, indent=2), encoding="utf-8")
    ver = {"visual": "2.16.0", "report": "3.5.0", "page": "2.4.0"}
    report = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.5.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": base.stem, "reportVersionAtImport": ver, "type": "SharedResources"},
            "customTheme": {"name": "IndustrialAnalytics.json", "reportVersionAtImport": ver,
                            "type": "RegisteredResources"}},
        "objects": {"section": [{"properties": {"verticalAlignment": s("Top")}}]},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": base.stem, "path": f"BaseThemes/{base.name}", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": "IndustrialAnalytics.json", "path": "IndustrialAnalytics.json",
                        "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True},
    }
    (d / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    pages = build_pages()
    (d / "pages" / "pages.json").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [p.pid for p in pages], "activePageName": pages[0].pid}, indent=2), encoding="utf-8")
    for p in pages:
        pd_ = d / "pages" / p.pid
        (pd_ / "visuals").mkdir(parents=True)
        page = {"$schema": PAGE_SCHEMA, "name": p.pid, "displayName": p.title, "displayOption": "FitToPage",
                "height": 720, "width": 1280}
        if p.hidden:
            page["visibility"] = "HiddenInViewMode"
        (pd_ / "page.json").write_text(json.dumps(page, indent=2, ensure_ascii=False), encoding="utf-8")
        for v in p.visuals:
            vd = pd_ / "visuals" / v["name"]
            vd.mkdir()
            (vd / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")


def project_files():
    """Generated files, excluding Desktop's local .pbi folders (git-ignored, machine-specific)."""
    files = [PBIP] + [f for d in (SM, RP) if d.exists() for f in d.rglob("*")
                      if f.is_file() and ".pbi" not in f.relative_to(PBI).parts]
    return {f.relative_to(PBI).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in files if f.exists()}


def manual_edits():
    """Files added, removed or changed since the last generation (all files if no record)."""
    if not GEN.exists():
        return sorted(project_files())
    recorded = json.loads(GEN.read_text(encoding="utf-8"))["files"]
    current = project_files()
    return sorted(k for k in set(recorded) | set(current) if recorded.get(k) != current.get(k))


def guard(overwrite, discard):
    if not (PBIP.exists() or SM.exists() or RP.exists()):
        return
    if not overwrite:
        sys.exit(f"Refusing to write: {PBI} already contains a Power BI project. It may hold edits saved "
                 "from Power BI Desktop. Re-run with --overwrite to regenerate it.")
    changed = manual_edits()
    if changed and not discard:
        listing = "\n  ".join(changed[:20]) + ("\n  ..." if len(changed) > 20 else "")
        sys.exit(f"Refusing to overwrite: {len(changed)} project file(s) differ from the last generated "
                 f"version (manual edits in Power BI Desktop?):\n  {listing}\n"
                 "Commit or back them up first. To discard them, add --discard-manual-edits.")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate the Power BI project (PBIP) in powerbi/.")
    ap.add_argument("--data-folder", default=PLACEHOLDER,
                    help="value of the DataFolder parameter; must end with a path separator "
                         f"(default: the placeholder {PLACEHOLDER})")
    ap.add_argument("--overwrite", action="store_true", help="regenerate an existing, unedited project")
    ap.add_argument("--discard-manual-edits", action="store_true",
                    help="with --overwrite: also overwrite files changed since the last generation")
    args = ap.parse_args(argv)
    if not args.data_folder.endswith(("\\", "/")):
        sys.exit("--data-folder must end with a path separator, e.g. C:\\...\\data\\powerbi\\")
    guard(args.overwrite, args.discard_manual_edits)

    manifest = json.loads((DATA / "_manifest.json").read_text(encoding="utf-8"))
    for p in [SM, RP]:
        if p.exists():
            shutil.rmtree(p)
    PBI.mkdir(exist_ok=True)
    PBIP.write_text(json.dumps({
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
    write_semantic_model(manifest, args.data_folder)
    write_report()
    GEN.write_text(json.dumps({"note": "SHA-256 of the files last written by src/12_build_powerbi_project.py; "
                               "used to refuse overwriting manual edits.", "files": project_files()},
                              indent=2, sort_keys=True), encoding="utf-8")
    n_vis = sum(1 for _ in RP.rglob("visual.json"))
    print(f"wrote {PBI}: {len(manifest)} tables, {len(MEASURES)} measures, {len(RELATIONSHIPS)} relationships, "
          f"{n_vis} visuals; DataFolder = {args.data_folder}")


if __name__ == "__main__":
    main()
