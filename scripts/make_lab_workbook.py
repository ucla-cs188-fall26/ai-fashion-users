# builds data/distillation_lab_example.xlsx: a made-up lab workbook laid out the way real lab
# sheets are (title row, settings off to the side, two runs stacked in one sheet, a spreadsheet
# error, a percentage above 100 from a dilution slip, trials side by side for a calibration).
# the numbers are simulated; they are not anyone's real data.
from pathlib import Path

import numpy as np
from openpyxl import Workbook

rng = np.random.default_rng(188)
out = Path(__file__).resolve().parent.parent / "data" / "distillation_lab_example.xlsx"
wb = Workbook()

# sheet 1: column runs. purity of the top product rises to a steady level; more reflux, purer product.
ws = wb.active
ws.title = "Column runs"
ws.append(["Ethanol-water distillation, reboiler at 2500 W"])
ws.append([])
row = 3
for k, (reflux, steady) in enumerate([(0.5, 72.0), (1.5, 84.0)]):
    ws.cell(row, 1, f"RUN {k + 1}: REFLUX RATIO {reflux}")
    row += 1
    for j, h in enumerate(["Sample", "Elapsed time (min)", "xD (wt %)", "xB (wt %)"], start=1):
        ws.cell(row, j, h)
    ws.cell(row, 7, "Setting")
    ws.cell(row, 8, "Value")
    settings = [("Reflux ratio", reflux), ("Reboiler duty (W)", 2500), ("Condenser (%)", 66)]
    for i in range(12):
        t = 5 * i
        xd = steady - 30 * np.exp(-t / 12) + rng.normal(0, 1.5)
        xb = max(0.5, 12 * np.exp(-t / 20) + rng.normal(0, 0.8))
        r = row + 1 + i
        ws.cell(r, 1, i)
        ws.cell(r, 2, t)
        ws.cell(r, 3, round(float(xd), 2))
        ws.cell(r, 4, round(float(xb), 2))
        if i < len(settings):
            ws.cell(r, 7, settings[i][0])
            ws.cell(r, 8, settings[i][1])
    if k == 0:
        ws.cell(row + 3, 3, 117.4)  # a dilution factor applied twice: an impossible percentage
        ws.cell(row + 6, 4, "#VALUE!")  # a formula that failed
    row += 15

# sheet 2: calibration, three trials side by side
cal = wb.create_sheet("Calibration")
cal.append(["Trial 1", None, None, "Trial 2", None, None, "Trial 3"])
cal.append(["Ethanol (wt %)", "Refractive index", None] * 3)
for pct in range(0, 100, 10):
    ri = [round(1.3325 + 0.00068 * pct - 0.0000036 * pct ** 2 + rng.normal(0, 0.0003), 4) for _ in range(3)]
    cal.append([pct, ri[0], None, pct, ri[1], None, pct, ri[2]])

wb.save(out)
print("wrote", out)
