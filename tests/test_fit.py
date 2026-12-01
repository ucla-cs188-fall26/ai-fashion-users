# fitted lines, curvature, impossible values, and large files
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from detect import detect_columns, impossible_values
from fit import describe, linear_fit, quadratic_fit
from render import render, to_png

DATA = Path(__file__).resolve().parent.parent / "data"


def test_linear_fit_matches_scipy_and_reads_as_a_sentence():
    cars = pd.read_csv(DATA / "car_stopping_distance_1920s.csv")
    fit = linear_fit(cars.speed, cars.dist)
    ref = stats.linregress(cars.speed, cars.dist)
    assert fit["slope"] == pytest.approx(ref.slope) and fit["r"] == pytest.approx(ref.rvalue)
    assert fit["r_low"] < fit["r"] < fit["r_high"]
    text = describe(fit, "speed", "dist")
    assert text["verdict"].startswith("dist increases with speed")
    assert fit["curved"] is False


def test_curvature_is_flagged_and_a_curve_is_offered():
    x = np.arange(0, 100, 5.0)
    y = 1.3325 + 0.0007 * x - 0.000004 * x ** 2
    fit = linear_fit(x, y)
    assert fit["curved"] and describe(fit, "x", "y")["curve"]
    q = quadratic_fit(x, y)
    assert q["r2"] == pytest.approx(1.0) and q["coef"][2] == pytest.approx(-0.000004)


def test_no_relationship_is_unclear():
    rng = np.random.default_rng(0)
    fit = linear_fit(rng.normal(size=30), rng.normal(size=30))
    assert fit["says"] == "unclear"
    with pytest.raises(ValueError):
        linear_fit([1, 1, 1], [1, 2, 3])


def test_impossible_values_by_column_name():
    assert impossible_values(pd.Series([50, 120.0, -1.5]), "purity (wt %)")["n"] == 2
    assert impossible_values(pd.Series([0.2, -2.5]), "xD mol fraction")["n"] == 1
    assert impossible_values(pd.Series([3500, -10]), "Body Mass (g)")["n"] == 1
    assert impossible_values(pd.Series([-5, 140]), "growth (%)") is None  # changes can be negative or >100
    assert impossible_values(pd.Series([-5, 140]), "score") is None
    assert impossible_values(pd.Series([5, 50]), "yield (%)") is None


def test_few_distinct_numbers_are_flagged_as_codes():
    cols = {c["name"]: c for c in detect_columns(pd.DataFrame({"wt": list(range(10, 100, 10)) * 2, "ri": np.linspace(1.33, 1.36, 18)}))}
    assert cols["wt"]["type"] == "categorical" and cols["wt"]["numeric_codes"]
    assert not cols["ri"]["numeric_codes"]


def test_more_than_5000_rows_render():
    rng = np.random.default_rng(0)
    big = pd.DataFrame({"carat": rng.uniform(0.2, 3, 20000)})
    big["price"] = big.carat * 4000 + rng.normal(0, 500, len(big))
    assert to_png(render(big, {"figure": "scatter", "x": "carat", "y": "price"}), scale=1)


def test_one_line_per_run():
    d = pd.DataFrame({"min": [0, 5, 10] * 2, "purity": [40, 60, 70, 50, 75, 85], "run": ["a"] * 3 + ["b"] * 3})
    spec = render(d, {"figure": "line", "x": "min", "y": "purity", "color": "run", "agg": "mean"}).to_dict()
    assert spec["encoding"]["color"]["field"] == "run"


def test_slope_interval_and_per_group_fits_match_a_textbook_arrhenius_analysis():
    # simulated arrhenius data: ln(r) = ln(A) - Ea / (R T), Ea = 70 and 55 kJ/mol, with small noise.
    # the slope interval must equal t(0.975, n - 2) * SE, which is what excel's LINEST + TINV report.
    from scipy import stats
    from fit import fits_by_group
    R = 0.008314
    inv_t = np.array([1 / (t + 273.15) for t in (150, 170, 190, 210)])
    noise = np.array([0.03, -0.02, 0.01, -0.02])
    d = pd.DataFrame({"inv_T": np.concatenate([inv_t, inv_t]),
                      "ln_r": np.concatenate([-2 - 70 / R * inv_t + noise, -5 - 55 / R * inv_t - noise]),
                      "condition": ["A"] * 4 + ["B"] * 4})
    fits = {f["group"]: f for f in fits_by_group(d, "inv_T", "ln_r", "condition")}
    assert -R * fits["A"]["slope"] == pytest.approx(70, abs=1.5)
    assert -R * fits["B"]["slope"] == pytest.approx(55, abs=1.5)
    ref = stats.linregress(inv_t, d.ln_r[:4])
    assert fits["A"]["slope_high"] - fits["A"]["slope"] == pytest.approx(stats.t.ppf(0.975, 2) * ref.stderr)


def test_fitted_line_per_group_renders():
    from fit import fits_by_group
    d = pd.DataFrame({"x": [1, 2, 3, 4] * 2, "y": [2, 4, 6, 8, 1, 2, 3, 4.5], "g": ["a"] * 4 + ["b"] * 4})
    fits = fits_by_group(d, "x", "y", "g")
    spec = render(d, {"figure": "scatter", "x": "x", "y": "y", "color": "g", "fits": fits}).to_dict()
    assert len(spec["layer"]) == 2
