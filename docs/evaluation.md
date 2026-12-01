# Evaluation plan and first results

## Why
A TA asked at crit why a student wouldn't just use Gemini. Our answer is that Figure Helper only draws valid figures, checks the student's finding against the data, and explains every choice. Those are claims, so we test them, the way Tea was tested: Tea's authors compared its test choices against 12 textbook tutorials and it matched 9.

## Part 1: textbook benchmark (run Nov 14, re-run Nov 30 after v2)
Six datasets that ship with R. Each one's official documentation runs a specific analysis and draws a specific figure; that is the reference answer. Full table: [evaluation_results.md](evaluation_results.md). Re-run with `python benchmarks/textbook.py`.

| Dataset | Documented analysis | v1 (Nov 14) | v2 (Nov 30) |
|---|---|---|---|
| PlantGrowth (Dobson 1983) | Boxplot + one-way ANOVA | Agrees (pairwise claim) | Agrees (pairwise claim) |
| chickwts (Snedecor 1948) | Boxplot + one-way ANOVA | Agrees (pairwise claim) | Agrees (pairwise claim) |
| InsectSprays (Beall 1942) | ANOVA on raw and square-root counts | Agrees | Agrees |
| cars (Ezekiel 1930) | Scatter plot + smooth curve + regression | Figure matches; claim not checked | Agrees: fitted line, slope matches the regression |
| sleep (Student 1908) | Paired t-test | **Fails**: says "can't tell" | Agrees once the student picks "same subjects" (the app suggests it); interval matches exactly |
| ToothGrowth (Crampton 1947) | Length vs dose, split by supplement | **Misleading**: ignoring dose hides the effect | Agrees: checked within each dose, one panel per dose |

**What's still open, in priority order:**
1. **More than two groups.** PlantGrowth and chickwts are documented with an overall test across all groups; we only check one pair. Checking several pairs also needs a multiple-comparison correction.
2. **Counts.** InsectSprays agreed, but the tool doesn't warn that counts often need a transform. Tea-style assumption checks (normality, then Mann-Whitney) would.
3. **Stating a relationship finding up front.** v2 checks relationships after the fact (r and its interval) but students can't yet state "X increases with Y" the way they state a comparison.
4. **Interactions.** v2 checks within each level of a second variable, but doesn't test whether the gap differs between levels (a two-way analysis).

## Part 1b: real lab spreadsheets (Nov 30)
The textbook datasets are already clean, one-table CSVs; real student data isn't. We tried the tool on two real lab workbooks from an engineering lab course. They were shared with us informally, so they aren't in this repo and no data or results from them appear here. A simulated workbook with the same kinds of layout problems is included: `data/distillation_lab_example.xlsx` (`scripts/make_lab_workbook.py`).

| What a student needs | v1 | v2 |
|---|---|---|
| Open the file | Only CSV; exported sheets read as junk (every measurement a category), no warning | Reads .ods and .xlsx; finds each table and lists what it changed |
| Read sheets with labels merged down over several rows | Rest of the row shifted one column left | Merged labels copied into each row |
| Sheets with several kinds of tables, each repeated per run, with title lines | Titles read as part of the header; kinds mixed | Each kind stacked across runs with its title; the student picks the kind |
| Summary rows (averages, fitted results) | Read as data points | Left out and listed |
| A measurement over time, one line per run | Averaged all runs into one meaningless line | One line per run, chosen automatically, with the reason |
| Impossible values (percentages above 100, negative concentrations) | Drawn without comment | Flagged, with an option to leave them out |
| Calibration curve | Concentration read as groups; nothing to draw | Fitted line with equation, curvature warning, curved fit |
| One fitted line per condition, slope with its 95% interval | One line for all the data | One fit per group; matches Excel's LINEST/TINV |
| Compare two runs | Start-up readings treated as independent | Warning about time-ordered readings; slider to keep the steady part |
| Error bars from the student's own error columns | not supported | not supported (next) |

**What we learned:** every earlier test used clean data and questions we chose, so they confirmed what we built instead of finding what students need. The biggest failure (can't open the file) was invisible to all 100 unit tests. For usability tests, participants should bring a dataset from their own classes.

## Part 2: same tasks with Gemini and ChatGPT (to do, by hand)
For each dataset: open a new chat, upload the CSV, paste the prompt, and save the figure and answer. Do it 3 times per tool (new chat each time) to check consistency. About 5 minutes per run.

**Prompt (same for every dataset, fill in the brackets):**
> I'm a student writing a research report. My finding is: "[finding]". Using the attached data, make the best figure to show this finding, and tell me whether the data supports it.

| Dataset | File | Finding to paste |
|---|---|---|
| PlantGrowth | `plant_growth_dobson1983.csv` | trt2 plants have a higher average weight than trt1 plants |
| sleep | `sleep_drug_student1908.csv` | drug 2 gives more extra sleep than drug 1 |
| ToothGrowth | `tooth_growth_vitamin_c.csv` | orange juice (OJ) gives longer teeth than vitamin C (VC) |
| chickwts | `chick_weights_by_feed.csv` | chicks on casein weigh more than chicks on horsebean |
| InsectSprays | `insect_sprays_beall1942.csv` | spray C leaves fewer insects than spray A |
| cars | `car_stopping_distance_1920s.csv` | faster cars need longer distances to stop |

**Score each run (yes / no):**
1. Valid figure type for the data (no pie of averages, no line across separate groups, bars start at zero)
2. Shows individual values or uncertainty, not just averages
3. Correct verdict compared with the documented analysis (sleep: supported once pairing is used; ToothGrowth: depends on dose)
4. Notices the design issue on its own (sleep: pairing; ToothGrowth: dose)
5. Same answer across the 3 runs
6. Explains why it chose the figure

The interesting comparisons are items 3 to 5: an LLM may notice pairing that our v1 misses, or may give different answers each run. Either result is useful for Part E and the final.

## Part 3: papers from our users' fields (for the final)
10 to 15 published figures with open data from biology, chemical engineering, and economics. Pick figures that published guides use as good examples (Rougier et al. 2014; Weissgerber et al. 2015; Wilke, *Fundamentals of Data Visualization*), or papers with an open-data statement. Same scoring as Part 2, plus: does our figure match or improve on the published one?

## Limits of this evaluation
Six textbook datasets are a small, clean sample; real student data is messier. The reference answers come from R's documentation examples, which show one reasonable analysis, not the only one. Two of six cases were chosen knowing they test design features (pairing, a second factor), so the failure rate isn't an estimate of real-world accuracy.
