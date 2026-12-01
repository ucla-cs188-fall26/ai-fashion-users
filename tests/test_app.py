from pathlib import Path
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parent.parent / 'app.py'


def start_comparison():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.selectbox[0].select('grades_by_major.csv').run()
    app.radio(key='goal').set_value('comparison')
    app.multiselect[0].set_value(['major', 'gpa']).run()
    return app


def test_comparison_workflow_revises_chart_and_keeps_choices():
    app = start_comparison()
    assert not app.exception
    assert [h.value for h in app.header][:4] == ['1. Your data', '2. What do you want to show?',
                                                  '3. Pick 1 or 2 columns', '4. Figures that fit']
    assert any(h.value == 'Bar chart' for h in app.subheader)
    app.radio(key='intent_grades_by_major.csv').set_value('variation').run()
    assert any(h.value == 'Box plot' for h in app.subheader)
    assert app.multiselect[0].value == ['major', 'gpa']
    app.radio(key='intent_grades_by_major.csv').set_value('individual').run()
    assert any(h.value == 'Strip (dot) plot' for h in app.subheader)
    assert not app.exception


def test_stated_finding_is_checked_and_drawn():
    app = start_comparison()
    app.selectbox(key='find_a_grades_by_major.csv').select('chemistry').run()
    app.selectbox(key='find_dir_grades_by_major.csv').select('lower').run()
    app.selectbox(key='find_b_grades_by_major.csv').select('english').run()
    assert not app.exception
    assert any('supports this' in s.value for s in app.success)
    assert any(h.value == '4. What your data says, and a figure for it' for h in app.header)
    assert any(h.value == 'Every value, with averages and 95% intervals' for h in app.subheader)


def test_comparing_two_measurements_routes_to_relationship():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.selectbox[0].select('grades_by_major.csv').run()
    app.radio(key='goal').set_value('comparison')
    app.multiselect[0].set_value(['gpa', 'study_hours_per_week']).run()
    assert not app.exception
    assert any('relationship' in i.value for i in app.info)
    assert any(h.value == 'Scatter plot' for h in app.subheader)


def test_redirects_and_new_combinations():
    from app import redirect_goal
    from rules import suggest
    col = lambda n, t: {"name": n, "type": t, "n_unique": 6, "n_rows": 60, "min": 0.0}
    assert redirect_goal("relationship", [col("major", "categorical"), col("gpa", "numeric")]) == "comparison"
    assert redirect_goal("comparison", [col("month", "date"), col("temp", "numeric")]) == "trend"
    assert redirect_goal("distribution", [col("a", "numeric"), col("b", "numeric")]) == "relationship"
    assert redirect_goal("comparison", [col("major", "categorical"), col("gpa", "numeric")]) == "comparison"
    figs = lambda cols, goal: [s["figure"] for s in suggest(cols, goal)["suggested"]]
    assert figs([col("a", "categorical"), col("b", "categorical")], "relationship") == ["stacked_bar"]
    assert "bar" in figs([col("major", "categorical")], "distribution")
    assert figs([col("day", "date")], "trend") == ["line"]


def pick_finding(app, src, a, direction, b):
    app.selectbox(key=f'find_a_{src}').select(a).run()
    app.selectbox(key=f'find_dir_{src}').select(direction).run()
    app.selectbox(key=f'find_b_{src}').select(b).run()
    return app


def test_same_subjects_are_spotted_and_checked_as_pairs():
    src = 'sleep_drug_student1908.csv'
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.selectbox[0].select(src).run()
    app.radio(key='goal').set_value('comparison')
    app.multiselect[0].set_value(['group', 'extra']).run()
    pick_finding(app, src, '2', 'higher', '1')
    assert any("same 'ID'" in i.value for i in app.info)
    assert any("can't tell" in w.value for w in app.warning)
    app.radio(key=f'design_{src}').set_value('paired').run()
    assert not app.exception
    assert any('supports this' in s.value for s in app.success)
    assert any(h.value == "Each ID's two values, joined" for h in app.subheader)


def test_another_variable_is_suggested_and_checked_per_level():
    src = 'tooth_growth_vitamin_c.csv'
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.selectbox[0].select(src).run()
    app.radio(key='goal').set_value('comparison')
    app.multiselect[0].set_value(['supp', 'len']).run()
    pick_finding(app, src, 'OJ', 'higher', 'VC')
    assert any("'dose' explains" in i.value for i in app.info)
    app.radio(key=f'design_{src}').set_value('factor').run()
    assert not app.exception
    assert any('depends on dose' in w.value for w in app.warning)
    assert any(h.value == 'One panel per dose' for h in app.subheader)


def test_lab_workbook_flags_impossible_values_and_splits_runs():
    src = 'distillation_lab_example.xlsx'
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.selectbox[0].select(src).run()
    app.selectbox(key=f'sheet_{src}').select('Column runs').run()
    assert any('2 times' in m.value for m in app.markdown)
    app.radio(key='goal').set_value('trend')
    app.multiselect[0].set_value(['Elapsed time (min)', 'xD (wt %)']).run()
    assert any("can't be right" in w.value for w in app.warning)
    next(c for c in app.checkbox if 'time_confirm' in c.key).check().run()
    assert any("one line per table" in w.value for w in app.warning)
    assert not app.exception


def test_calibration_curve_gets_a_fit_and_a_curvature_warning():
    src = 'distillation_lab_example.xlsx'
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.selectbox[0].select(src).run()
    app.selectbox(key=f'sheet_{src}').select('Calibration').run()
    app.radio(key='goal').set_value('relationship')
    app.multiselect[0].set_value(['Ethanol (wt %)', 'Refractive index']).run()
    assert any('increases with' in s.value for s in app.success)
    assert any('dots curve' in w.value for w in app.warning)
    assert any('Fitted curve' in c.value for c in app.caption)
    assert not app.exception


def test_time_ordered_readings_get_a_caution_and_a_steady_state_filter():
    src = 'distillation_lab_example.xlsx'
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.selectbox[0].select(src).run()
    app.selectbox(key=f'sheet_{src}').select('Column runs').run()
    app.radio(key='goal').set_value('comparison')
    app.multiselect[0].set_value(['table', 'xD (wt %)']).run()
    s = f'{src} / Column runs'
    pick_finding(app, s, 'run 2: reflux ratio 1.5', 'higher', 'run 1: reflux ratio 0.5')
    assert any('one after another' in w.value for w in app.warning)
    slider = next(x for x in app.slider if 'steady' in x.key)
    slider.set_value((20.0, slider.value[1])).run()
    assert any(c.value.startswith('Using 16 of 24 rows') for c in app.caption)
    assert any('supports this' in x.value for x in app.success)
    assert not app.exception


def test_factor_hints_skip_measurements_that_just_repeat_values():
    import pandas as pd
    from app import factor_candidates
    d = pd.DataFrame({'run': ['a'] * 6 + ['b'] * 6, 'purity': [60, 62, 64, 70, 72, 74, 50, 52, 54, 60, 62, 64],
                      'ri_reading': [1.34, 1.34, 1.35, 1.35, 1.36, 1.36, 1.33, 1.33, 1.34, 1.34, 1.35, 1.35],
                      'condenser': ['50%', '50%', '50%', '75%', '75%', '75%'] * 2})
    names = [c for c, _ in factor_candidates(d, 'run', 'purity', 'a', 'b')]
    assert names == ['condenser']
