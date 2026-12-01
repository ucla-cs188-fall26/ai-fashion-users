# reading real lab files. student data rarely arrives as one clean table: lab workbooks have
# title rows above the header, side notes and settings to the right, several runs stacked in
# one sheet, spreadsheet error cells, and numbers stored as text. this module finds the main
# table, stacks repeated tables, and reports every change it made, so the student can check
# it. nothing is changed silently.
import csv
import io
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

SPREADSHEET_TYPES = ("xlsx", "xlsm", "ods")
FILE_TYPES = ("csv", "tsv", "txt") + SPREADSHEET_TYPES

# what spreadsheets write into a cell when a formula fails (excel, libreoffice, google sheets)
ERROR_TEXT = re.compile(r"^(#(VALUE!|N/A|DIV/0!|REF!|NAME\?|NUM!|NULL!|ERROR!|SPILL!|CALC!)|Err:\d+)$", re.I)
HEADER_SEARCH_ROWS = 30  # look for the header row in the first 30 rows
NUMERIC_SHARE = 0.9  # a text column becomes numeric when 90% of its non-empty cells are numbers
STACK_MATCH = 0.7  # a later row repeating 70% of the header cells starts another table


# ---------- reading the raw grid ----------

def _name_of(file) -> str:
    return str(getattr(file, "name", file))


def _bytes_of(file) -> bytes:
    if isinstance(file, (str, Path)):
        return Path(file).read_bytes()
    if hasattr(file, "seek"):
        file.seek(0)
    data = file.read()
    return data if isinstance(data, bytes) else data.encode()


def extension(file) -> str:
    return Path(_name_of(file)).suffix.lower().lstrip(".")


def list_sheets(file) -> list[str]:
    # sheet names for a workbook, [] for a text file
    ext = extension(file)
    if ext == "ods":
        from odf.opendocument import load
        from odf.table import Table
        doc = load(io.BytesIO(_bytes_of(file)))
        return [t.getAttribute("name") for t in doc.spreadsheet.getElementsByType(Table)]
    if ext in ("xlsx", "xlsm"):
        return pd.ExcelFile(io.BytesIO(_bytes_of(file)), engine="openpyxl").sheet_names
    return []


def _read_text(file) -> pd.DataFrame:
    data = _bytes_of(file)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    try:
        dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t")
        delim = dialect.delimiter
    except csv.Error:
        delim = "\t" if extension(file) == "tsv" else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    width = max((len(r) for r in rows), default=0)
    return pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=object)


def _ods_cell(cell):
    # the cell's computed value, not its formula; formula errors come back as their error text
    from odf.text import P
    kind = cell.getAttribute("valuetype")
    text = "\n".join(str(p) for p in cell.getElementsByType(P))
    if kind in ("float", "percentage", "currency"):
        return float(cell.getAttribute("value"))
    if kind == "boolean":
        return cell.getAttribute("booleanvalue") == "true"
    if kind == "date":
        return cell.getAttribute("datevalue")
    if kind == "time":
        # PT8H54M0S -> 8:54
        m = re.match(r"PT(\d+)H(\d+)M", cell.getAttribute("timevalue") or "")
        return f"{int(m.group(1))}:{int(m.group(2)):02d}" if m else text
    return text  # strings, and errors such as "#VALUE!" (libreoffice shows the error as text)


def _read_ods(file, sheet) -> pd.DataFrame:
    # pandas' own ods reader stops at the first formula error cell, which real lab sheets
    # often have, so we read the cells ourselves. a label merged down over several rows
    # ("H2" for its four measurements) is copied into each of those rows; skipping the
    # covered cells would shift the rest of the row one column left.
    from odf.opendocument import load
    from odf.table import Table, TableRow
    doc = load(io.BytesIO(_bytes_of(file)))
    tables = doc.spreadsheet.getElementsByType(Table)
    table = next((t for t in tables if t.getAttribute("name") == sheet), tables[0])
    rows, spans = [], {}  # spans: column -> [value, rows still covered]
    for row in table.getElementsByType(TableRow):
        cells, started = [], set()
        for cell in row.childNodes:
            kind = getattr(cell, "qname", (None, None))[1]
            if kind not in ("table-cell", "covered-table-cell"):
                continue
            repeat = min(int(cell.getAttribute("numbercolumnsrepeated") or 1), 200)
            if kind == "covered-table-cell":
                for _ in range(repeat):
                    col = len(cells)
                    span = spans.get(col)
                    cells.append(span[0] if span and span[1] > 0 and col not in started else "")
                continue
            value = _ods_cell(cell)
            down = int(cell.getAttribute("numberrowsspanned") or 1)
            across = int(cell.getAttribute("numbercolumnsspanned") or 1)
            for _ in range(repeat):
                col = len(cells)
                cells.append(value)
                if down > 1:
                    for c in range(col, col + across):
                        spans[c] = [value, down - 1]
                        started.add(c)
        for c in list(spans):
            if c not in started:
                spans[c][1] -= 1
                if spans[c][1] <= 0:
                    del spans[c]
        while cells and cells[-1] in ("", None):
            cells.pop()
        rows += [cells] * min(int(row.getAttribute("numberrowsrepeated") or 1), 500)
    while rows and not rows[-1]:
        rows.pop()
    width = max((len(r) for r in rows), default=0)
    return pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=object)


def _read_xlsx(file, sheet) -> pd.DataFrame:
    # values excel last calculated (errors come back as their text, e.g. "#VALUE!"), with
    # labels merged down copied into each row they cover
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(_bytes_of(file)), data_only=True)
    ws = wb[sheet] if sheet in wb.sheetnames else wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    for rng in ws.merged_cells.ranges:
        if rng.max_row > rng.min_row:
            v = ws.cell(rng.min_row, rng.min_col).value
            for r in range(rng.min_row, rng.max_row + 1):
                for c in range(rng.min_col, rng.max_col + 1):
                    if r - 1 < len(rows) and c - 1 < len(rows[r - 1]):
                        rows[r - 1][c - 1] = v
    width = max((len(r) for r in rows), default=0)
    return pd.DataFrame([r + [None] * (width - len(r)) for r in rows], dtype=object)


def read_raw(file, sheet=None) -> pd.DataFrame:
    # the sheet as a grid of cells with no header assumed
    ext = extension(file)
    if ext == "ods":
        return _read_ods(file, sheet)
    if ext in ("xlsx", "xlsm"):
        return _read_xlsx(file, sheet)
    return _read_text(file)


# ---------- finding the table in the grid ----------

def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and np.isnan(v)) or (isinstance(v, str) and not v.strip())


def _is_number(v) -> bool:
    if isinstance(v, (bool, np.bool_)):
        return False
    if isinstance(v, (int, float, np.number)):
        return not np.isnan(v)
    try:
        float(str(v).strip().replace(",", ""))
        return True
    except ValueError:
        return False


def _is_label(v) -> bool:
    return not _blank(v) and not _is_number(v) and not ERROR_TEXT.match(str(v).strip())


def _header_row(grid: pd.DataFrame) -> int:
    # the first row that is mostly text labels (at least 2) and has data under it.
    # rows above it are titles or notes.
    n = min(len(grid), HEADER_SEARCH_ROWS)
    for r in range(n):
        cells = [v for v in grid.iloc[r] if not _blank(v)]
        labels = [v for v in cells if _is_label(v)]
        if len(labels) < 2 or len(labels) < 0.5 * len(cells):
            continue
        below = grid.iloc[r + 1:r + 4]
        if len(below) and below.map(lambda v: not _blank(v)).to_numpy().sum() >= len(labels):
            return r
    return 0


def _header_cells(grid, r):
    return [str(v).strip() if _is_label(v) else None for v in grid.iloc[r]]


def _two_row_header(grid, r):  # kept for reference; _segments decides two-row headers now
    # a group label row above the real header, e.g. "Trial 2" over "WT % Ethanol | Refractive Index".
    # returns the merged labels when row r+1 is also a label row.
    if r + 1 >= len(grid):
        return None
    top, sub = _header_cells(grid, r), _header_cells(grid, r + 1)
    sub_labels = [v for v in sub if v]
    sub_cells = [v for v in grid.iloc[r + 1] if not _blank(v)]  # numbers count here: they mean data
    if len(sub_labels) < 2 or len(sub_labels) < 0.6 * len(sub_cells):
        return None
    return top, sub


def _side_by_side_blocks(top, sub):
    # repeated sub-header sequences side by side (trial 1 | trial 2 | trial 3).
    # returns [(label, [column indexes])] when the same column names repeat, else None.
    starts = [i for i, v in enumerate(sub) if v and v == next(x for x in sub if x)]
    if len(starts) < 2:
        return None
    blocks = []
    for k, s in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else len(sub)
        idx = [i for i in range(s, end) if sub[i]]
        names = [sub[i] for i in idx]
        if blocks and names != [sub[i] for i in blocks[0][1]][:len(names)]:
            break
        label = next((top[i] for i in range(s, max(idx) + 1) if top[i]), None) or f"block {k + 1}"
        blocks.append((label, idx))
    return blocks if len(blocks) >= 2 else None


def _keep_columns(grid, r, header):
    # the table is the run of labeled columns that starts at the first label. two or more
    # unlabeled columns in a row end it. a labeled region further right (computed columns,
    # for example) is kept only when it fills the same rows as the table; short key-value
    # areas (settings like "reboiler duty | 2500") and small side tables are left out.
    data = grid.iloc[r + 1:]
    filled = data.map(lambda v: not _blank(v))
    width = grid.shape[1]
    regions, current, gap = [], [], 0
    empty_col = filled.sum(axis=0).to_numpy() == 0
    for i in range(width):
        if not header[i] and empty_col[i]:
            gap += 2  # a completely empty column always separates two tables
            continue
        if header[i]:
            if gap >= 2 and current:
                regions.append(current)
                current = []
            current.append(i)
            gap = 0
        else:
            gap += 1
            if gap == 1 and current:
                current.append(i)  # may be an unlabeled column inside the table
    if current:
        regions.append(current)
    if not regions:
        return [], []
    # unlabeled columns are kept only when they sit between two labeled ones
    regions = [[i for k, i in enumerate(reg) if header[i] or (0 < k < len(reg) - 1 and header[reg[k + 1]])]
               for reg in regions]
    main = regions[0]
    anchor = filled.iloc[:, [i for i in main if header[i]]].any(axis=1)
    keep = [i for i in main if filled.iloc[:, i].any() or header[i]]
    for reg in regions[1:]:
        named = [i for i in reg if header[i]]
        rows = filled.iloc[:, reg].any(axis=1)
        aligned = (rows & anchor).sum() / max(rows.sum(), 1)
        first = data.iloc[:, reg[0]][filled.iloc[:, reg[0]]]
        texty = first.map(_is_label).mean() > 0.5 if len(first) else True
        if len(named) >= 2 and aligned >= 0.5 and rows.sum() >= 0.3 * anchor.sum() and not texty:
            keep += reg
    dropped = [i for i in range(width) if i not in keep and (filled.iloc[:, i].any() or header[i])]
    return keep, dropped


def _title_above(grid, r):
    # a lone text cell just above the header names the first run, e.g. "BEFORE OPENING VALVE"
    for idx in range(r - 1, max(r - 3, -1), -1):
        texts = [v for v in grid.iloc[idx] if not _blank(v)]
        if len(texts) == 1 and _is_label(texts[0]):
            return str(texts[0]).strip()
    return None


def _letters(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, rem = divmod(i - 1, 26)
        s = chr(65 + rem) + s
    return s


def _unique(names):
    seen, out = {}, []
    for n in names:
        seen[n] = seen.get(n, 0) + 1
        out.append(n if seen[n] == 1 else f"{n} ({seen[n]})")
    return out


def _numeric_columns(df, notes):
    # error cells become empty; text columns that are really numbers become numbers
    errors = df.map(lambda v: isinstance(v, str) and bool(ERROR_TEXT.match(v.strip()))).to_numpy().sum()
    if errors:
        df = df.map(lambda v: np.nan if isinstance(v, str) and ERROR_TEXT.match(v.strip()) else v)
        notes.append(f"{errors} cells held spreadsheet errors (like #VALUE! or #N/A). We treat them as empty.")
    df = df.map(lambda v: np.nan if _blank(v) else v)
    for c in df.columns:
        s = df[c].dropna()
        if s.empty:
            continue
        nums = s.map(_is_number)
        if nums.all():
            df[c] = pd.to_numeric(df[c].map(lambda v: str(v).replace(",", "") if isinstance(v, str) else v), errors="coerce")
        elif nums.mean() >= NUMERIC_SHARE:
            bad = sorted({str(v) for v in s[~nums]})[:3]
            df[c] = pd.to_numeric(df[c].map(lambda v: str(v).replace(",", "") if isinstance(v, str) else v), errors="coerce")
            notes.append(f"'{c}' is mostly numbers; {int((~nums).sum())} other entries ({', '.join(bad)}) are treated as empty.")
        else:
            df[c] = df[c].map(lambda v: v if pd.isna(v) else str(v).strip() if isinstance(v, str) else v)
    return df


SUMMARY = re.compile(r"^\s*(average|avg|mean|total|sum|median|minimum|maximum|std|stdev|st\.?\s?dev|"
                     r"standard (error|deviation)|std\.? error|95% ci|slope|intercept|r2|r\^2|r²)\b", re.I)


def _cells(grid, r):
    return [v for v in grid.iloc[r] if not _blank(v)]


def _labels(grid, r):
    return [v for v in _cells(grid, r) if _is_label(v)]


def _header_like(grid, r, share=0.6):
    cells, labels = _cells(grid, r), _labels(grid, r)
    return len(labels) >= 2 and len(labels) >= share * len(cells)


def _norm(name):
    # "Error in 1/T (K^-1)" and "Error in 1/T" are the same column; so are "ln(r)" and "ln(r) (2)"
    return re.sub(r"\s*\((k\^-1|[^()]*\d+[^()]*|[a-z%/ ]{1,12})\)\s*$", "", str(name).strip().lower())


def _repeat_blocks(names):
    # the same column sequence repeated side by side under a single header row, e.g. three data sets
    # "1/T | error | ln(r) | error" next to each other. returns [[positions], ...] or None.
    norm = [_norm(n) for n in names]
    for size in range(2, len(norm) // 2 + 1):
        first = norm[:size]
        blocks = [list(range(0, size))]
        k = size
        while k + size <= len(norm) and norm[k:k + size] == first:
            blocks.append(list(range(k, k + size)))
            k += size
        if len(blocks) >= 2:
            return blocks
    return None


def _span_end(grid, r):
    # last column of the table that starts at the header's first label: two empty header cells end it
    cells = _header_cells(grid, r)
    first = next((i for i, v in enumerate(cells) if v), 0)
    end, gap = first, 0
    for i in range(first, len(cells)):
        if cells[i]:
            end, gap = i, 0
        else:
            gap += 1
            if gap >= 2:
                break
    return end


def _segments(grid, start):
    # every table in the sheet: a header row (the first one, or one after a blank row or a title)
    # followed by its data rows. a lone text cell before a header is that table's title.
    segs, cur = [], None
    pending = _title_above(grid, start)
    blanks, after_title, skipped = 1, True, 0
    r = start
    while r < len(grid):
        cells = _cells(grid, r)
        if not cells:
            blanks += 1
            if blanks >= 2 and cur:
                cur["closed"] = True
            r += 1
            continue
        fresh = blanks > 0 or after_title or cur is None
        blanks = 0
        own = cells if cur is None else [v for v in grid.iloc[r, :cur["end"] + 1] if not _blank(v)]
        if len(own) == 1 and _is_label(own[0]) and len(str(own[0]).strip()) > 8 and not _header_like(grid, r):
            pending, after_title = str(own[0]).strip(), True
            r += 1
            continue
        if len(cells) == 1 and _is_label(cells[0]) and len(str(cells[0]).strip()) > 8:
            pending, after_title = str(cells[0]).strip(), True
            r += 1
            continue
        here = {str(v).strip() for v in _labels(grid, r)}
        repeat = cur is not None and len(here) >= 3 and any(
            len(here & seg["labels"]) >= max(3, STACK_MATCH * len(seg["labels"]), 0.8 * len(here)) or
            (len(here & seg["labels"]) >= 3 and len(here & seg["labels"]) >= 0.8 * len(here)) for seg in segs)
        if (fresh and _header_like(grid, r) and r + 1 < len(grid)) or repeat:
            top, hdr = None, r
            if r > 0 and _side_by_side_blocks(_header_cells(grid, r - 1), _header_cells(grid, r)):
                top = r - 1  # trial labels above repeated column names
            elif r + 1 < len(grid) and _header_like(grid, r + 1, share=0.7):
                tc, sc = _header_cells(grid, r), _header_cells(grid, r + 1)
                n_top, n_sub = len(_labels(grid, r)), len(_labels(grid, r + 1))
                if _side_by_side_blocks(tc, sc):
                    top, hdr = r, r + 1
                elif n_top * 3 <= n_sub or len(str(_labels(grid, r)[0]).strip()) > 20:  # a title line over the real header
                    pending, hdr = (pending or str(_labels(grid, r)[0]).strip()), r + 1
                elif n_top < n_sub:  # group labels over column names
                    top, hdr = r, r + 1
            cur = {"top": top, "header": hdr, "rows": [], "title": pending, "closed": False,
                   "labels": {str(v).strip() for v in _labels(grid, hdr)}, "end": _span_end(grid, hdr)}
            segs.append(cur)
            pending, after_title = None, False
            r = hdr + 1
            continue
        after_title = False
        if cur is None or cur["closed"]:
            skipped += 1
        else:
            cur["rows"].append(r)
        r += 1
    return segs, skipped


def _build(grid, seg, notes):
    # one segment -> a dataframe with its own column names
    hdr = seg["header"]
    header = _header_cells(grid, hdr)
    sub = grid.loc[[hdr] + seg["rows"]].reset_index(drop=True)
    if seg["top"] is not None:
        top = _header_cells(grid, seg["top"])
        blocks = _side_by_side_blocks(top, header)
        if blocks:
            names = [header[i] for i in blocks[0][1]]
            parts = []
            for label, idx in blocks:
                part = sub.iloc[1:, idx[:len(names)]].copy()
                part.columns = names
                part.insert(0, "group", label)
                parts.append(part)
            notes.append(f"Found {len(blocks)} side-by-side tables with the same columns "
                         f"({', '.join(b[0] for b in blocks)}). We stacked them into one table and added a "
                         f"'group' column saying which one each row came from.")
            df = pd.concat(parts, ignore_index=True)
            return df[~df[names].map(_blank).all(axis=1)]
        filled_top, last = [], None
        for v in top:
            last = v or last
            filled_top.append(last)
        header = [(" ".join(x for x in (t, h) if x) or None) if (t or h) else None for t, h in zip(filled_top, header)]
        notes.append("The header spans two rows, so we joined them into one name per column.")
    keep, dropped = _keep_columns(sub, 0, header)
    if not keep:
        return None
    if dropped:
        labels = [f"{_letters(i)}" + (f" ('{header[i][:25]}')" if header[i] else "") for i in dropped]
        notes.append(f"We left out {len(dropped)} column{'s' * (len(dropped) > 1)} that look like side notes or a "
                     f"separate table: {', '.join(labels[:5])}{'...' if len(labels) > 5 else ''}.")
    # summary rows (averages, fitted results) aren't observations
    first = min(keep)
    rows, summaries = [], []
    for k in range(1, len(sub)):
        row = sub.iloc[k]
        texts = [str(v).strip() for v in row if _is_label(v)]
        left = [str(row.iloc[i]).strip() for i in range(first) if _is_label(row.iloc[i])]
        hit = next((t for t in texts if SUMMARY.match(t)), None) or (left[0] if left else None)
        if hit:
            summaries.append(hit)
            continue
        vals = [row.iloc[i] for i in keep]
        if not all(_blank(v) for v in vals):
            rows.append(vals)
    if summaries:
        notes.append(f"We left out {len(summaries)} summary row{'s' * (len(summaries) > 1)} "
                     f"({'; '.join(dict.fromkeys(x[:30] for x in summaries))}); they summarize the data rather than "
                     f"being observations.")
    names = _unique([header[i] or f"column {_letters(i)}" for i in keep])
    df = pd.DataFrame(rows, columns=names, dtype=object)
    df.attrs["source_cols"] = dict(zip(names, keep))
    reps = _repeat_blocks([header[i] or "" for i in keep])
    if reps and len(df):
        base = [names[i] for i in reps[0]]
        parts = []
        for k, idx in enumerate(reps):
            part = df.iloc[:, idx].copy()
            part.columns = base
            part.insert(0, "set", f"set {k + 1}")
            parts.append(part)
        rest = [n for j, n in enumerate(names) if j > reps[-1][-1]]
        notes.append(f"The columns {', '.join(base)} repeat {len(reps)} times side by side, so we stacked them into "
                     f"one table and added a 'set' column (set 1 is the leftmost). "
                     + (f"We left out {', '.join(rest)}, which comes after them." if rest else ""))
        df = pd.concat(parts, ignore_index=True)
        df = df[~df[base].map(_blank).all(axis=1)]
    return df


def _no_header(grid):
    # no row of column names at all (chart data typed straight into cells): name columns by letter
    filled = grid.map(lambda v: not _blank(v))
    cols = [i for i in range(grid.shape[1]) if filled.iloc[:, i].any()]
    rows = [r for r in range(len(grid)) if filled.iloc[r].any()]
    df = grid.iloc[rows, cols].copy()
    df.columns = [f"column {_letters(i)}" for i in cols]
    notes = ["We couldn't find a row of column names, so columns are named by their letter. Check the preview."]
    df, notes = _finish(df, notes)
    return {"label": f"{_describe(df)} ({len(df)} rows)", "df": df, "notes": notes}


def _describe(df):
    cols = [c for c in df.columns if c not in ("table", "group", "set")]
    return ", ".join(str(c)[:22] for c in cols[:3]) + ("..." if len(cols) > 3 else "")


def tidy_all(grid: pd.DataFrame, header_row: int | None = None) -> list[dict]:
    # every kind of table in the sheet: [{"label", "df", "notes"}], largest first. tables that repeat
    # the same header (one per run or trial) are stacked into one kind with a 'table' column.
    grid = grid.copy()
    grid.columns = range(grid.shape[1])
    if grid.empty:
        raise ValueError("that file doesn't seem to have any data in it.")
    start = _header_row(grid) if header_row is None else header_row
    lead = []
    if start > 0:
        above = [str(v).strip() for v in grid.iloc[:start].to_numpy().ravel() if not _blank(v)]
        lead.append(f"The header is on row {start + 1}. We skipped {start} row{'s' * (start > 1)} above it"
                    + (f" ({'; '.join(a[:40] for a in above[:2])}{'...' if len(above) > 2 else ''})." if above else "."))
    segs, skipped = _segments(grid, start)
    if not segs:
        return [_no_header(grid)]
    # build each table, then group the ones that share their columns (one per run or trial)
    kinds = []
    for seg in segs:
        seg_notes = []
        df = _build(grid, seg, seg_notes)
        if df is None or df.empty:
            continue
        sig = {_norm(c) for c in df.columns if not str(c).startswith("column ")}
        key = next((_norm(c) for c in df.columns if c not in ("set", "group") and not str(c).startswith("column ")), None)
        for kind in kinds:
            common = len(sig & kind["sig"])
            union = len(sig | kind["sig"])
            same_key = key == kind["key"]
            if common >= min(3, len(sig), len(kind["sig"])) and (common >= STACK_MATCH * union or (same_key and common >= STACK_MATCH * min(len(sig), len(kind["sig"])))):
                kind["parts"].append((seg, df, seg_notes))
                break
        else:
            kinds.append({"sig": sig, "key": key, "parts": [(seg, df, seg_notes)]})
    out = []
    for kind in kinds:
        notes = list(lead)
        frames, titles = [], []
        for seg, df, seg_notes in kind["parts"]:
            for n in seg_notes:
                if n not in notes:
                    notes.append(n)
            frames.append(df)
            titles.append(seg["title"])
        # a column one run left unnamed gets the name another run gave the same sheet column
        named = {}
        for df in frames:
            for name, col in df.attrs.get("source_cols", {}).items():
                if not str(name).startswith("column "):
                    named.setdefault(col, name)
        for k, df in enumerate(frames):
            cols = df.attrs.get("source_cols", {})
            rename = {n: named[c] for n, c in cols.items() if str(n).startswith("column ") and c in named
                      and named[c] not in df.columns}
            if rename:
                frames[k] = df.rename(columns=rename)
        if len(frames) > 1:
            labels = _unique([t[:40].lower() if t else f"table {k + 1}" for k, t in enumerate(titles)])
            for df, label in zip(frames, labels):
                df.insert(0, "table", label)
            notes.append(f"This sheet repeats the same table {len(frames)} times (for example one per run). We "
                         f"stacked them into one table and added a 'table' column, so you can compare them or draw "
                         f"one line per table.")
        df = pd.concat(frames, ignore_index=True)
        if skipped and len(kinds) == 1:
            notes.append(f"We left out {skipped} row{'s' * (skipped > 1)} below the table, after a blank gap; "
                         f"they look like a separate table or notes.")
        try:
            df, notes = _finish(df, notes)
        except ValueError:
            continue
        out.append({"label": f"{_describe(df)} ({len(frames)} table{'s' * (len(frames) > 1)}, {len(df)} rows)",
                    "df": df, "notes": notes})
    if not out:
        raise ValueError("that file doesn't seem to have any data in it.")
    # tiny "tables" (a settings box like "reflux pump | 4.3 | %") aren't worth offering
    big = [o for o in out if len(o["df"]) >= 3]
    out = big or out
    if len(out) > 1:
        for o in out:
            o["notes"].append(f"This sheet has {len(out)} different kinds of tables; you're looking at one of them.")
    return sorted(out, key=lambda o: -len(o["df"]))


def tidy(grid: pd.DataFrame, header_row: int | None = None) -> tuple[pd.DataFrame, list[str]]:
    # the largest table in the sheet, with notes describing every change
    first = tidy_all(grid, header_row)[0]
    return first["df"], first["notes"]


def _finish(df, notes):
    df = _numeric_columns(df.reset_index(drop=True), notes)
    df = df.dropna(how="all").dropna(axis=1, how="all")
    if df.empty:
        raise ValueError("that file doesn't seem to have any data in it.")
    return df.reset_index(drop=True), notes


def load_tables(file, sheet=None, header_row=None) -> list[dict]:
    # every kind of table in the file or sheet: [{"label", "df", "notes"}], largest first
    ext = extension(file)
    if ext not in FILE_TYPES:
        raise ValueError(f"we can read {', '.join('.' + t for t in FILE_TYPES)} files, not .{ext}.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            grid = read_raw(file, sheet)
    except Exception as e:
        raise ValueError(f"we couldn't read that file ({e}).") from e
    return tidy_all(grid, header_row)


def load_table(file, sheet=None, header_row=None) -> tuple[pd.DataFrame, list[str]]:
    # the largest table, for callers that want one
    first = load_tables(file, sheet, header_row)[0]
    return first["df"], first["notes"]
