"""Structural checks of the generated Power BI project (src/12_build_powerbi_project.py).

These checks do not replace opening the project in Power BI Desktop; they catch
broken references before that step. Skipped when the project has not been generated.
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SM = ROOT / "powerbi" / "ProcurementReliability.SemanticModel" / "definition"
RP = ROOT / "powerbi" / "ProcurementReliability.Report" / "definition"
pytestmark = pytest.mark.skipif(not SM.exists(), reason="Power BI project not generated")


def model():
    cols, measures, exprs = {}, set(), {}
    for f in (SM / "tables").glob("*.tmdl"):
        text = f.read_text(encoding="utf-8")
        table = re.match(r"table (\S+)", text).group(1)
        cols[table] = set(re.findall(r"^\tcolumn (\S+)", text, re.M))
        for name, expr in re.findall(r"^\tmeasure '([^']+)' = (.*)$", text, re.M):
            measures.add(name)
            exprs[name] = expr
    return cols, measures, exprs


def visuals():
    return {p: json.loads(p.read_text(encoding="utf-8")) for p in RP.glob("pages/*/visuals/*/visual.json")}


def field_refs(obj):
    if isinstance(obj, dict):
        for kind in ("Column", "Measure"):
            if kind in obj and isinstance(obj[kind], dict) and "Property" in obj[kind]:
                src = obj[kind]["Expression"]["SourceRef"]
                if "Entity" in src:
                    yield kind, src["Entity"], obj[kind]["Property"]
        for v in obj.values():
            yield from field_refs(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from field_refs(v)


def test_visual_fields_exist():
    cols, measures, _ = model()
    for path, v in visuals().items():
        for kind, ent, prop in field_refs(v):
            if kind == "Column":
                assert prop in cols.get(ent, set()), f"{path}: {ent}[{prop}]"
            else:
                assert prop in measures, f"{path}: [{prop}]"


def test_dax_references_exist():
    cols, measures, exprs = model()
    for name, expr in exprs.items():
        for t, c in re.findall(r"\b([A-Za-z_]\w*)\[([^\]]+)\]", expr):
            assert c in cols.get(t, set()), f"{name}: {t}[{c}]"
        for m in re.findall(r"(?<![\w\]])\[([^\]]+)\]", expr):
            assert m in measures, f"{name}: [{m}]"


def test_relationships_valid_and_single_direction():
    cols, _, _ = model()
    text = (SM / "relationships.tmdl").read_text(encoding="utf-8")
    assert "crossFilteringBehavior" not in text  # default = single direction, one side filters many side
    for side in re.findall(r"(?:from|to)Column: (\w+)\.(\w+)", text):
        assert side[1] in cols[side[0]], side
    to_tables = set(re.findall(r"toColumn: (\w+)\.", text))
    assert to_tables <= {"DimSpendArea", "DimVendor", "DimDate"}


def test_cell_measures_guarded():
    _, _, exprs = model()
    for name, expr in exprs.items():
        if "SELECTEDVALUE ( VendorCell[" in expr:
            assert "[One cell in context]" in expr, name
        if "PERCENTILE.INC" in expr and "unguarded" not in name and "mismatches" not in name:
            assert "[Sample adequate]" in expr, name
        if "SELECTEDVALUE ( HoldoutPolicy[" in expr and name != "Holdout selection":
            assert "COUNTROWS ( HoldoutPolicy ) = 1" in expr, name
    assert exprs["One cell in context"] == "HASONEVALUE ( VendorCell[CellKey] )"


def test_subspend_slicer_on_overview_only():
    for path, v in visuals().items():
        refs = list(field_refs(v))
        if ("Column", "FactItem", "SubSpendArea") in refs:
            assert path.parts[-4] == "overview", path


def test_holdout_slicers_single_select():
    for path, v in visuals().items():
        refs = list(field_refs(v))
        if v["visual"]["visualType"] == "slicer" and refs[0][1] in ("HoldoutPolicy", "RankingMethod"):
            sel = v["visual"]["objects"]["selection"][0]["properties"]["strictSingleSelect"]
            assert sel["expr"]["Literal"]["Value"] == "true", path


def test_no_machine_specific_files_tracked_by_default():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("data/powerbi/", "**/.pbi/cache.abf", "**/.pbi/localSettings.json"):
        assert pattern in ignore


def _generator(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("gen12", ROOT / "src" / "12_build_powerbi_project.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    pbi = tmp_path / "powerbi"
    for name, val in {"PBI": pbi, "SM": pbi / "M.SemanticModel", "RP": pbi / "M.Report",
                      "PBIP": pbi / "M.pbip", "GEN": pbi / ".generated.json"}.items():
        monkeypatch.setattr(g, name, val)
    return g


def test_overwrite_guard(tmp_path, monkeypatch):
    g = _generator(tmp_path, monkeypatch)
    g.guard(False, False)                                   # nothing there yet: allowed
    (g.SM / "definition").mkdir(parents=True)
    (g.SM / "definition" / "model.tmdl").write_text("model Model\n", encoding="utf-8")
    g.PBIP.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        g.guard(False, False)                               # exists, no --overwrite
    with pytest.raises(SystemExit):
        g.guard(True, False)                                # no generation record: treated as edited
    g.GEN.write_text(json.dumps({"files": g.project_files()}), encoding="utf-8")
    g.guard(True, False)                                    # unchanged since generation: allowed
    (g.SM / ".pbi").mkdir()
    (g.SM / ".pbi" / "localSettings.json").write_text("{}", encoding="utf-8")
    g.guard(True, False)                                    # Desktop's local files are ignored
    (g.SM / "definition" / "model.tmdl").write_text("model Model\n\tculture: en-US\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        g.guard(True, False)                                # manual edit detected
    g.guard(True, True)                                     # explicit discard allowed


def test_data_folder_needs_trailing_separator(tmp_path, monkeypatch):
    g = _generator(tmp_path, monkeypatch)
    with pytest.raises(SystemExit):
        g.main(["--data-folder", r"C:\data\powerbi"])


def test_mismatch_measures_count_one_sided_blanks():
    _, _, exprs = model()
    for name in ["Category P50 mismatches", "Category P90 mismatches", "Category received-rate mismatches",
                 "Vendor-cell P90 mismatches"]:
        assert "ISBLANK ( daxValue ) <> ISBLANK ( refValue )" in exprs[name], name
