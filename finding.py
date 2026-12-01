# figures built around a stated finding (comparison of one measure between two groups).
# hard constraints decide which figures are allowed; soft constraints decide which one makes
# the finding most visible and honest. every explanation carries the source of the rule behind it.
from claims import Finding
from sources import cite

# above this many values in a group, individual dots pile up; show averages and intervals only.
# same threshold as the strip plot rule in rules.py (team heuristic).
MAX_POINTS_PER_GROUP = 200


def show_points(result: dict) -> bool:
    return max(result["n_a"], result["n_b"]) <= MAX_POINTS_PER_GROUP


def suggest_for_finding(result: dict, n_groups: int) -> dict:
    # result = claims.check(...) output; n_groups = how many groups the category column has
    design = result.get("design", "independent")
    if design == "paired":
        return _paired_plan(result)
    if design == "factor":
        return _factor_plan(result, n_groups)
    f: Finding = result["finding"]
    unclear = result["status"] == "unclear"
    points = show_points(result)
    top = max(abs(result["mean_a"]), abs(result["mean_b"]))
    share = abs(result["gap"]) / top if top else 0.0

    dots = {
        "figure": "dot_ci",
        "label": "Every value, with averages and 95% intervals" if points else "Averages with 95% intervals",
        "why": ((f"Each small dot is one value of {f.measure}, so readers see the real data, not just a summary. " if points else "")
                + f"The large dot is each group's average and the line shows its 95% confidence interval. "
                  f"Dots use position on a shared axis, the most accurately read encoding, and they don't need "
                  f"to start at zero, so a gap of {abs(result['gap']):.2f} stays visible."
                + (" The verdict comes from the interval for the gap itself, which is more reliable than "
                   "eyeballing whether the two lines overlap." if unclear else "")),
        "emphasis": "The gap between your two groups, how certain it is, and the data behind it.",
        "limit": ("Lines can overlap a little even when the difference is real, so readers should go by the "
                  "caption's interval for the gap, not by overlap. Readers less used to error bars need the caption."),
        "sources": cite("weissgerber", "cleveland", "correll", "cumming"),
    }
    bars = {
        "figure": "bar_focus", "label": "Bar chart of averages",
        "why": (f"Bars are familiar and make it easy to see which group is higher. {f.a} and {f.b} sit side by "
                f"side and are the only colored bars, so the comparison you care about is the one the eye makes first."),
        "emphasis": "Which group is higher, at a glance.",
        "limit": (f"A bar of averages hides how the individual values are spread and how certain each average is; "
                  f"research guides warn against it for continuous measures like {f.measure}. Bars must also start "
                  f"at zero, so here the gap is only {share:.0%} of the taller bar's height."),
        "sources": cite("zacks", "xiong", "weissgerber", "correll"),
    }
    # showing the data is preferred for continuous measures (weissgerber et al. 2015);
    # bars stay available as a familiar alternative with their limits spelled out
    suggested = [dots, bars]

    # common wrong choices for a two-group comparison, with reasons tied to this finding
    ruled_out = [
        {"label": "Pie chart", "why_not": (
            f"Pies show shares of a whole, but average {f.measure} values don't add up to a whole, and angles are "
            f"read less accurately than lengths or positions."), "sources": cite("mackinlay", "cleveland")},
        {"label": "Line chart", "why_not": (
            f"A line between {f.a} and {f.b} suggests a trend from one group to the next that doesn't exist; "
            f"these are separate groups, not points in time."), "sources": cite("zacks")},
        {"label": "Bar chart with the axis starting above zero", "why_not": (
            "Cutting off the bottom of bars makes small gaps look large, because bar length no longer matches the "
            "value."), "sources": cite("correll")},
        {"label": "3D bars", "why_not": "Depth effects distort how tall bars look; stay in 2D.",
         "sources": cite("rougier", "expert")},
    ]
    if n_groups > 2:
        ruled_out.append({"label": "All groups at full strength", "why_not": (
            f"Your column has {n_groups} groups. Showing them all equally competes with the one comparison you're "
            f"making; other groups are hidden by default or shown in gray."), "sources": cite("expert", "rougier", "bao")})

    return {"suggested": suggested, "ruled_out": ruled_out, "visible_share": share, "show_points": points}


def _paired_plan(result: dict) -> dict:
    # same subjects measured twice: show the change within each subject
    f: Finding = result["finding"]
    who = f.id_col
    lines = {
        "figure": "paired_lines", "label": f"Each {who}'s two values, joined",
        "why": (f"Each {who} was measured under both {f.a} and {f.b}, so the question is how each one changed. "
                f"A line per {who} shows that directly: lines going the same way mean a consistent change, even "
                f"when {who} values differ a lot from each other."),
        "emphasis": f"The change within each {who}, and how consistent it is.",
        "limit": (f"With many {who} values the lines tangle; the difference figure stays readable. "
                  f"The lines show raw values, so read the size of the change from the caption."),
        "sources": cite("tea_design", "planet", "rougier"),
    }
    diffs = {
        "figure": "paired_diff", "label": "Differences, with their average and 95% interval",
        "why": (f"The paired check looks at one number per {who}: {f.a} minus {f.b}. This figure shows exactly "
                f"those differences, their average, and its 95% interval; if the interval stays clear of the dashed "
                f"zero line, the change is supported."),
        "emphasis": "The size of the change and how certain it is.",
        "limit": f"It hides the raw values, so readers can't see where each {who} started.",
        "sources": cite("tea_design", "cumming", "cleveland"),
    }
    ruled_out = [
        {"label": "Two separate groups side by side", "why_not": (
            f"Drawing {f.a} and {f.b} as separate clouds of dots or bars hides that they are the same {who} values. "
            + result["design_note"]), "sources": cite("tea_design", "planet")},
        {"label": "Bar chart of averages", "why_not": (
            f"Two bars hide every {who}'s change; the same two averages could come from all of them rising or from "
            f"half rising and half falling."), "sources": cite("weissgerber")},
    ]
    return {"suggested": [lines, diffs], "ruled_out": ruled_out, "visible_share": 0.0, "show_points": True}


def _factor_plan(result: dict, n_groups: int) -> dict:
    # another variable may change the answer: one panel per level, pooled view as the alternative
    f: Finding = result["finding"]
    k = len(result["levels"])
    panels = {
        "figure": "factor_panels", "label": f"One panel per {f.factor_col}",
        "why": (f"Your comparison is checked separately at each {f.factor_col}, so the figure shows each one in its "
                f"own panel on the same scale, with its own verdict on top. Readers can see where {f.a} and {f.b} "
                f"differ and where they don't."),
        "emphasis": f"Whether the difference holds at every {f.factor_col}.",
        "limit": (f"{k} panels take space; past about 6 they get hard to compare. Checking {k} levels one after "
                  f"another also raises the chance that one difference is a fluke, so look for a consistent pattern."),
        "sources": cite("simpson", "tea_design", "rougier"),
    }
    pooled = {
        "figure": "dot_ci", "label": f"Everything pooled (ignores {f.factor_col})",
        "why": (f"This is the comparison without {f.factor_col}: all {f.a} values against all {f.b} values. "
                f"It's here so you can see what {f.factor_col} changes. " + result["design_note"]),
        "emphasis": "The overall gap, as if the other variable didn't matter.",
        "limit": (f"If the difference depends on {f.factor_col}, this single comparison is misleading on its own."),
        "sources": cite("simpson", "weissgerber"),
    }
    ruled_out = []
    if result["reversal"] or result["masked"] or result["status"] == "depends":
        ruled_out.append({"label": "One pooled comparison as your main figure", "why_not": result["design_note"],
                          "sources": cite("simpson")})
    ruled_out.append({"label": "Bar chart of averages per level", "why_not": (
        f"Bars hide how many values sit behind each average and how spread out they are; with a few values per "
        f"{f.factor_col} that matters."), "sources": cite("weissgerber")})
    return {"suggested": [panels, pooled], "ruled_out": ruled_out, "visible_share": 0.0,
            "show_points": max(result["n_a"], result["n_b"]) <= MAX_POINTS_PER_GROUP}
