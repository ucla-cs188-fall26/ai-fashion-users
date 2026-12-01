# a straight-line fit for two measurements: slope, intercept, r with its 95% interval, and a
# check for curvature. calibration curves and "x increases with y" findings both need these
# numbers, not just a cloud of dots.
import numpy as np
from scipy import stats

LEVEL = 0.95
CURVE_GAIN = 0.5  # a curve counts as clearly better when it removes half of the line's leftover error


def linear_fit(x, y) -> dict:
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = ~(np.isnan(x) | np.isnan(y))
    x, y = x[keep], y[keep]
    n = len(x)
    if n < 3 or np.ptp(x) == 0:
        raise ValueError("a line needs at least 3 rows with different values on the x-axis.")
    res = stats.linregress(x, y)
    r = float(res.rvalue)
    # 95% interval for r via fisher's z (needs n > 3)
    if n > 3 and abs(r) < 1:
        z, se = np.arctanh(r), 1 / np.sqrt(n - 3)
        zc = stats.norm.ppf(0.5 + LEVEL / 2)
        r_low, r_high = float(np.tanh(z - zc * se)), float(np.tanh(z + zc * se))
    else:
        r_low = r_high = r
    # does a curve fit much better? compare leftover error of a line and a quadratic
    line_sse = float(np.sum((y - (res.intercept + res.slope * x)) ** 2))
    curved = False
    if n >= 6 and line_sse > 0:
        quad = np.polyfit(x, y, 2)
        quad_sse = float(np.sum((y - np.polyval(quad, x)) ** 2))
        curved = quad_sse < (1 - CURVE_GAIN) * line_sse
    says = "increases" if r_low > 0 else "decreases" if r_high < 0 else "unclear"
    slope, icpt = float(res.slope), float(res.intercept)
    # 95% interval for the slope: t with n - 2 degrees of freedom (what excel's LINEST + TINV give)
    tcrit = float(stats.t.ppf(0.5 + LEVEL / 2, n - 2))
    slope_se, icpt_se = float(res.stderr), float(res.intercept_stderr)
    return {
        "slope_se": slope_se, "slope_low": slope - tcrit * slope_se, "slope_high": slope + tcrit * slope_se,
        "intercept_se": icpt_se, "intercept_low": icpt - tcrit * icpt_se, "intercept_high": icpt + tcrit * icpt_se,
        "n": n, "slope": slope, "intercept": icpt, "r": r, "r_low": r_low, "r_high": r_high,
        "r2": r * r, "p": float(res.pvalue), "curved": curved, "says": says,
        "predict": lambda v: icpt + slope * v,
    }


def _num(v: float) -> str:
    return f"{v:.4g}"


def describe(fit: dict, xname: str, yname: str) -> dict:
    # plain-language text for the ui and the figure caption
    sign = "+" if fit["slope"] >= 0 else "-"
    equation = (f"Fitted line: {yname} = {_num(fit['intercept'])} {sign} {_num(abs(fit['slope']))} × {xname} "
                f"(R² = {fit['r2']:.3f}, n = {fit['n']}). Slope 95% CI: {_num(fit['slope_low'])} to "
                f"{_num(fit['slope_high'])}")
    if fit["says"] == "unclear":
        verdict = (f"The data can't tell whether {yname} goes up or down with {xname} "
                   f"(r = {fit['r']:.2f}, 95% interval {fit['r_low']:.2f} to {fit['r_high']:.2f} includes zero).")
    else:
        verdict = (f"{yname} {fit['says']} with {xname}: r = {fit['r']:.2f} "
                   f"(95% interval {fit['r_low']:.2f} to {fit['r_high']:.2f}).")
    curve = (f"Heads up: the dots curve. A curve fits much better than a straight line, so the line's equation "
             f"is only a rough summary; for a calibration curve, fit a curve or use only the straight part."
             if fit["curved"] else None)
    return {"equation": equation, "verdict": verdict, "curve": curve}


def quadratic_fit(x, y) -> dict:
    # y = c0 + c1 x + c2 x², for curved calibration data. no r here: r describes straight lines.
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = ~(np.isnan(x) | np.isnan(y))
    x, y = x[keep], y[keep]
    if len(x) < 4 or len(np.unique(x)) < 3:
        raise ValueError("a curve needs at least 4 rows and 3 different x values.")
    c2, c1, c0 = (float(v) for v in np.polyfit(x, y, 2))
    pred = c0 + c1 * x + c2 * x ** 2
    r2 = 1 - float(np.sum((y - pred) ** 2)) / float(np.sum((y - y.mean()) ** 2))
    return {"n": len(x), "coef": (c0, c1, c2), "r2": r2, "predict": lambda v: c0 + c1 * v + c2 * v * v}


def describe_curve(fit: dict, xname: str, yname: str) -> dict:
    c0, c1, c2 = fit["coef"]
    s = lambda v: ("+ " if v >= 0 else "- ") + _num(abs(v))
    equation = (f"Fitted curve: {yname} = {_num(c0)} {s(c1)} × {xname} {s(c2)} × {xname}² "
                f"(R² = {fit['r2']:.4f}, n = {fit['n']})")
    return {"equation": equation, "verdict": None, "curve": None}


def fits_by_group(df, x, y, group) -> list[dict]:
    # one straight line per group (run, trial, condition), e.g. one arrhenius line per flow rate
    out = []
    for g, sub in df[[x, y, group]].dropna().groupby(group, sort=True):
        try:
            f = linear_fit(sub[x], sub[y])
        except ValueError:
            continue
        out.append({"group": str(g), **f})
    return out


def fits_table(fits: list[dict], group: str):
    # rows for the ui: slope with its 95% interval, intercept, r², n
    import pandas as pd
    if not fits:
        return pd.DataFrame()
    narrow = min(f["n"] for f in fits) <= 4
    return pd.DataFrame([{
        group: f["group"], "slope": f"{_num(f['slope'])}",
        "slope 95% CI": f"{_num(f['slope_low'])} to {_num(f['slope_high'])}",
        "intercept": _num(f["intercept"]), "R²": f"{f['r2']:.3f}", "n": f["n"]} for f in fits]), narrow
