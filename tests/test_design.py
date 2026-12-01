# study design: same subjects twice (paired) and another variable (checked within each level)
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from claims import Finding, caption, check
from finding import suggest_for_finding
from render import render_finding

DATA = Path(__file__).resolve().parent.parent / "data"


def sleep():
    d = pd.read_csv(DATA / "sleep_drug_student1908.csv")
    d["group"] = d["group"].astype(str)
    return d


def test_paired_matches_scipy_and_fixes_the_benchmark_failure():
    d = sleep()
    r = check(d, Finding("extra", "group", "2", "1", "higher", design="paired", id_col="ID"))
    ref = stats.ttest_rel(d[d.group == "2"].sort_values("ID").extra, d[d.group == "1"].sort_values("ID").extra)
    ci = ref.confidence_interval()
    assert r["low"] == pytest.approx(ci.low) and r["high"] == pytest.approx(ci.high)
    assert r["status"] == "supported"
    # the same data as separate groups can't tell them apart, and we say so
    assert check(d, Finding("extra", "group", "2", "1", "higher"))["status"] == "unclear"
    assert "can't tell them apart" in r["design_note"]


def test_paired_reports_unmatched_and_repeated_subjects():
    d = pd.DataFrame({"id": [1, 2, 3, 1, 2, 4, 4], "t": ["pre"] * 3 + ["post"] * 4, "y": [1, 2, 3, 2, 3, 9, 11.0]})
    d.loc[len(d)] = [1, "pre", 1.0]  # subject 1 measured twice before
    r = check(d, Finding("y", "t", "post", "pre", design="paired", id_col="id"))
    assert r["n_pairs"] == 2
    assert r["pair_info"]["unmatched"] == 2  # subject 3 (no post) and 4 (no pre)
    assert r["pair_info"]["repeats"] == 2  # subject 4 twice after, subject 1 twice before
    assert "left out" in r["detail"] and "averaged" in r["detail"]


def test_paired_needs_an_id_column_that_matches():
    d = sleep()
    with pytest.raises(ValueError):
        check(d, Finding("extra", "group", "2", "1", design="paired"))
    d["row"] = range(len(d))
    with pytest.raises(ValueError, match="only 0"):
        check(d, Finding("extra", "group", "2", "1", design="paired", id_col="row"))


def test_factor_matches_welch_within_each_dose():
    tg = pd.read_csv(DATA / "tooth_growth_vitamin_c.csv")
    r = check(tg, Finding("len", "supp", "OJ", "VC", "higher", design="factor", factor_col="dose"))
    assert [p["level"] for p in r["levels"]] == ["0.5", "1", "2"]
    for p, dose in zip(r["levels"], [0.5, 1.0, 2.0]):
        sub = tg[tg.dose == dose]
        ref = stats.ttest_ind(sub[sub.supp == "OJ"].len, sub[sub.supp == "VC"].len, equal_var=False)
        assert p["low"] == pytest.approx(ref.confidence_interval().low)
    assert [p["data_says"] for p in r["levels"]] == ["higher", "higher", "unclear"]
    assert r["status"] == "depends" and r["masked"]
    assert "dose = 2" in r["headline"]


def test_simpsons_paradox_is_named():
    # treatment looks worse overall only because it was given mostly in the harder condition
    rng = np.random.default_rng(1)
    rows = []
    for cond, base, n_t, n_c in [("easy", 80, 5, 40), ("hard", 40, 40, 5)]:
        rows += [("treat", cond, base + 5 + rng.normal(0, 2)) for _ in range(n_t)]
        rows += [("control", cond, base + rng.normal(0, 2)) for _ in range(n_c)]
    d = pd.DataFrame(rows, columns=["arm", "condition", "score"])
    r = check(d, Finding("score", "arm", "treat", "control", "higher", design="factor", factor_col="condition"))
    assert r["status"] == "supported" and r["reversal"]
    assert r["pooled"]["data_says"] == "lower"
    assert "Simpson" in r["design_note"]


def test_factor_rejects_bad_columns():
    tg = pd.read_csv(DATA / "tooth_growth_vitamin_c.csv")
    with pytest.raises(ValueError):
        check(tg, Finding("len", "supp", "OJ", "VC", design="factor", factor_col="supp"))
    tg["many"] = range(len(tg))
    with pytest.raises(ValueError, match="different values"):
        check(tg, Finding("len", "supp", "OJ", "VC", design="factor", factor_col="many"))


def test_design_figures_and_captions_render():
    d = sleep()
    r = check(d, Finding("extra", "group", "2", "1", "higher", design="paired", id_col="ID"))
    plan = suggest_for_finding(r, 2)
    assert [s["figure"] for s in plan["suggested"]] == ["paired_lines", "paired_diff"]
    for s in plan["suggested"]:
        assert render_finding(d, r, s["figure"]).to_dict()
        assert "paired t" in caption(r, s["figure"], True)
    tg = pd.read_csv(DATA / "tooth_growth_vitamin_c.csv")
    r = check(tg, Finding("len", "supp", "OJ", "VC", design="factor", factor_col="dose"))
    plan = suggest_for_finding(r, 2)
    assert [s["figure"] for s in plan["suggested"]] == ["factor_panels", "dot_ci"]
    assert len(render_finding(tg, r, "factor_panels", show_points=True).to_dict()["hconcat"]) == 3
    assert render_finding(tg, r, "dot_ci").to_dict()
    assert "by dose" in caption(r, "factor_panels", True)
    assert any("pooled" in x["label"].lower() for x in plan["ruled_out"])
