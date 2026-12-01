# reading real lab files: title rows, side notes, stacked runs, trials side by side, error cells
import io
from pathlib import Path

import pandas as pd
import pytest

from tables import load_table, tidy

DATA = Path(__file__).resolve().parent.parent / "data"


def grid(rows):
    width = max(len(r) for r in rows)
    return pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=object)


def test_clean_csvs_load_exactly_as_before():
    for p in DATA.glob("*.csv"):
        before = pd.read_csv(p)
        after, notes = load_table(p)
        assert notes == []
        assert list(after.columns) == list(before.columns)
        assert after.shape == before.shape
        for c in before:
            assert str(after[c].dtype)[:3] == str(before[c].dtype)[:3], c


def test_title_rows_above_the_header_are_skipped_and_reported():
    df, notes = tidy(grid([["Lab 4: distillation"], [], ["time", "purity"], [0, 40], [5, 55], [10, 61]]))
    assert list(df.columns) == ["time", "purity"]
    assert df["purity"].tolist() == [40, 55, 61]
    assert any("row 3" in n for n in notes)


def test_side_settings_are_left_out_and_reported():
    rows = [["time", "purity", "", "", "Setting", "Value"],
            [0, 40, "", "", "Reflux ratio", 0.5],
            [5, 55, "", "", "Reboiler (W)", 2500],
            [10, 61], [15, 66], [20, 70]]
    df, notes = tidy(grid(rows))
    assert list(df.columns) == ["time", "purity"]
    assert any("side notes" in n for n in notes)


def test_repeated_tables_are_stacked_with_their_titles():
    rows = [["RUN 1: LOW REFLUX"], ["time", "purity"], [0, 40], [5, 55], [], [],
            ["RUN 2: HIGH REFLUX"], ["time", "purity"], [0, 50], [5, 70]]
    df, notes = tidy(grid(rows))
    assert df["table"].tolist() == ["run 1: low reflux"] * 2 + ["run 2: high reflux"] * 2
    assert df["purity"].tolist() == [40, 55, 50, 70]
    assert any("2 times" in n for n in notes)


def test_trials_side_by_side_become_one_long_table():
    rows = [["Trial 1", "", "", "Trial 2", ""],
            ["wt %", "RI", "", "wt %", "RI"],
            [10, 1.338, "", 10, 1.339],
            [20, 1.344, "", 20, 1.345]]
    df, notes = tidy(grid(rows))
    assert list(df.columns) == ["group", "wt %", "RI"]
    assert df["group"].tolist() == ["Trial 1", "Trial 1", "Trial 2", "Trial 2"]
    assert df["RI"].tolist() == [1.338, 1.344, 1.339, 1.345]


def test_error_cells_and_numbers_stored_as_text():
    rows = [["sample", "conc"], ["a", "1.5"], ["b", "#DIV/0!"], ["c", "2,000"], ["d", "3"],
            ["e", "4"], ["f", "5"], ["g", "6"], ["h", "7"], ["i", "8"], ["j", "9"], ["k", "n/a"]]
    df, notes = tidy(grid(rows))
    assert pd.api.types.is_numeric_dtype(df["conc"])
    assert df["conc"].iloc[2] == 2000
    assert pd.isna(df["conc"].iloc[1]) and pd.isna(df["conc"].iloc[-1])
    assert any("#VALUE!" in n for n in notes)  # the note names the kind of error
    assert any("n/a" in n for n in notes)


def test_rows_after_a_blank_gap_are_a_separate_table():
    rows = [["time", "purity"], [0, 40], [5, 55], [10, 60], [], [], ["Initial conditions", ""], ["reflux", 0.5]]
    df, notes = tidy(grid(rows))
    assert len(df) == 3
    assert any("below the table" in n for n in notes)


def test_example_workbook_sheets():
    f = DATA / "distillation_lab_example.xlsx"
    runs, notes = load_table(f, "Column runs")
    assert set(runs["table"]) == {"run 1: reflux ratio 0.5", "run 2: reflux ratio 1.5"}
    assert "Setting" not in runs.columns
    cal, _ = load_table(f, "Calibration")
    assert cal["group"].nunique() == 3 and len(cal) == 30


def test_ods_files_with_error_cells(tmp_path):
    # pandas' own ods reader stops at formula errors; ours reads around them
    path = tmp_path / "lab.ods"
    pd.DataFrame({"time": [0, 5, 10], "purity": [40, 55, 61]}).to_excel(path, engine="odf", index=False)
    df, _ = load_table(path)
    assert df["purity"].tolist() == [40, 55, 61]


def test_semicolon_csv_and_unknown_types():
    buf = io.BytesIO(b"group;value\na;1,5\nb;2\n")
    buf.name = "eu.csv"
    df, _ = load_table(buf)
    assert list(df.columns) == ["group", "value"]
    bad = io.BytesIO(b"x")
    bad.name = "notes.docx"
    with pytest.raises(ValueError):
        load_table(bad)


def _ods(path, rows, merges=()):
    # tiny ods writer for tests: rows of values, merges = [(row, col, rows_down)]
    from odf.opendocument import OpenDocumentSpreadsheet
    from odf.table import CoveredTableCell, Table, TableCell, TableRow
    from odf.text import P
    doc = OpenDocumentSpreadsheet()
    t = Table(name="Sheet1")
    covered = {(r + k, c) for r, c, n in merges for k in range(1, n)}
    spans = {(r, c): n for r, c, n in merges}
    for ri, row in enumerate(rows):
        tr = TableRow()
        for ci, v in enumerate(row):
            if (ri, ci) in covered:
                tr.addElement(CoveredTableCell())
                continue
            kw = {"numberrowsspanned": spans[(ri, ci)]} if (ri, ci) in spans else {}
            if isinstance(v, (int, float)):
                cell = TableCell(valuetype="float", value=v, **kw)
            else:
                cell = TableCell(valuetype="string", **kw)
            if v != "":
                cell.addElement(P(text=str(v)))
            tr.addElement(cell)
        t.addElement(tr)
    doc.spreadsheet.addElement(t)
    doc.save(str(path))


def test_merged_labels_fill_down_without_shifting_the_row(tmp_path):
    path = tmp_path / "merged.ods"
    _ods(path, [["Species", "Trial", "Area"], ["A", 1, 10.5], ["", 2, 11.0], ["", 3, 10.8],
                ["B", 1, 4.2], ["", 2, 4.6]], merges=[(1, 0, 3), (4, 0, 2)])
    df, _ = load_table(path)
    assert df["Species"].tolist() == ["A", "A", "A", "B", "B"]
    assert df["Area"].tolist() == [10.5, 11.0, 10.8, 4.2, 4.6]


def test_summary_rows_are_left_out():
    rows = [["", "1/T", "ln(r)"], ["", 0.00223, -14.03], ["", 0.00218, -13.63], ["", 0.00214, -13.23],
            ["Activation energy (kJ/mol)", "", 65.0], ["Standard Error in Ea", "", 1.2], ["AVERAGE", 0.0022, -13.6]]
    df, notes = tidy(grid(rows))
    assert df["ln(r)"].tolist() == [-14.03, -13.63, -13.23]
    assert any("3 summary rows" in n for n in notes)


def test_title_line_over_the_header_is_a_title_and_kinds_are_separated():
    from tables import tidy_all
    rows = [["TRIAL 1 FEED CHECK: H2 10 mL/min", "", "", "GC measurements"],
            ["Gas flowing", "Expected supply", "Time 1 (s)", "Flow (mL/min)"],
            ["Combined feed", 202.5, 2.78, 215.8], ["H2 only", 10, 2.73, 219.8], [],
            ["Trial 1: 175 degC", ""],
            ["GC Sample", "Bubble volume (mL)", "Time 1 (s)", "Flow (mL/min)"],
            [1, 10, 2.79, 215.1], [2, 10, 2.6, 230.8], [3, 10, 2.88, 208.3], [],
            ["TRIAL 2 FEED CHECK: H2 7.5 mL/min", "", "", "GC measurements"],
            ["Gas flowing", "Expected supply", "Time 1 (s)", "Flow (mL/min)"],
            ["Combined feed", 202.5, 2.91, 206.2], ["H2 only", 7.5, 3.48, 172.4], [],
            ["Trial 2: 175 degC", ""],
            ["GC Sample", "Bubble volume (mL)", "Time 1 (s)", "Flow (mL/min)"],
            [1, 10, 2.68, 223.9], [2, 10, 2.41, 249.0], [3, 10, 2.81, 213.5]]
    kinds = tidy_all(grid(rows))
    assert len(kinds) == 2
    gc = next(k["df"] for k in kinds if "GC Sample" in k["df"].columns)
    assert gc["table"].tolist() == ["trial 1: 175 degc"] * 3 + ["trial 2: 175 degc"] * 3
    feed = next(k["df"] for k in kinds if "Gas flowing" in k["df"].columns)
    assert feed["table"].iloc[0].startswith("trial 1 feed check") and len(feed) == 4


def test_repeated_column_sets_under_one_header_are_stacked():
    rows = [["1/T (K^-1)", "ln(r)", "", "1/T", "ln(r)", "", "Literature Ea"],
            [0.00223, -14.0, "", 0.00223, -14.1, "", 71.18],
            [0.00218, -13.6, "", 0.00218, -13.8], [0.00214, -13.2, "", 0.00214, -13.4]]
    df, notes = tidy(grid(rows))
    assert list(df.columns) == ["set", "1/T (K^-1)", "ln(r)"]
    assert df["set"].tolist() == ["set 1"] * 3 + ["set 2"] * 3
