# claim check: does the data support the student's stated finding?
# v1 compares the average of one measure between two independent groups.
#
# method: welch's t confidence interval for the gap in means (one of the tests tea selects
# among; it does not assume equal variances), plus cohen's d (tea reports it and recommends
# focusing on effect size). we use a t-interval rather than a bootstrap percentile interval
# because the percentile interval is too narrow for small samples (hesterberg 2015), and
# student datasets are often small. the verdict "the 95% interval excludes zero" is exactly
# a two-sided welch t-test at the 0.05 level.
# v2: study design. like tea, we ask how the data was collected before choosing the check:
# separate groups (welch), the same subjects measured twice (paired t on the differences), or
# another variable that may affect the result (welch within each of its levels).
# planned: tea-style assumption checks (normality, sample size) to switch to
# mann-whitney u when a t-interval isn't appropriate.
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd
from scipy import stats

LEVEL = 0.95
SMALL_N = 10  # below this many values per group, t-intervals lean on normality (tea would check it)

DIRECTIONS = ("higher", "lower", None)


@dataclass
class Finding:
    measure: str  # numeric column, e.g. gpa
    group_col: str  # category column, e.g. major
    a: str  # first group named in the finding
    b: str  # second group
    direction: Optional[str] = None  # "higher" / "lower" (a compared to b), or None if not sure
    design: str = "independent"  # "independent", "paired" (same subjects twice), or "factor" (check within levels)
    id_col: Optional[str] = None  # paired: the column that names each subject, e.g. patient id
    factor_col: Optional[str] = None  # factor: the other variable, e.g. dose or species


DESIGNS = ("independent", "paired", "factor")
MAX_FACTOR_LEVELS = 8  # more panels than this stop being readable side by side


def size_label(d: float) -> str:
    # cohen's conventions (0.2 / 0.5 / 0.8). cohen himself called these rough conventions.
    if np.isnan(d):
        return "unknown"
    d = abs(d)
    if d < 0.2:
        return "negligible"
    if d < 0.5:
        return "small"
    if d < 0.8:
        return "medium"
    return "large"


def _values(df: pd.DataFrame, group_col: str, measure: str, group) -> np.ndarray:
    s = df.loc[df[group_col].astype(str) == str(group), measure]
    return pd.to_numeric(s, errors="coerce").dropna().to_numpy(dtype=float)


def welch_interval(xa: np.ndarray, xb: np.ndarray, level: float = LEVEL) -> tuple[float, float, float]:
    # gap in means with a welch t interval (welch-satterthwaite degrees of freedom)
    va, vb = xa.var(ddof=1) / len(xa), xb.var(ddof=1) / len(xb)
    gap = xa.mean() - xb.mean()
    se = np.sqrt(va + vb)
    if se == 0:
        return float(gap), float(gap), float(gap)
    df = (va + vb) ** 2 / (va ** 2 / (len(xa) - 1) + vb ** 2 / (len(xb) - 1))
    t = stats.t.ppf(0.5 + level / 2, df)
    return float(gap), float(gap - t * se), float(gap + t * se)


def mean_interval(x: np.ndarray, level: float = LEVEL) -> tuple[float, float]:
    # t interval for one group's mean
    if len(x) < 2:
        return float(x[0]), float(x[0])
    half = stats.t.ppf(0.5 + level / 2, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
    return float(x.mean() - half), float(x.mean() + half)


def cohens_d(xa: np.ndarray, xb: np.ndarray) -> float:
    na, nb = len(xa), len(xb)
    pooled_var = ((na - 1) * xa.var(ddof=1) + (nb - 1) * xb.var(ddof=1)) / (na + nb - 2)
    if pooled_var <= 0:
        return float("nan")
    return float((xa.mean() - xb.mean()) / np.sqrt(pooled_var))


def group_intervals(df: pd.DataFrame, group_col: str, measure: str, groups: list) -> pd.DataFrame:
    # mean and 95% t interval of the mean for each group, used to draw dots with interval lines
    rows = []
    for g in groups:
        x = _values(df, group_col, measure, g)
        if len(x) == 0:
            continue
        lo, hi = mean_interval(x)
        rows.append({group_col: str(g), "mean": x.mean(), "low": lo, "high": hi, "n": len(x)})
    return pd.DataFrame(rows)


def _direction(low: float, high: float) -> str:
    # what the data says on its own: the 95% interval for the gap is above, below, or around zero
    if low > 0:
        return "higher"
    if high < 0:
        return "lower"
    return "unclear"


def _status(f: Finding, data_says: str) -> str:
    if data_says == "unclear":
        return "unclear"
    if f.direction is None:
        return "found"
    return "supported" if f.direction == data_says else "contradicted"


def check(df: pd.DataFrame, f: Finding) -> dict:
    # returns everything the ui and the figure need: numbers, a verdict, and plain-language text
    if f.direction not in DIRECTIONS:
        raise ValueError("direction must be 'higher', 'lower', or None")
    if str(f.a) == str(f.b):
        raise ValueError("pick two different groups to compare.")
    if f.design not in DESIGNS:
        raise ValueError(f"design must be one of {DESIGNS}")
    if f.design == "paired":
        return check_paired(df, f)
    if f.design == "factor":
        return check_by_factor(df, f)
    xa, xb = _values(df, f.group_col, f.measure, f.a), _values(df, f.group_col, f.measure, f.b)
    if len(xa) < 2 or len(xb) < 2:
        raise ValueError(f"each group needs at least 2 values of {f.measure} to compare "
                         f"({f.a}: {len(xa)}, {f.b}: {len(xb)}).")

    gap, low, high = welch_interval(xa, xb)
    d = cohens_d(xa, xb)

    data_says = _direction(low, high)  # what the data says on its own, regardless of the claim
    status = _status(f, data_says)

    return {
        "finding": f, "design": "independent",
        "mean_a": float(xa.mean()), "mean_b": float(xb.mean()),
        "n_a": len(xa), "n_b": len(xb),
        "gap": gap, "low": low, "high": high,
        "d": d, "size": size_label(d),
        "data_says": data_says, "status": status,
        "small_n": min(len(xa), len(xb)) < SMALL_N,
        "headline": _plain_headline(f, status, data_says, float(xa.mean()), float(xb.mean()), len(xa), len(xb)),
        "message": message(f, data_says, gap),
        "detail": _detail(f, gap, low, high, d, len(xa), len(xb)),
    }


def _plain_headline(f, status, data_says, ma, mb, na, nb) -> str:
    # say what the data shows in plain numbers first, then whether it's enough to back the claim
    claimed = f"{f.a} has a {f.direction} average {f.measure} than {f.b}" if f.direction else None
    gap = ma - mb
    seen = (f"In your data, {f.a}'s average {f.measure} ({ma:.2f}) is {abs(gap):.2f} "
            f"{'higher' if gap >= 0 else 'lower'} than {f.b}'s ({mb:.2f}).")
    if status == "unclear":
        verdict = (f" With {na} and {nb} values, a gap that small could easily be zero or even go the other way, "
                   f"so your data can't tell them apart yet")
        return seen + verdict + (f" and doesn't support \"{claimed}\"." if claimed else ".")
    if status == "supported":
        return f"Your data supports this: {claimed}. " + seen + " That gap is clear enough that it's unlikely to be chance."
    if status == "contradicted":
        return (f"Your data shows the opposite: {f.a} has a {data_says} average {f.measure} than {f.b}, not "
                f"{f.direction}. " + seen)
    return seen + " That gap is clear enough that it's unlikely to be chance."


def message(f: Finding, data_says: str, gap: float, context: Optional[str] = None) -> str:
    # the one-sentence finding, used as the figure title (titles drive what readers remember)
    # group names are data, so they keep their own spelling; only our own words get capitalized
    if data_says == "unclear":
        return f"No clear difference in average {f.measure} between {f.a} and {f.b}"
    if context:
        return f"{f.a} has a {data_says} {f.measure} than {f.b} {context} (by {abs(gap):.2f} on average)"
    return f"{f.a} has a {data_says} average {f.measure} than {f.b} (by {abs(gap):.2f})"


def _headline(f: Finding, status: str, data_says: str, context: Optional[str] = None) -> str:
    claimed = f"{f.a} has a {f.direction} average {f.measure} than {f.b}" if f.direction else None
    if context:
        return _headline(f, status, data_says).rstrip(".") + f", {context}."
    if status == "supported":
        return f"Your data supports this: {claimed}."
    if status == "contradicted":
        return (f"Your data shows the opposite: {f.a} has a {data_says} average {f.measure} than {f.b}, "
                f"not {f.direction}.")
    if status == "found":
        return f"Your data shows that {f.a} has a {data_says} average {f.measure} than {f.b}."
    # unclear: absence of evidence, not evidence of no difference
    if claimed:
        return (f"Your data can't tell these groups apart yet, so it doesn't support \"{claimed}\". "
                f"The true gap could plausibly be zero or go either way.")
    return f"Your data can't tell {f.a} and {f.b} apart on average {f.measure} yet."


def _detail(f, gap, low, high, d, na, nb) -> str:
    return (f"Average {f.measure}: {f.a} minus {f.b} = {gap:+.2f} "
            f"(95% confidence interval {low:+.2f} to {high:+.2f}). "
            f"Gap size (Cohen's d) = {d:+.2f}, {size_label(d)}. "
            f"Based on {na} values for {f.a} and {nb} for {f.b}.")


def caption(result: dict, figure: str, show_points: bool) -> str:
    # a ready-to-use figure caption: what the marks mean, the sample sizes, and the numbers.
    # captions are not optional (rougier et al. 2014), and error bars must say what they show
    # (cumming & finch 2005).
    f = result["finding"]
    if result.get("design") == "paired":
        what = (f"Lines join each {f.id_col}'s {f.a} and {f.b} values; black ticks show averages."
                if figure == "paired_lines" else
                f"Dots show each {f.id_col}'s difference ({f.a} minus {f.b}); the large dot and line show the average "
                f"difference and its 95% confidence interval.")
        return (f"{what} n = {result['n_pairs']} {f.id_col} values measured under both. Average difference "
                f"({f.a} minus {f.b}) = {result['gap']:.2f}, 95% CI [{result['low']:.2f}, {result['high']:.2f}] "
                f"(paired t), Cohen's d_z = {result['d']:.2f}.")
    if result.get("design") == "factor" and figure == "factor_panels":
        per = "; ".join(f"{f.factor_col} {p['level']}: {p['gap']:.2f} [{p['low']:.2f}, {p['high']:.2f}]"
                        for p in result["levels"])
        return (f"Each panel is one {f.factor_col}. " + ("Small dots are individual values; large dots" if show_points else "Dots")
                + f" show each group's average with its 95% confidence interval. Difference in averages "
                f"({f.a} minus {f.b}) with 95% CI (Welch's t), by {f.factor_col}: {per}.")
    if result.get("design") == "factor":
        result = result["pooled"]
    if figure == "dot_ci":
        marks = (f"Each small dot is one value of {f.measure}; large dots" if show_points else "Dots")
        marks += f" show the average for each {f.group_col}, and lines show 95% confidence intervals for those averages."
    else:
        marks = f"Bars show the average {f.measure} for each {f.group_col}."
    return (f"{marks} {f.a}: n = {result['n_a']}; {f.b}: n = {result['n_b']}. "
            f"Difference in averages ({f.a} minus {f.b}) = {result['gap']:.2f}, "
            f"95% CI [{result['low']:.2f}, {result['high']:.2f}] (Welch's t), Cohen's d = {result['d']:.2f}.")


# ---------- same subjects measured twice ----------

def paired_table(df: pd.DataFrame, f: Finding) -> tuple[pd.DataFrame, dict]:
    # one row per subject with their a and b values. subjects measured more than once in a
    # group are averaged; subjects missing either value are left out. both are reported.
    if not f.id_col or f.id_col not in df:
        raise ValueError("choose the column that names each subject (for example a patient or sample id).")
    d = df[[f.id_col, f.group_col, f.measure]].copy()
    d[f.measure] = pd.to_numeric(d[f.measure], errors="coerce")
    d = d.dropna()
    d["_g"], d["_id"] = d[f.group_col].astype(str), d[f.id_col].astype(str)
    d = d[d["_g"].isin([str(f.a), str(f.b)])]
    repeats = int(d.duplicated(["_id", "_g"]).sum())
    wide = d.groupby(["_id", "_g"])[f.measure].mean().unstack()
    for g in (str(f.a), str(f.b)):
        if g not in wide:
            wide[g] = np.nan
    both = wide.dropna(subset=[str(f.a), str(f.b)])
    info = {"repeats": repeats, "unmatched": int(len(wide) - len(both)), "n_ids": int(len(wide))}
    out = both[[str(f.a), str(f.b)]].reset_index().rename(columns={"_id": f.id_col})
    return out, info


def check_paired(df: pd.DataFrame, f: Finding) -> dict:
    # paired t: the 95% interval for the average within-subject difference (a minus b).
    # tea picks the paired t-test when each participant appears in both conditions.
    pairs, info = paired_table(df, f)
    if len(pairs) < 2:
        raise ValueError(f"we found only {len(pairs)} {f.id_col} with a value for both {f.a} and {f.b}. "
                         f"Check that '{f.id_col}' names the same subjects in both groups.")
    diff = pairs[str(f.a)].to_numpy(dtype=float) - pairs[str(f.b)].to_numpy(dtype=float)
    n = len(diff)
    gap = float(diff.mean())
    sd = float(diff.std(ddof=1))
    if sd == 0:
        low = high = gap
    else:
        half = stats.t.ppf(0.5 + LEVEL / 2, n - 1) * sd / np.sqrt(n)
        low, high = gap - half, gap + half
    dz = gap / sd if sd > 0 else float("nan")  # cohen's d_z: the average change in units of its own spread
    data_says = _direction(low, high)
    status = _status(f, data_says)
    xa, xb = pairs[str(f.a)].to_numpy(dtype=float), pairs[str(f.b)].to_numpy(dtype=float)
    # the same data checked as if the groups were separate, to show what pairing changes
    _, ulow, uhigh = welch_interval(xa, xb)
    unpaired = _direction(ulow, uhigh)
    ups = int((diff > 0).sum())
    detail = (f"Within each of the {n} {f.id_col} values, {f.a} minus {f.b}: average difference {gap:+.2f} "
              f"(95% confidence interval {low:+.2f} to {high:+.2f}, paired t). Gap size (Cohen's d_z) = {dz:+.2f}, "
              f"{size_label(dz)}. {ups} of {n} had a higher value for {f.a}.")
    if info["unmatched"]:
        detail += f" {info['unmatched']} {f.id_col} values were left out because they had only one of the two values."
    if info["repeats"]:
        detail += f" {info['repeats']} repeated measurements of the same {f.id_col} and group were averaged first."
    if unpaired != data_says:
        note = (f"Treating these as two separate groups would give a 95% interval of {ulow:+.2f} to {uhigh:+.2f}, "
                + ("which can't tell them apart: " if unpaired == "unclear" else "a different answer: ")
                + f"differences between {f.id_col} values hide the change within each one.")
    else:
        note = (f"Treating these as two separate groups gives the same direction here, but a wider interval "
                f"({ulow:+.2f} to {uhigh:+.2f}), because differences between {f.id_col} values add noise.")
    return {
        "finding": f, "design": "paired", "pairs": pairs, "pair_info": info,
        "mean_a": float(xa.mean()), "mean_b": float(xb.mean()), "n_a": n, "n_b": n, "n_pairs": n,
        "gap": gap, "low": float(low), "high": float(high), "d": dz, "size": size_label(dz),
        "data_says": data_says, "status": status, "small_n": n < SMALL_N,
        "headline": _headline(f, status, data_says, f"for the same {f.id_col}"),
        "message": message(f, data_says, gap, f"for the same {f.id_col}" if data_says != "unclear" else None),
        "detail": detail, "design_note": note,
    }


# ---------- another variable that may affect the result ----------

def level_label(v) -> str:
    # 1.0 -> "1", 0.5 -> "0.5", text stays as it is
    if isinstance(v, (int, float, np.number)) and not isinstance(v, bool):
        return f"{float(v):g}"
    return str(v)


def _level_order(values) -> list:
    # numeric-looking levels in numeric order (0.5, 1, 2), others alphabetically
    vals = sorted({level_label(v) for v in values})
    try:
        return sorted(vals, key=float)
    except ValueError:
        return vals


def check_by_factor(df: pd.DataFrame, f: Finding) -> dict:
    # the same welch check inside each level of another variable (dose, species, lab section),
    # plus the pooled check that ignores it, so students see what the variable changes.
    if not f.factor_col or f.factor_col not in df:
        raise ValueError("choose the other variable that might affect the result.")
    if f.factor_col in (f.group_col, f.measure):
        raise ValueError("the other variable must be a different column from your groups and your measurement.")
    levels = _level_order(df[f.factor_col].dropna())
    if len(levels) > MAX_FACTOR_LEVELS:
        raise ValueError(f"'{f.factor_col}' has {len(levels)} different values; we can check up to "
                         f"{MAX_FACTOR_LEVELS}. Choose a column with fewer levels (or group them first).")
    pooled_f = Finding(f.measure, f.group_col, f.a, f.b, f.direction)
    pooled = check(df, pooled_f)
    per, skipped = [], []
    for lv in levels:
        sub = df[df[f.factor_col].map(level_label) == lv]
        xa, xb = _values(sub, f.group_col, f.measure, f.a), _values(sub, f.group_col, f.measure, f.b)
        if len(xa) < 2 or len(xb) < 2:
            skipped.append(lv)
            continue
        gap, low, high = welch_interval(xa, xb)
        says = _direction(low, high)
        per.append({"level": lv, "gap": gap, "low": low, "high": high, "d": cohens_d(xa, xb),
                    "n_a": len(xa), "n_b": len(xb), "mean_a": float(xa.mean()), "mean_b": float(xb.mean()),
                    "data_says": says, "status": _status(f, says)})
    if not per:
        raise ValueError(f"no level of '{f.factor_col}' has at least 2 values for both {f.a} and {f.b}.")
    says = [p["data_says"] for p in per]
    clear = [s for s in says if s != "unclear"]
    if not clear:
        status = "unclear"
    elif len(clear) == len(says) and len(set(clear)) == 1:
        status = _status(f, clear[0])
    else:
        status = "depends"
    # simpson's paradox: every clear level points one way, the pooled data the other way
    reversal = bool(clear) and len(set(clear)) == 1 and pooled["data_says"] not in ("unclear", clear[0])
    masked = pooled["data_says"] == "unclear" and bool(clear)
    lines = [f"{f.factor_col} = {p['level']}: {f.a} minus {f.b} = {p['gap']:+.2f} (95% CI {p['low']:+.2f} to "
             f"{p['high']:+.2f}; n = {p['n_a']} and {p['n_b']}): " + _short(p["data_says"]) + "." for p in per]
    if skipped:
        lines.append(f"Not checked (fewer than 2 values in a group): {f.factor_col} = {', '.join(skipped)}.")
    if reversal:
        note = (f"Simpson's paradox: ignoring {f.factor_col}, the pooled data points the other way "
                f"({pooled['low']:+.2f} to {pooled['high']:+.2f}). The groups are mixed differently across {f.factor_col}.")
    elif masked:
        note = (f"Ignoring {f.factor_col}, the pooled data can't tell {f.a} and {f.b} apart "
                f"({pooled['low']:+.2f} to {pooled['high']:+.2f}). Checking within each {f.factor_col} shows a difference "
                f"the pooled comparison hides.")
    elif status == "depends":
        note = (f"The difference isn't the same at every {f.factor_col}, so a single pooled number "
                f"({pooled['gap']:+.2f}) would hide that it depends on {f.factor_col}.")
    else:
        note = f"Ignoring {f.factor_col} gives a similar answer here ({pooled['low']:+.2f} to {pooled['high']:+.2f})."
    return {
        "finding": f, "design": "factor", "levels": per, "skipped": skipped, "pooled": pooled,
        "reversal": reversal, "masked": masked,
        "mean_a": pooled["mean_a"], "mean_b": pooled["mean_b"], "n_a": pooled["n_a"], "n_b": pooled["n_b"],
        "gap": pooled["gap"], "low": pooled["low"], "high": pooled["high"], "d": pooled["d"], "size": pooled["size"],
        "data_says": clear[0] if status not in ("depends", "unclear") else status,
        "status": status, "small_n": min(min(p["n_a"], p["n_b"]) for p in per) < SMALL_N,
        "headline": _factor_headline(f, status, per),
        "message": _factor_message(f, status, per),
        "detail": " ".join(lines), "design_note": note,
    }


def _short(says: str) -> str:
    return {"higher": "higher", "lower": "lower", "unclear": "can't tell apart"}[says]


def _factor_headline(f, status, per):
    where = lambda says: ", ".join(p["level"] for p in per if p["data_says"] == says)
    claimed = f"{f.a} has a {f.direction} average {f.measure} than {f.b}" if f.direction else None
    if status in ("supported", "found"):
        d = per[0]["data_says"]
        return (f"Your data supports this at every {f.factor_col}: {claimed}." if status == "supported" else
                f"At every {f.factor_col}, {f.a} has a {d} average {f.measure} than {f.b}.")
    if status == "contradicted":
        d = per[0]["data_says"]
        return f"At every {f.factor_col}, your data shows the opposite: {f.a} has a {d} average {f.measure} than {f.b}."
    if status == "unclear":
        return f"Within each {f.factor_col}, your data can't tell {f.a} and {f.b} apart on average {f.measure} yet."
    parts = []
    for says in ("higher", "lower", "unclear"):
        if where(says):
            parts.append((f"{f.a} is {says}" if says != "unclear" else "they can't be told apart")
                         + f" at {f.factor_col} = {where(says)}")
    return f"It depends on {f.factor_col}: " + "; ".join(parts) + "."


def _factor_message(f, status, per):
    if status in ("supported", "found", "contradicted"):
        return f"{f.a} has a {per[0]['data_says']} average {f.measure} than {f.b} at every {f.factor_col}"
    if status == "unclear":
        return f"No clear difference in average {f.measure} between {f.a} and {f.b} at any {f.factor_col}"
    return f"The gap in average {f.measure} between {f.a} and {f.b} depends on {f.factor_col}"
