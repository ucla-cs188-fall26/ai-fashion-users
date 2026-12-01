# Design decisions

## 1. Goal is a fixed list of 5 options, not free text
- **Decision:** students choose comparison, trend, distribution, relationship, or part-to-whole with radio buttons. Each option has a one-line plain-language description.
- **Alternative rejected:** a free-text "describe your finding" box parsed by an LLM.
- **Why:** each goal maps straight to constraints in `rules.py`, so suggestions and explanations stay predictable and testable. Students we interviewed already knew what they wanted to show, so naming it from a short list is easy, and the list removes any risk of the system misreading their intent. (Free text is still a possible stretch feature, with the list as a fallback.)

## 2. Show ruled-out figures with reasons
- **Decision:** every result includes an expander called "figures we ruled out and why". It lists common figures that don't fit, each with a reason tied to the student's data (for example, "14 slices is too many...").
- **Alternative rejected:** showing only the top suggestion.
- **Why:** this serves design goal 2 (explain the choice so students build intuition). Interviewees made several figures and compared them by eye; seeing why the alternatives fail replaces that trial and error. To avoid clutter, a figure from an unrelated goal appears only when it is a *common wrong choice* for the data, such as a pie chart for comparison or a line chart across categories.

## 3. Rules are written by hand in Python
- **Decision:** each figure is a `Rule` in `rules.py` with a fit function, hard constraints, and soft constraints. The engine loops over the rules and sorts the suggestions by score.
- **Alternative rejected:** a constraint solver such as Draco's answer set programming approach.
- **Why:** the rule set is small, so plain Python is faster to build and easier for the whole team to read in one quarter. Each explanation string sits right next to the constraint that produces it, so the "why" can't drift from the logic.

## 4. Users can override detected column types
- **Decision:** step 2 shows the detected type for each selected column, and the student can change it from a dropdown.
- **Alternative rejected:** fully automatic detection.
- **Why:** numeric codes such as year 1-4 or ratings 1-5 are often really categories, and the reverse also happens. A wrong type produces wrong suggestions. The rules also point students to this control: a line chart ruled out for a category column says "change its type to date or numeric in step 2".

## 5. Ask what a group comparison should emphasize
- **Decision:** ask whether the user wants typical values, variation, or individual observations. Prioritize bars, boxes, or dots respectively, subject to the existing data constraints. Offer mean or median explicitly for summaries.
- **Alternative:** always rank average bars first.
- **Reason:** the same variables can support different messages. This implements the goal-plus-data matching insight without an external AI service. The precise ranking weights are implementation judgments, not validated research findings.

## 6. Guide the task and explain tradeoffs
- **Decision:** provide three named stages, persistent controls, one selected chart preview, and separate explanations for fit, emphasis, and limitations. Keep alternatives and exclusions available without rendering every chart at once.
- **Alternative:** a long page containing every chart and download button.
- **Reason:** support independent walkthroughs and design goal 2 while reducing competing actions. Whether this improves usability remains to be evaluated with real participants.

## 7. The student states their finding, not just a goal category
- **Decision:** for comparisons, the student picks group A, a direction (higher / lower / not sure), and group B. The figure is built around that finding.
- **Alternative rejected:** asking only for the goal category (comparison, trend, ...), as in decision 1.
- **Why:** one participant said "I did know what I wanted to show. I just didn't know how to make it show it though." Our expert's first question was "what are you comparing?" Tea works the same way: it takes a hypothesis, not a test name. Pickers instead of free text keep it predictable (same reasoning as decision 1). "Not sure" lets students who don't know the direction still get an answer.

## 8. Check the finding against the data before drawing it
- **Decision:** a 95% Welch's t confidence interval for the gap in averages plus Cohen's d, reported as a plain-language verdict (supported / opposite / can't tell apart yet) with the numbers underneath.
- **Alternatives rejected:** (a) a bootstrap percentile interval, our first version; (b) full Tea-style test selection for this prototype.
- **Why:** Welch's t is one of the tests Tea selects among and doesn't assume equal variances. "The interval excludes zero" is exactly a two-sided Welch test at 0.05. We dropped the bootstrap because the percentile interval is too narrow for small samples (Hesterberg 2015, The American Statistician), and student datasets are often small. Tea reports effect sizes and recommends focusing on them, so we show d. We report the gap and its uncertainty rather than a pass/fail stamp so the tool doesn't encourage fishing for significance. Tea-style assumption checks (normality, then Mann-Whitney when needed) are planned for the final.

## 9. Show every value, with averages and 95% intervals, before bars
- **Decision:** for a finding about a continuous measure, the first figure shows each individual value as a small dot, plus each group's average and 95% confidence interval. A bar chart of averages stays available as a familiar alternative, with its limits stated.
- **Alternative rejected:** bars of averages first (our first version picked bars when the gap was large).
- **Why:** bar graphs of averages hide the distribution of continuous data, and many different datasets produce the same bars; research guides recommend showing individual values, especially for small samples (Weissgerber et al. 2015, PLOS Biology). Position on a common scale is the most accurately read encoding (Cleveland & McGill 1984), and unlike bars it doesn't need a zero baseline (Correll et al. 2020). The two groups sit side by side because arrangement steers which comparison people make (Xiong et al. 2021), and only they are colored (color with purpose: Rougier et al. 2014).

## 10. A baseline style for every figure, from published guides
- **Decision:** color-blind-safe palette (Wong 2011), color used only for the groups that matter and everything else gray, light gridlines and no decoration, fonts larger than library defaults, sentence-case titles, readable axis labels, and a ready-to-use caption that says what the marks and error bars show and gives n per group.
- **Alternative rejected:** charting-library defaults.
- **Why:** "Ten Simple Rules for Better Figures" (Rougier et al. 2014): identify the message, don't trust defaults, use color effectively, avoid chartjunk, and captions are not optional. Error bars must say what they show (Cumming & Finch 2005).

## 11. Removed an unsupported rule
- **Decision:** removed the rule "no bars when one average is negative and the other positive".
- **Why:** bars measured from zero encode negative and positive values correctly; no source supports that rule. Every rule left in the code cites a paper, our expert interview, or is labeled as a team heuristic.

## 12. One scrolling page with numbered steps
- **Decision:** go back to Anusha's original layout: steps 1-4 on one scrolling page, Streamlit's default look, a narrower centered page, and each figure's explanation below it. This replaces the stage tabs, collapsible step sections, and custom banner from decision 6; everything else from decision 6 stays (one selected figure at a time, alternatives and exclusions in expanders).
- **Alternative rejected:** keeping both the stage tabs and scrolling.
- **Why:** having two ways to move through the same page was redundant and confusing. The plain layout keeps attention on the data, the finding, and the figure.

## 13. Redirect mismatched questions instead of dead ends
- **Decision:** when the goal and columns don't fit together, explain the mismatch and answer the question the columns can support (two measurements + "compare" becomes a relationship; a category + a number + "relationship" becomes a comparison; a date + a number + "compare" becomes a trend). Also added: two categories + "relationship" (100% stacked bars), one category + "spread" (counts), one date + "trend" (counts over time).
- **Alternative rejected:** "nothing fits" messages.
- **Why:** a student asked to compare GPA with study hours, which is a valid question in everyday words. The old message was a dead end; the new one teaches the distinction and still gives a figure (design goal 2).

## 14. Test against textbook datasets, like Tea did
- **Decision:** benchmark the tool on six R datasets whose documentation runs a known analysis (`benchmarks/textbook.py`, `docs/evaluation.md`).
- **Alternative rejected:** demoing only on our synthetic GPA data.
- **Why:** Tea was validated against textbook tutorials. Our first run found two real gaps (paired data and a second factor) that now set the priorities for the final.

## 15. Read real lab files, and say what we changed
- **Decision:** accept Excel (.xlsx) and LibreOffice (.ods) files as well as CSV, with a sheet picker. Before showing columns, find the real table: skip title rows, leave out side notes and settings, stack runs that repeat the same header (adding a `table` column named after each run's title), stack trials laid out side by side (adding a `group` column), turn spreadsheet errors (#VALUE!, #N/A) into empty cells, and read numbers stored as text. Every change is listed under the preview, and the student can type the header row if we guessed wrong.
- **Alternative rejected:** asking students to clean their data into one CSV first.
- **Why:** we tried v1 on real lab workbooks (shared with us informally; not included in this repo) and it failed at step 1: every measurement came out as a category, with no warning. Real lab sheets put several tables, notes and formulas on one sheet. Tea also requires one long-format table (tidy data), so tidying is the step students can't skip; doing it visibly, instead of silently, keeps them in control.

## 16. Ask how the data was collected (study design)
- **Decision:** after the student states a finding, ask: different subjects in each group, the same subjects measured in both groups, or something else that might affect the result. Same subjects: pick the ID column, check the average within-subject difference (paired t), and draw each subject's two values joined by a line, plus a difference plot. Something else: pick the variable, run the check within each of its levels, draw one panel per level, and compare with the pooled result (naming Simpson's paradox when the pooled result reverses).
- **Alternative rejected:** always treating groups as independent (v1).
- **Why:** our benchmark's worst result was a wrong answer: on the sleep study, v1 said "can't tell" when the paired analysis clearly supports the claim. ToothGrowth was misleading because the real finding depends on dose. Tea asks for the study design and a participant key column before it picks a test; PLanet shows why within- versus between-subjects matters. We ask in plain words and keep the decision with the student.

## 17. Suggest the design, don't assume it
- **Decision:** the app hints when the data suggests a design: an ID column whose values appear once in each group ("same subjects?"), or another variable whose levels both groups appear in and that explains at least 25% of the variation ("might it affect your comparison?"). Columns that just repeat measured values (a refractive index of 1.340) are not suggested.
- **Alternative rejected:** switching the design automatically.
- **Why:** the data can't tell whether the same IDs mean the same subjects; the student knows how the experiment was run. Our first version of the hint suggested a measurement derived from the outcome on a real lab workbook; requiring the variable to be crossed with the groups fixed it.

## 18. One line per run, never an average across runs
- **Decision:** for trends and relationships, the student can draw a separate line or color per value of another column. When several rows share each time value and one column tells them apart, we pick it by default and say why.
- **Alternative rejected:** averaging rows that share an x value (v1's only option).
- **Why:** on a real lab workbook, v1 averaged several different runs into one zigzag line, a figure that looked confident and meant nothing.

## 19. Warn about impossible values and time-ordered readings
- **Decision:** flag values that break a column's own units (percentages outside 0-100, fractions outside 0-1, negative masses or lengths), skipping names about changes or errors, and let the student leave them out. When a comparison has a time column, say that readings taken one after another aren't independent and offer a slider to keep only the steady part.
- **Alternative rejected:** silently dropping odd values, or saying nothing.
- **Why:** real lab files had percentages above 100 (for example a dilution factor applied twice) and negative concentrations, and v1 drew them without comment. Comparisons of two runs used start-up readings as if they were independent samples. We can't fix the experiment, but we can stop the figure from hiding the problem.

## 20. A fitted line for relationships, with a curvature check
- **Decision:** scatter plots report r with a 95% interval and the fitted line's equation, and draw the line. When a quadratic fits much better (removes half the leftover error), we warn that the dots curve and offer the curve instead.
- **Alternative rejected:** a scatter plot with no numbers (v1).
- **Why:** a calibration curve's whole purpose is its equation. Calibration data in lab courses often curves, so a straight line isn't enough. The cars benchmark also needed a relationship check.

## 21. Some columns are numbers or groups depending on the question
- **Decision:** a numeric column with 10 or fewer distinct values (doses, 10/20/.../90 wt%) defaults to a category for comparisons but to a number for relationships and trends, with a note saying so.
- **Alternative rejected:** one detected type for every question.
- **Why:** the calibration's wt% column (9 values) was read as groups, so "relationship" found nothing to draw. The student could fix it by hand, but only if they knew to.

## 22. One sheet can hold several kinds of tables
- **Decision:** split each sheet into its tables (a header row after a blank row or a title line starts a new one), group the ones that share their columns and first column (one per run or trial), and let the student pick which kind to work with. Summary rows (averages, fitted results, their errors) are left out and listed; labels merged down over several rows are copied into each row; repeated column sets under one header are stacked with a 'set' column.
- **Alternative rejected:** one table per sheet, starting at the first header (decision 15's version).
- **Why:** a second real lab workbook put two different kinds of tables on the same sheet, three trials each, with merged labels and an AVERAGE row. Our first version shifted rows, mixed the two kinds, and read the activation energy as a data point.

## 23. A fitted line per group, with the slope's interval
- **Decision:** when a relationship is split by another column, fit one line per group and show each slope with its 95% interval (t with n − 2 degrees of freedom, the same as Excel's LINEST and TINV), plus a note that 4 points per line leave a wide interval.
- **Alternative rejected:** a single line through all groups.
- **Why:** an Arrhenius analysis is one line per condition, and the result students report is the slope and its uncertainty. On simulated Arrhenius data the per-group slopes and intervals match Excel's LINEST and TINV exactly.
