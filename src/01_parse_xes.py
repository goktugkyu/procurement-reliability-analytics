"""Step 1 - Parse the raw BPI Challenge 2019 XES log into flat tables.

Input  : data/raw/BPI_Challenge_2019.xes.gz   (never modified)
Output : data/processed/events.csv.gz  - one row per event (file order kept)
         data/processed/cases.csv.gz   - one row per case (purchase-order item)

No filtering, cleaning or deduplication happens here. Every event in the
raw file appears in the output exactly once, so later steps can always be
traced back to the original data.

Usage: python src/01_parse_xes.py
"""
import gzip
import hashlib
import sys
from pathlib import Path

import pandas as pd
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "BPI_Challenge_2019.xes.gz"
OUT = ROOT / "data" / "processed"

TYPED = {"string", "date", "float", "int", "boolean"}
# BPI Challenge 2019 v1 as published on 4TU (see data/README.md)
EXPECTED_SHA256 = "43edc7abe7b53c75f53f91b6720ba20878de8a3216b5202ae22a0442b92e9c9a"


def verify_raw(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != EXPECTED_SHA256:
        sys.exit(f"{path}: SHA-256 {h.hexdigest()} does not match the expected {EXPECTED_SHA256}")


def attr_value(el):
    tag = etree.QName(el).localname
    v = el.get("value")
    if tag == "float":
        return float(v)
    if tag == "int":
        return int(v)
    if tag == "boolean":
        return v.lower() == "true"
    return v  # string and date kept as text; dates parsed later


def main():
    verify_raw(RAW)
    OUT.mkdir(parents=True, exist_ok=True)
    cases, events = [], []
    with gzip.open(RAW, "rb") as fh:
        for _, trace in etree.iterparse(fh, events=("end",), tag="{*}trace"):
            case = {}
            for child in trace:
                tag = etree.QName(child).localname
                if tag in TYPED:
                    case[child.get("key")] = attr_value(child)
            case_id = case.get("concept:name")
            for idx, ev in enumerate(trace.iterfind("{*}event")):
                row = {"case_id": case_id, "event_idx": idx}
                for a in ev:
                    if etree.QName(a).localname in TYPED:
                        row[a.get("key")] = attr_value(a)
                events.append(row)
            cases.append(case)
            trace.clear()
            while trace.getprevious() is not None:
                del trace.getparent()[0]

    cdf = pd.DataFrame(cases).rename(columns={"concept:name": "case_id"})
    edf = pd.DataFrame(events).rename(columns={
        "concept:name": "activity",
        "time:timestamp": "timestamp",
        "org:resource": "resource",
        "Cumulative net worth (EUR)": "cum_net_worth_eur",
    })
    cdf.to_csv(OUT / "cases.csv.gz", index=False)
    edf.to_csv(OUT / "events.csv.gz", index=False)
    print(f"cases : {len(cdf):,}  columns: {list(cdf.columns)}")
    print(f"events: {len(edf):,}  columns: {list(edf.columns)}")


if __name__ == "__main__":
    sys.exit(main())
