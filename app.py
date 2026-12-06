# streamlit ui: wires detect -> rules -> render together.
# each step is its own function so teammates can edit different steps without collisions.
import re
from pathlib import Path

import pandas as pd
import streamlit as st
import vl_convert as vlc

from claims import MAX_FACTOR_LEVELS, Finding, caption, check, level_label
from detect import TYPES, apply_types, detect_columns, impossible_values
from finding import suggest_for_finding
from fit import describe, describe_curve, fits_by_group, fits_table, linear_fit, quadratic_fit
from render import render, render_finding, sentence
from rules import GOAL_DESCRIPTIONS, GOAL_LABELS, GOALS, suggest
from sources import cite
from tables import FILE_TYPES, SPREADSHEET_TYPES, extension, list_sheets, load_tables

DATA_DIR = Path(__file__).resolve().parent / "data"
NO_SAMPLE = "(choose a sample)"

TYPE_HELP = {
    "categorical": "Categorical: labels or groups (e.g. major, yes/no, ratings 1-5)",
    "numeric": "Numeric: measured amounts you can average (e.g. GPA, height)",
    "date": "Date: points in time (e.g. 2024-03-01)",
}


@st.cache_data(show_spinner=False)
def png_bytes(chart_json: str) -> bytes:
    # cached on the chart spec so reruns don't re-export every chart
    return vlc.vegalite_to_png(chart_json, scale=2)


@st.cache_data(show_spinner=False)
def load_sample(name: str, sheet=None, header_row=None):
    return load_tables(DATA_DIR / name, sheet, header_row)


@st.cache_data(show_spinner=False)
def load_upload(data: bytes, name: str, sheet=None, header_row=None):
    import io
    buf = io.BytesIO(data)
    buf.name = name
    return load_tables(buf, sheet, header_row)


@st.cache_data(show_spinner=False)
def sheets_of(data: bytes, name: str):
    import io
    buf = io.BytesIO(data)
    buf.name = name
    return list_sheets(buf)


# ---------- step 1: data ----------

def step_data():
    left, right = st.columns(2)
    with left:
        uploaded = st.file_uploader("Upload your data", type=list(FILE_TYPES),
                                    help="CSV, Excel (.xlsx) or LibreOffice (.ods). Lab workbooks with titles, "
                                         "notes and several runs per sheet are fine; we'll show what we did.")
    with right:
        samples = [NO_SAMPLE] + sorted(p.name for p in DATA_DIR.iterdir() if p.suffix.lstrip(".") in FILE_TYPES)
        sample = st.selectbox("Or try an example dataset", samples)

    if uploaded is None and sample == NO_SAMPLE:
        st.info("Upload a file or choose an example dataset to get started.")
        return None, None
    name = uploaded.name if uploaded is not None else sample
    data = uploaded.getvalue() if uploaded is not None else (DATA_DIR / sample).read_bytes()
    sheet = None
    try:
        if extension(name) in SPREADSHEET_TYPES:
            sheets = sheets_of(data, name)
            sheet = st.selectbox("Which sheet?", sheets, key=f"sheet_{name}") if len(sheets) > 1 else sheets[0]
        header_row = st.session_state.get(f"header_{name}_{sheet}") or None
        kinds = (load_upload(data, name, sheet, header_row - 1 if header_row else None) if uploaded is not None
                 else load_sample(sample, sheet, header_row - 1 if header_row else None))
        k = 0
        if len(kinds) > 1:
            labels = [kd["label"] for kd in kinds]
            k = labels.index(st.selectbox("This sheet holds more than one kind of table. Which one?", labels,
                                          key=f"kind_{name}_{sheet}"))
        df, notes = kinds[k]["df"], kinds[k]["notes"]
    except ValueError as e:
        st.error(sentence(str(e)))
        st.number_input("If the column names aren't on the first row, which row are they on?", min_value=1,
                        max_value=50, value=None, key=f"header_{name}_{sheet}")
        return None, None

    source = name + (f" / {sheet}" if sheet else "")
    st.caption(f"**{source}**: {len(df)} rows, {len(df.columns)} columns. Here are the first few rows:")
    preview = df.head(8).copy()
    for c in preview.columns:  # a column mixing numbers and notes previews as text
        if preview[c].dtype == object:
            preview[c] = preview[c].map(lambda v: "" if pd.isna(v) else str(v))
    st.dataframe(preview, hide_index=True)
    if notes:
        with st.expander(f"We tidied this {'sheet' if sheet else 'file'} to read it ({len(notes)} change"
                         f"{'s' * (len(notes) > 1)}). Check that it looks right.", expanded=True):
            st.markdown("\n".join(f"- {n}" for n in notes))
            st.number_input("Wrong header row? Type the row number where the column names are.", min_value=1,
                            max_value=50, value=None, key=f"header_{name}_{sheet}")
            st.caption("Analysis tools expect one table with one row per observation (tidy data). "
                       "Source: " + cite("tidy")[0]["text"])
    return df, source


# ---------- step 2: columns + type override ----------

def step_columns(df: pd.DataFrame, source: str, goal=None):
    detected = {c["name"]: c for c in detect_columns(df)}
    # a few distinct numbers can be groups (comparison) or a measurement (relationship, trend):
    # default to what the question needs, and say so
    if goal in ("relationship", "trend"):
        for c in detected.values():
            if c.get("numeric_codes"):
                c["type"], c["switched"] = "numeric", True

    with st.expander("What we detected for every column", expanded=False):
        st.dataframe(
            pd.DataFrame([{"column": c["name"], "type": c["type"], "unique values": c["n_unique"]}
                          for c in detected.values()]),
            hide_index=True,
        )

    picked = st.multiselect(
        "Which columns hold the finding you want to show?",
        list(detected), max_selections=2, key=f"cols_{source}",
        placeholder="Pick one or two columns",
    )
    if not picked:
        st.info("Pick at least one column, for example a group column (like major) and a number column (like GPA).")
        return None, None

    st.caption("We guessed each column's type. If a guess is wrong, change it: the suggestions depend on it.")
    for name in picked:
        if detected[name].get("switched"):
            st.caption(f"'{name}' has only {detected[name]['n_unique']} different numbers. For your question we treat "
                       f"them as measurements; switch to categorical if they're really groups.")
    overrides = []
    for name in picked:
        c1, c2 = st.columns([1, 2])
        c1.markdown(f"**{name}**")
        t = c2.selectbox(
            f"type of {name}", TYPES, index=TYPES.index(detected[name]["type"]),
            format_func=lambda t: TYPE_HELP[t], key=f"type_{source}_{name}", label_visibility="collapsed",
        )
        overrides.append({"name": name, "type": t})

    typed = apply_types(df, overrides)
    for o in overrides:
        if o["type"] != "numeric":
            continue
        bad = impossible_values(typed[o["name"]], o["name"])
        if bad:
            st.warning(f"{bad['n']} value{'s' * (bad['n'] > 1)} of '{o['name']}' can't be right: {bad['rule']} "
                       f"(for example {bad['examples']}). This often means a calculation or dilution error in the "
                       f"spreadsheet. Check them before trusting any figure.")
            if st.checkbox(f"Leave these {bad['n']} values out", key=f"drop_bad_{source}_{o['name']}"):
                typed.loc[bad["mask"], o["name"]] = float("nan")
    # recompute counts on the converted data, but keep the user's chosen type
    stats = {c["name"]: c for c in detect_columns(typed[picked])}
    selected = []
    for o in overrides:
        info = {**stats[o["name"]], "type": o["type"]}
        if info["n_rows"] == 0:
            st.warning(f"None of the values in '{o['name']}' could be read as {o['type']}. Try a different type.")
            return None, None
        if info["n_rows"] < len(df):
            st.caption(f"Note: {len(df) - info['n_rows']} rows in '{o['name']}' are empty or couldn't be read as "
                       f"{o['type']}, so they're skipped.")
        selected.append(info)
    return selected, typed


# ---------- step 3: goal ----------

def step_goal():
    labels = {
        "comparison": "Compare groups",
        "trend": "Show change over time",
        "distribution": "Understand how values are spread out",
        "relationship": "Explore a relationship between two measurements",
        "part_to_whole": "Show how a whole breaks into parts",
    }
    return st.radio(
        "Your question", GOALS, format_func=lambda g: labels[g],
        captions=[sentence(GOAL_DESCRIPTIONS[g]) for g in GOALS],
        index=None, key="goal", label_visibility="collapsed",
    )


def sentences(text):
    # the rule table's explanations are written in lowercase; show them as proper sentences.
    # capitalizes the first letter and each letter after ". " except after "e.g." / "i.e."
    text = sentence(text.replace("_", " "))  # column names read as words: study_hours_per_week
    return re.sub(r"(?<!e\.g)(?<!i\.e)([.!?] )([a-z])", lambda m: m.group(1) + m.group(2).upper(), text)


def redirect_goal(goal, selected):
    # some goal + column combinations are really a different question. instead of a dead end,
    # explain the mismatch and answer the question the columns can actually support.
    names = lambda t: [c["name"].replace("_", " ") for c in selected if c["type"] == t]
    cats, nums, dates = names("categorical"), names("numeric"), names("date")
    to, why = None, None
    if goal == "comparison" and len(nums) == 2:
        to, why = "relationship", (f"Your two columns, {nums[0]} and {nums[1]}, are both measurements of the same rows, so "
                                   f"comparing them means asking whether one goes up or down with the other. That's a relationship.")
    elif goal == "relationship" and len(cats) == 1 and len(nums) == 1:
        to, why = "comparison", (f"{cats[0].capitalize()} is a set of groups, so a relationship between it and {nums[0]} means "
                                 f"comparing {nums[0]} across those groups. That's a comparison.")
    elif goal in ("comparison", "relationship") and len(dates) == 1 and len(nums) == 1:
        to, why = "trend", (f"{dates[0].capitalize()} is time, so comparing {nums[0]} across it means asking how {nums[0]} "
                            f"changes over time. That's a trend.")
    elif goal == "distribution" and len(nums) == 2:
        to, why = "relationship", (f"A spread is about one measurement at a time. To see how {nums[0]} and {nums[1]} are spread "
                                   f"together, a relationship figure shows both; to see one on its own, pick just that column.")
    if to:
        st.info(why + " So we're treating your question as that.")
        return to
    return goal


def show_sources(sources):
    # one line per source; links open the paper
    lines = [f"- [{x['text']}]({x['url']})" if x["url"] else f"- {x['text']}" for x in sources]
    st.markdown("\n".join(lines))


# ---------- finding: the student states what they want to show ----------

NOT_SURE = "not sure"


def id_candidates(typed, cat, num, a, b):
    # columns that name the same subjects in both groups, each about once per group (like Tea's key column)
    out = []
    sub = typed[typed[cat].astype(str).isin([a, b])]
    ga, gb = sub[sub[cat].astype(str) == a], sub[sub[cat].astype(str) == b]
    for c in typed.columns:
        if c in (cat, num) or len(ga) < 2 or len(gb) < 2:
            continue
        va, vb = set(ga[c].dropna().astype(str)), set(gb[c].dropna().astype(str))
        if len(va) < 2 or len(vb) < 2:
            continue
        overlap = len(va & vb) / len(va | vb)
        once = ga[c].nunique() >= 0.8 * len(ga) and gb[c].nunique() >= 0.8 * len(gb)
        if overlap >= 0.8 and once:
            out.append(c)
    return out


def factor_candidates(typed, cat, num, a, b):
    # other columns with 2-8 levels that both groups appear in, strongest first (share of the
    # measurement's variation they explain within your two groups)
    sub = typed[typed[cat].astype(str).isin([a, b])][[c for c in typed.columns]].copy()
    y = pd.to_numeric(sub[num], errors="coerce")
    out = []
    for c in typed.columns:
        if c in (cat, num):
            continue
        lv = sub[c].dropna().map(level_label)
        k = lv.nunique()
        if not 2 <= k <= MAX_FACTOR_LEVELS:
            continue
        # a design variable is crossed with the groups: both groups have at least 2 rows in most of its
        # levels. measurements that merely repeat a value (a refractive index of 1.340) don't qualify.
        rows = sub.loc[lv.index]
        counts = rows.groupby([lv, rows[cat].astype(str)]).size().unstack(fill_value=0)
        full = counts[(counts.get(a, 0) >= 2) & (counts.get(b, 0) >= 2)] if a in counts and b in counts else counts.iloc[0:0]
        if len(full) < 2 or full.to_numpy().sum() < 0.8 * len(rows):
            continue
        d = pd.DataFrame({"lv": lv, "y": y.loc[lv.index]}).dropna()
        total = ((d.y - d.y.mean()) ** 2).sum()
        between = d.groupby("lv").y.apply(lambda g: len(g) * (g.mean() - d.y.mean()) ** 2).sum()
        out.append((c, float(between / total) if total else 0.0))
    return sorted(out, key=lambda t: -t[1])


DESIGN_LABELS = {
    "independent": "Different subjects in each group",
    "paired": "The same subjects, measured in both groups (before/after, both treatments)",
    "factor": "Something else might affect the result (dose, species, lab section...)",
}


def step_finding(typed, cat, num, source):
    st.subheader("What do you think your data shows? (optional)")
    st.caption("Pick two groups and we'll check it against your data, then build the figure around it. Not sure "
               "which is higher? Leave it as \"not sure\" and the data will tell you. Or skip this and browse charts.")
    groups = sorted(typed[cat].dropna().astype(str).unique())
    left, mid, right = st.columns([2, 2, 2])
    a = left.selectbox("Group", [None] + groups, key=f"find_a_{source}", placeholder="Choose a group",
                       format_func=lambda g: "Choose a group" if g is None else g)
    direction = mid.selectbox(
        "Compared with", ["higher", "lower", NOT_SURE], index=2, key=f"find_dir_{source}",
        format_func=lambda d: {"higher": f"has a higher average {num} than",
                               "lower": f"has a lower average {num} than",
                               NOT_SURE: f"(not sure how its average {num} compares to)"}[d])
    b = right.selectbox("Other group", [None] + [g for g in groups if g != a], key=f"find_b_{source}",
                        format_func=lambda g: "Choose a group" if g is None else g)
    if a is None or b is None:
        st.caption("Or skip this and browse suitable charts below.")
        return None

    # study design: like tea, ask how the data was collected before choosing the check
    st.markdown("**How was this data collected?**")
    ids = id_candidates(typed, cat, num, a, b)
    factors = factor_candidates(typed, cat, num, a, b)
    current = st.session_state.get(f"design_{source}", "independent")
    if ids and current != "paired":
        st.info(f"It looks like the same '{ids[0]}' values appear in both {a} and {b}. If those are the same "
                f"subjects measured twice, choose the second option: checking them as separate groups can miss a real change.")
    elif factors and factors[0][1] >= 0.25 and current != "factor":
        st.info(f"'{factors[0][0]}' explains {factors[0][1]:.0%} of the variation in {num} for these two groups. "
                f"If it could affect your comparison, choose the third option.")
    design = st.radio("How was this data collected?", list(DESIGN_LABELS), format_func=DESIGN_LABELS.get,
                      key=f"design_{source}", label_visibility="collapsed")
    id_col = factor_col = None
    if design == "paired":
        options = ids + [c for c in typed.columns if c not in ids and c not in (cat, num)]
        id_col = st.selectbox("Which column names each subject?", options, key=f"id_{source}",
                              help="For example a patient, participant, sample or mouse ID.")
    elif design == "factor":
        names = [c for c, _ in factors]
        if not names:
            st.warning(f"No other column has 2 to {MAX_FACTOR_LEVELS} levels that both {a} and {b} appear in.")
            return None
        factor_col = st.selectbox("Which variable?", names, key=f"factor_{source}",
                                  format_func=lambda c: c + next((f" (explains {v:.0%} of the variation)" for n, v in factors if n == c and v >= 0.05), ""))
    return Finding(measure=num, group_col=cat, a=a, b=b, direction=None if direction == NOT_SURE else direction,
                   design=design, id_col=id_col, factor_col=factor_col)


TIME_NAME = re.compile(r"time|elapsed|\bmin(s|utes)?\b|\bhours?\b|\bsec(s|onds)?\b|\bday\b", re.I)


def steady_state_filter(typed, finding, source):
    # readings taken one after another during a run aren't independent, and start-up readings differ
    # from steady state. if there's a time column, say so and let the student keep the steady part.
    times = [c for c in typed.columns if c not in (finding.measure, finding.group_col) and TIME_NAME.search(str(c))
             and pd.api.types.is_numeric_dtype(typed[c]) and typed[c].nunique() > 3]
    if not times:
        return typed
    t = times[0]
    lo, hi = float(typed[t].min()), float(typed[t].max())
    st.warning(f"These look like readings taken one after another during each run ('{t}'). Readings close in time "
               f"aren't independent, and start-up readings differ from steady state, so the check below can be "
               f"overconfident. If your runs settle down, keep only the steady part.")
    keep = st.slider(f"Use rows with {t} between", lo, hi, (lo, hi), key=f"steady_{source}_{t}")
    if keep != (lo, hi):
        kept = typed[(typed[t] >= keep[0]) & (typed[t] <= keep[1])]
        st.caption(f"Using {len(kept)} of {len(typed)} rows ({t} from {keep[0]:g} to {keep[1]:g}).")
        return kept
    return typed


def show_finding_explanation(result, chosen):
    st.subheader("What the data shows")
    box = {"supported": st.success, "found": st.success, "contradicted": st.error, "unclear": st.warning,
           "depends": st.warning}[result["status"]]
    box(result["headline"])
    if result["design"] != "factor":
        low, high = result["low"], result["high"]
        if low > 0:
            interpretation = "The interval is entirely above zero, which supports a higher average for the first group."
        elif high < 0:
            interpretation = "The interval is entirely below zero, which supports a lower average for the first group."
        else:
            interpretation = "The interval includes zero, so the data leaves open the possibility of no difference."
        st.write(f"The 95% confidence interval for the difference ({result['finding'].a} minus "
                 f"{result['finding'].b}) is {low:+.2f} to {high:+.2f}. {interpretation}")
    if result.get("design_note"):
        st.info(result["design_note"])
    if result["small_n"]:
        st.caption("Heads up: with fewer than 10 values in a group, the interval is rough. Treat it as a first look.")

    st.markdown("**Why it fits your finding**")
    st.write(chosen["why"])
    with st.expander("Figure emphasis and limitations"):
        st.markdown("**What it emphasizes**")
        st.write(chosen["emphasis"])
        st.markdown("**Keep in mind**")
        st.write(chosen["limit"])


def show_finding_method(finding, result):
    with st.expander("How we checked this"):
        st.write(result["detail"])
        if finding.design == "paired":
            st.markdown(
                f"Each {finding.id_col} was measured under both {finding.a} and {finding.b}, so we looked at one number "
                f"per {finding.id_col}: {finding.a} minus {finding.b}. We computed a 95% confidence interval for the "
                "average of those differences (a paired t-test). Because each subject is compared with itself, "
                "differences between subjects drop out, which is why a paired check can find a change that a "
                "separate-groups check misses. Cohen's d_z is the average change in units of how much the changes vary.\n\n"
                "This assumes the subjects are independent of each other and the differences are roughly normal; "
                "with very few subjects, look at the figure for odd values.")
            show_sources(cite("tea_design", "planet"))
        elif finding.design == "factor":
            st.markdown(
                f"We ran the same check (a Welch's t 95% interval for the gap in averages) separately inside each "
                f"value of {finding.factor_col}, and once more on all the data pooled together. If the answers differ, "
                f"{finding.factor_col} changes the finding, so the pooled number alone would mislead. In the extreme "
                "case, every level points one way and the pooled data the other (Simpson's paradox).\n\n"
                "Checking several levels one after another raises the chance that one of them shows a difference by "
                "luck alone, so trust a consistent pattern more than a single level.")
            show_sources(cite("simpson", "tea_design"))
        else:
            st.markdown(
                f"We compared the average {finding.measure} of {finding.a} and {finding.b} and computed a 95% confidence "
                "interval for the gap using Welch's t, a standard method that doesn't assume both groups vary equally. "
                "If the whole interval is on one side of zero, the data supports a difference in that direction "
                "(the same as a two-sided Welch's t-test at the 0.05 level). We also report Cohen's d, the gap measured "
                "in units of how spread out the values are (0.2 small, 0.5 medium, 0.8 large, by convention).\n\n"
                "This is a first check, not a full analysis: it compares two averages, assumes the values are "
                "independent, and doesn't adjust for other variables. Checking many pairs one after another raises the "
                "chance of a fluke, so decide on your finding before you check it.")
            show_sources(cite("tea", "hesterberg"))


def step_finding_results(typed, finding, source):
    st.header("4. What your data says, and a figure for it")
    typed = steady_state_filter(typed, finding, source)
    try:
        result = check(typed, finding)
    except ValueError as e:
        st.error(str(e))
        return
    n_groups = typed[finding.group_col].nunique()
    plan = suggest_for_finding(result, n_groups)
    labels = [s["label"] for s in plan["suggested"]]
    choice = st.radio("Figures for this comparison", labels, horizontal=True,
                      key=f"find_fig_{source}_{finding.a}_{finding.b}")
    chosen = plan["suggested"][labels.index(choice)]
    show_others = finding.design == "independent" and n_groups > 2 and st.checkbox(f"Also show the other {n_groups - 2} groups (in gray)",
                                               key=f"find_others_{source}")
    with st.container(border=True):
        st.subheader(chosen["label"])
        if chosen is plan["suggested"][0]:
            st.caption("RECOMMENDED · built around your finding")
        if result["status"] in ("contradicted", "depends"):
            st.caption("The title states what your data shows, not your original claim.")
        chart = render_finding(typed, result, chosen["figure"], show_others, plan["show_points"])
        if chosen["figure"] == "factor_panels":
            # A run of panels needs the full results width.
            st.altair_chart(chart, theme=None, width="content")
            show_finding_explanation(result, chosen)
        else:
            figure_column, explanation_column = st.columns([3, 2])
            figure_column.altair_chart(chart, theme=None, width="stretch")
            with explanation_column:
                show_finding_explanation(result, chosen)
        show_finding_method(finding, result)
        st.markdown("**Suggested caption** (every figure needs one)")
        st.code(caption(result, chosen["figure"], plan["show_points"]), language=None, wrap_lines=True)
        with st.expander("Where these rules come from"):
            show_sources(chosen["sources"] + cite("kong", "rougier", "wong"))
        try:
            st.download_button("Download this figure as PNG", png_bytes(chart.to_json()),
                               file_name=f"{chosen['figure']}.png", mime="image/png", type="primary")
        except Exception as e:
            st.error(f"PNG export is unavailable: {e}")
    with st.expander("Why some other charts do not fit"):
        for r in plan["ruled_out"]:
            st.markdown(f"**{r['label']}:** {sentences(r['why_not'])}")
            st.caption("Source: " + "; ".join(x["text"] for x in r["sources"]))


def split_candidates(typed, selected):
    # columns that could separate runs, conditions or groups: 2-8 values, not already picked
    picked = {c["name"] for c in selected}
    out = []
    for c in typed.columns:
        if c in picked:
            continue
        k = typed[c].dropna().nunique()
        if 2 <= k <= 8 and k < len(typed) / 2:
            out.append(c)
    return out


def step_split(typed, selected, goal, source):
    # trends and relationships: one line (or color) per run instead of averaging different runs together
    options = split_candidates(typed, selected)
    if not options:
        return None
    x = next((c["name"] for c in selected if c["type"] == "date"), selected[0]["name"])
    default = None
    if goal == "trend" and typed[x].duplicated().any():
        # repeated x values: find the column that tells those rows apart
        best = [(c, typed[[x, c]].dropna().duplicated().mean()) for c in options]
        best = [b for b in best if b[1] <= 0.1]
        if best:
            default = min(best, key=lambda b: b[1])[0]
            st.warning(f"Several rows share each '{x}' value, and '{default}' tells them apart. Averaging them would "
                       f"blend different {default} values into one line, so we draw one line per {default}. "
                       f"Choose 'none' if you really want the average.")
    choice = st.selectbox("Draw a separate line or color for each value of", [None] + options,
                          index=0 if default is None else options.index(default) + 1,
                          format_func=lambda c: "none" if c is None else c, key=f"split_{source}_{goal}")
    return choice


def step_results(typed, selected, goal, intent=None, summary="mean", split=None):
    result = suggest(selected, goal, intent=intent, summary=summary)
    if split:
        for sgg in result["suggested"]:
            if sgg["figure"] in ("line", "scatter") and not sgg.get("color"):
                sgg["color"] = split
    st.header("4. Figures that fit")
    st.caption("Suggestions use rules about your question and data. They are guidance, not a validated ranking.")
    if result["message"]:
        st.warning(sentences(result["message"]))
    suggestions = result["suggested"]
    if suggestions:
        labels = [s["label"] for s in suggestions]
        # A stable key per task preserves the choice while navigating back and forth.
        choice = st.radio("Compare suitable options", labels,
                          key="figure_" + str((goal, intent, summary, [(c["name"], c["type"]) for c in selected])),
                          horizontal=True)
        chosen = suggestions[labels.index(choice)]
        with st.container(border=True):
            st.subheader(chosen["label"])
            if chosen is suggestions[0]:
                st.caption("RECOMMENDED STARTING POINT · based on your current question")
            left = right = st.container()  # stacked: chart, then explanation
            if chosen["figure"] == "scatter" and chosen.get("color"):
                # one fitted line per group: slope and its 95% interval for each (e.g. an arrhenius line per flow rate)
                fits = fits_by_group(typed, chosen["x"], chosen["y"], chosen["color"])
                if fits:
                    table, narrow = fits_table(fits, chosen["color"])
                    st.markdown(f"**A straight-line fit for each {chosen['color']}**")
                    st.dataframe(table, hide_index=True)
                    st.caption("Slope intervals use t with n - 2 degrees of freedom (the same as Excel's LINEST and TINV)."
                               + (" With 4 or fewer points per line the interval is wide: two degrees of freedom "
                                  "leave a lot of room. Report it, don't hide it." if narrow else ""))
                    if st.checkbox("Draw the fitted lines", value=True, key=f"fits_{chosen['x']}_{chosen['y']}_{chosen['color']}"):
                        chosen = {**chosen, "fits": fits}
            elif chosen["figure"] == "scatter":
                try:
                    fit = linear_fit(typed[chosen["x"]], typed[chosen["y"]])
                    text = describe(fit, chosen["x"], chosen["y"])
                    (st.success if fit["says"] != "unclear" else st.warning)(text["verdict"])
                    st.caption(text["equation"] + (" (one line for all the data, not per group)" if chosen.get("color") else ""))
                    if text["curve"]:
                        st.warning(text["curve"])
                    kinds = ["straight line", "curve (quadratic)", "no fitted line"] if fit["curved"] else ["straight line", "no fitted line"]
                    kind = st.radio("Fitted line", kinds, horizontal=True, index=1 if fit["curved"] else 0,
                                    key=f"fit_{chosen['x']}_{chosen['y']}")
                    if kind == "straight line":
                        chosen = {**chosen, "fit": {**fit, **text}}
                    elif kind.startswith("curve"):
                        q = quadratic_fit(typed[chosen["x"]], typed[chosen["y"]])
                        qt = describe_curve(q, chosen["x"], chosen["y"])
                        st.caption(qt["equation"])
                        chosen = {**chosen, "fit": {**q, **qt}}
                except ValueError as e:
                    st.caption(sentence(str(e)))
            with left:
                try:
                    chart = render(typed, chosen)
                    st.altair_chart(chart, width="stretch", theme=None)
                except Exception as e:
                    st.error(f"We couldn't draw this figure: {e}")
                    chart = None
            with right:
                st.markdown("**Why it fits your question**")
                st.write(sentences(chosen["why"]))
                st.markdown("**What it emphasizes**")
                st.write(chosen["emphasis"])
                st.markdown("**Keep in mind**")
                st.write(chosen["limit"])
            with st.expander("Where this rule comes from"):
                show_sources(chosen["sources"])
            if chosen.get("fit"):
                st.markdown("**About the fitted line**")
                st.write("The dashed line is the least-squares fit; R² is the share of the variation in "
                         f"{chosen['y']} it accounts for. For a straight line, r and its 95% interval say how sure we can "
                         "be about the direction. A fit summarizes the data you have: don't use its equation outside the "
                         "range you measured, and it says nothing about cause.")
            used = list(dict.fromkeys(c for c in (chosen.get("x"), chosen.get("y"), chosen.get("color")) if c))
            n = len(typed[used].dropna()) if used else len(typed)
            st.caption(f"Using {n} of {len(typed)} rows. {len(typed) - n} rows excluded because a selected value is missing or could not be read.")
            if chosen.get("agg"):
                st.caption("Summary used: " + {"mean": "average", "median": "median", "sum": "sum", "count": "row count"}[chosen["agg"]] + ".")
            if chart is not None:
                try:
                    st.download_button("Download this figure as PNG", png_bytes(chart.to_json()),
                                       file_name=f"{chosen['figure']}.png", mime="image/png", type="primary")
                except Exception as e:
                    st.error(f"PNG export is unavailable: {e}")
        alternatives = [s for s in suggestions if s is not chosen]
        if alternatives:
            with st.expander("How the alternatives differ"):
                for other in alternatives:
                    st.markdown(f"**{other['label']}:** {other['emphasis']} {other['limit']}")
        else:
            st.info("Only one chart fits the supported rules for this question. We won't add an unsuitable alternative just to fill a slot.")
    if result["ruled_out"]:
        with st.expander("Why some other charts do not fit", expanded=not suggestions):
            for r in result["ruled_out"]:
                st.markdown(f"**{r['label']}:** {sentences(r['why_not'])}")


def main():
    # one scrolling page with numbered steps and streamlit's default look (anusha's layout);
    # every feature from the later versions is kept.
    st.set_page_config(page_title="PLOTWISE", page_icon="📊", layout="centered")
    st.title("PLOTWISE")
    st.write("Tell us about your data and the finding you want to show. We'll check it against your data, "
             "suggest figures that fit, explain why, and explain why the others don't.")

    st.header("1. Your data")
    df, source = step_data()
    if df is None:
        return

    st.header("2. What do you want to show?")
    goal = step_goal()
    st.header("3. Pick 1 or 2 columns")
    selected, typed = step_columns(df, source, goal)
    if not selected or goal is None:
        st.info("Choose what you want to show and your columns to see suitable figures.")
        return

    intent, summary, finding = None, "mean", None
    cats = [c for c in selected if c["type"] == "categorical"]
    nums = [c for c in selected if c["type"] == "numeric"]
    goal = redirect_goal(goal, selected)
    if goal == "comparison" and cats and nums:
        finding = step_finding(typed, cats[0]["name"], nums[0]["name"], source)
    if goal == "comparison" and cats and nums and finding is None:
        intent = st.radio("What matters most in this comparison?", ["typical", "variation", "individual"],
            format_func=lambda v: {"typical": "Typical values in each group", "variation": "How much values vary within each group", "individual": "Every individual observation"}[v],
            key=f"intent_{source}")
    if finding is None and nums and (goal == "trend" or (goal == "comparison" and cats)):
        summary = st.selectbox("If several rows share a group or time point, summarize them using", ["mean", "median"],
            format_func=lambda v: "Average (mean)" if v == "mean" else "Median (middle value)", key=f"summary_{source}")
        st.caption("This choice affects summary charts. Dot and box plots still use the individual observations.")
    if goal == "trend" and len(nums) == 2:
        time = st.selectbox("Which variable represents ordered time?", [c["name"] for c in selected], key=f"time_{source}")
        confirmed = st.checkbox("I confirm this variable represents time, not an ID or an unrelated measurement.", key=f"time_confirm_{source}_{time}")
        if not confirmed:
            st.info("Confirm the time variable before drawing a connected line.")
            return
        selected = sorted(selected, key=lambda c: c["name"] != time)

    if finding is not None:
        step_finding_results(typed, finding, source)
    else:
        split = step_split(typed, selected, goal, source) if goal in ("trend", "relationship") and nums else None
        step_results(typed, selected, goal, intent, summary, split)


if __name__ == "__main__":
    main()
