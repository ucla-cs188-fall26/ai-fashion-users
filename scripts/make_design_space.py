# design space map for plotwise: what you start from vs how much the tool justifies its figure
# optional: needs matplotlib (pip install matplotlib), which the app itself does not use. run from the repo root.
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

INK, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
COLOR = {"you decide": "#257de0", "fixed rules": "#f47230", "generative AI": "#00b894"}
MARK = {"you decide": "o", "fixed rules": "s", "generative AI": "^"}

# (name, x, y, how it decides, label offset, note)
systems = [
    ("Excel, picking a chart yourself", 0.0, 0.0, "you decide", (10, 6)),
    ("Excel Recommended Charts", 1.0, 0.95, "fixed rules", (10, -14)),
    ("Tableau Show Me", 1.0, 1.15, "fixed rules", (10, 6)),
    ("From Data to Viz\n(guide; never sees your data)", 0.85, 2.0, "fixed rules", (-12, 8)),
    ("Draco\n(reasons are formal rules, for experts)", 1.15, 2.05, "fixed rules", (10, 4)),
    ("ChatGPT data analysis\n(explains; you check its work)", 1.72, 1.9, "generative AI", (10, -26)),
    ("Tea (statistical tests,\nnot figures)", 1.82, 2.85, "fixed rules", (-14, -4)),
    ("PLOTWISE", 2.0, 3.0, "fixed rules", (-14, 4)),
]

fig, ax = plt.subplots(figsize=(9, 6.2), dpi=200)
ax.add_patch(plt.Rectangle((1.7, 2.6), 0.5, 0.65, color="#fff4ec", zorder=0, lw=0))
ax.text(2.2, 2.56, "finding first, checked against your data", fontsize=8, color=MUTED, va="top", ha="right")
for name, x, y, how, off in systems:
    hollow = name.startswith("Tea")
    ax.scatter(x, y, s=170 if name == "PLOTWISE" else 110, marker=MARK[how],
               facecolor="white" if hollow else COLOR[how], edgecolor=COLOR[how], linewidth=2, zorder=3)
    ha = "right" if off[0] < 0 else "left"
    ax.annotate(name, (x, y), xytext=off, textcoords="offset points", ha=ha, fontsize=9.5,
                color=INK, fontweight="bold" if name == "PLOTWISE" else "normal")

ax.set_xlim(-0.35, 2.35)
ax.set_ylim(-0.4, 3.4)
ax.set_xticks([0, 1, 2], ["a chart type", "data columns", "the finding you\nwant to show"])
ax.set_yticks([0, 1, 2, 3], ["just draws it", "suggests charts", "explains why", "explains + checks\nthe data supports it"])
ax.set_xlabel("What the student starts from", fontsize=11, color=INK, labelpad=10)
ax.set_ylabel("How much the tool justifies its figure", fontsize=11, color=INK, labelpad=10)
ax.tick_params(colors=INK, labelsize=9.5, length=0)
ax.grid(color=GRID, lw=1)
for s in ax.spines.values():
    s.set_visible(False)
ax.set_title("Design space: tools that help students make figures", fontsize=13, color=INK, loc="left", pad=14)
legend = [Line2D([0], [0], marker=MARK[k], color="none", markerfacecolor=v, markeredgecolor=v, markersize=9, label=k)
          for k, v in COLOR.items()]
legend.append(Line2D([0], [0], marker="s", color="none", markerfacecolor="white", markeredgecolor=COLOR["fixed rules"],
                     markersize=9, label="hollow: a different output (tests)"))
ax.legend(handles=legend, title="How it decides", loc="lower right", fontsize=8.5, title_fontsize=9, frameon=False)
fig.tight_layout()
fig.savefig("docs/assets/design_space.png", facecolor="white")
