# PLOTWISE
<img width="250" alt="Project Logo" src="https://github.com/user-attachments/assets/6b67a22a-7266-4cbd-93c6-85b8910a9231" />


A CS 188 prototype that helps undergrad and early grad students pick the right figure for a research finding, and check that their data supports it.

You give it your data (CSV, Excel or LibreOffice, including messy lab workbooks) and **state your finding**, for example "chemistry majors have a lower average gpa than english majors". It asks **how the data was collected**, checks whether the data supports the finding with the matching method, then builds a figure around it. It explains **why the figure fits**, **why other figures were ruled out**, and **where each rule comes from**.

Figure choice is treated as a constraint satisfaction problem (an idea borrowed from Tea). Like Tea, which takes a hypothesis and a study design instead of a test name, the student's finding, the study design and the column types act as constraints. Hard constraints rule figures out (a line implies an order that majors don't have); soft constraints rank the rest by how visible they make the finding. Every explanation comes from the specific constraint that passed or failed, and every rule cites its source (a paper, our expert interview, or a team heuristic) in `sources.py`.

**Team:** Anusha Singhai, Dravya Jain, Mawaddah Ali
**Video:** _add link here_
**Python:** 3.12 or newer (numpy and scipy need it; tested on 3.13 and 3.14)

## setup
First check your Python version. It must be 3.12 or newer:
```
python3 --version
```
If it's older (macOS often ships 3.9), install the latest Python from https://www.python.org/downloads/ and use `python3.12` (or newer) in place of `python3` below.

```
git clone https://github.com/ucla-cs188-fall26/ai-fashion-users.git
cd ai-fashion-users
python3 -m venv venv
source venv/bin/activate        # windows: venv\Scripts\activate
pip install -r requirements.txt
```

## run
```
streamlit run app.py
```
The app opens at http://localhost:8501.

## core scenario 1: explore a messy lab workbook
*Persona: Maya, a second-year chemistry lab student who inherited a workbook from a previous student. She has no hypothesis yet; she wants to understand what is in the data and find a figure worth following up.*

`distillation_lab_example.xlsx` is a simulated lab workbook laid out like real ones: a title row, settings beside the table, two runs stacked in one sheet, a formula error, an impossible value, and calibration trials side by side.
1. upload the workbook. The app finds each table, tidies it, and lists every change it made
2. sheet **Column runs**, **Show change over time**, columns `Elapsed time (min)` and `xD (wt %)`: the app flags the 117.4% value and draws one line per run instead of averaging the runs together
3. same sheet, **Compare groups** with `table` and `xD (wt %)`: the app warns that readings taken one after another aren't independent and offers a slider to keep only the steady part
4. sheet **Calibration**, **Explore a relationship**, columns `Ethanol (wt %)` and `Refractive index`: fitted line with its equation, r with a 95% interval, a warning that the dots curve, and a curved fit
5. open "Why some other charts do not fit" to see what was ruled out and why

Workbooks often hold more than one kind of table per sheet (for example feed checks and GC samples, one of each per trial). The app splits them, stacks each kind across trials, and asks which one you want. For a relationship split by another column (one Arrhenius line per flow rate, one calibration per trial), it fits a line per group and reports each slope with its 95% interval.

## core scenario 2: check a finding about two groups
*Persona: an undergrad writing up a class survey who wants to show that chemistry majors have lower GPAs than english majors.*
1. pick `grades_by_major.csv` from the example dropdown
2. under "What do you want to show?" choose **Compare groups**, then pick the columns `major` and `gpa`
3. under **What do you think your data shows?**, pick `chemistry`, `has a lower average gpa than`, `english`
4. leave **How was this data collected?** on *Different subjects in each group*
5. the data supports the finding (gap -0.40, 95% CI -0.60 to -0.19). The figure shows every value plus each group's average and 95% interval, both groups highlighted, with the finding as the title and a suggested caption
6. open "How we checked this", "Where these rules come from", and "Why some other charts do not fit", then click **Download this figure as PNG**

Two more findings with the same data: `computer science` / `not sure` / `english` (the data can't tell them apart, and the title says so), and `english` / `has a lower average gpa than` / `chemistry` (the data shows the opposite, and the figure is titled with what the data actually shows).

## other examples: is my comparison fair? (study design)
*Persona: a biology undergrad writing a lab report. The same patients took both drugs, so comparing two separate groups would be wrong.*
1. pick `sleep_drug_student1908.csv`, choose **Compare groups**, then the columns `group` and `extra`
2. state the finding `2` / `has a higher average extra than` / `1`. As separate groups the data **can't tell them apart**, and the app points out that the same `ID` values appear in both groups
3. under **How was this data collected?** choose **The same subjects, measured in both groups** (`ID` is preselected)
4. the finding is now **supported** (average difference +1.58, 95% CI +0.70 to +2.46, a paired t-test, matching the original 1908 analysis). The note explains why the separate-groups check missed it, and the figure joins each patient's two values with a line

The same question with another variable that matters: `tooth_growth_vitamin_c.csv`, columns `supp` and `len`, finding `OJ` / `has a higher average len than` / `VC`. Pooled, the data can't tell them apart; the app says `dose` explains 70% of the variation. Choose **Something else might affect the result** and `dose`: OJ is higher at doses 0.5 and 1 but not at 2, shown as one panel per dose.

## real datasets to try
The `data/` folder also has six classic datasets from published studies (they ship with R, and their documentation describes the original analysis):
- `plant_growth_dobson1983.csv`: compare `trt2` vs `trt1` on `weight`
- `chick_weights_by_feed.csv`: compare `casein` vs `horsebean` on `weight`
- `insect_sprays_beall1942.csv`: compare spray `C` vs `A` on `count`
- `car_stopping_distance_1920s.csv`: relationship between `speed` and `dist`
- `sleep_drug_student1908.csv` and `tooth_growth_vitamin_c.csv`: study design (other examples: study design)

## evaluation
`python benchmarks/textbook.py` checks the tool against the documented analysis of each dataset (v2 agrees on all 6; v1 agreed on 3). `docs/evaluation.md` also covers a real lab workbook test and the plan for comparing with Gemini and ChatGPT.

## tests
```
pytest
```

## project layout
| file | what it does |
|---|---|
| `app.py` | streamlit ui, one function per step |
| `tables.py` | reads csv, xlsx and ods files; finds every table in messy sheets (merged cells, title lines, summary rows, repeated runs) and reports every change |
| `detect.py` | detects column types (categorical / numeric / date), applies type overrides, flags impossible values |
| `claims.py` | checks a stated finding: Welch's t for separate groups, paired t for the same subjects, per-level checks for another variable |
| `finding.py` | picks figures for a stated finding (hard + soft constraints) and the charts ruled out |
| `fit.py` | fitted line or curve for relationships: equation, slope and r with 95% intervals, curvature check, one line per group |
| `sources.py` | where every rule comes from |
| `rules.py` | the rule table and the `suggest()` engine for browsing by goal |
| `render.py` | turns a suggestion or a finding into an altair chart, plus png export |
| `data/` | sample datasets (regenerate with `python scripts/make_samples.py` and `python scripts/make_lab_workbook.py`) |
| `tests/` | unit and app-flow tests (`pytest`, 136 tests) |
| `benchmarks/` | textbook benchmark (see `docs/evaluation.md`) |
| `docs/design_decisions.md` | design decisions log |

Your data stays on the computer running the app: nothing is sent to ChatGPT or any other AI service. (If the app is hosted on a server, the data goes to that server.)
