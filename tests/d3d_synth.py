"""Synthetic workbooks in the native Detect3D export layout (structure observed in v2.54; data is fictitious)."""
from openpyxl import Workbook


def _cover(wb, title, version="Version 2.54 (64-bit)", project="Synthetic Test Project"):
    ws = wb.active
    ws.title = "Cover Sheet"
    for r in ([title], ["Project : ", project], ["Time :", "10:00"], ["Date :", "01 January, 2026"],
              ["D3D Version :", version]):
        ws.append(r)


def flame_layout(path, rows, version="Version 2.54 (64-bit)", unit="meters"):
    """rows: (name, x, y, z, azimuth, declination)"""
    wb = Workbook()
    _cover(wb, "Flame Detector Layout", version)
    wb.create_sheet("Layout Summary").append(["Flame Detector: ..."])
    ws = wb.create_sheet("Layout Data")
    ws.append(["Name", "Comments", "Group", "Manufacturer", "Model", "Description", f"X, {unit}", f"Y, {unit}",
               f"Z, {unit}", "Azimuth, deg", "Declination, deg"])
    for n, x, y, z, az, dec in rows:
        ws.append([n, None, None, "Generic", "IR3 Generic", "desc", x, y, z, az, dec])
    wb.save(path)
    return path


def gas_layout(path, opgd=(), points=(), version="Version 2.54 (64-bit)"):
    """opgd: (name, x1,y1,z1, x2,y2,z2); points: (name, type, x, y, z)"""
    wb = Workbook()
    _cover(wb, "Gas Detector Layout", version)
    wb.create_sheet("Layout Summary").append(["Open-Path Gas Detector: ..."])
    if opgd:
        ws = wb.create_sheet("Open-Path Layout Data")
        ws.append(["Name", "Comments", "Group", "Type", "High Alarm Setting", "Low Alarm Setting", "X1, meters",
                   "Y1, meters", "Z1, meters", "X2, meters", "Y2, meters", "Z2, meters"])
        for n, *c in opgd:
            ws.append([n, None, None, "Combustible", "3 LEL.m", "1 LEL.m", *c])
    if points:
        ws = wb.create_sheet("Point Layout Data")
        ws.append(["Name", "Comments", "Group", "Type", "High Alarm Setting", "Low Alarm Setting", "X, meters",
                   "Y, meters", "Z, meters"])
        for n, t, *c in points:
            ws.append([n, None, None, t, "60 %LEL", "20 %LEL", *c])
    wb.save(path)
    return path


def coverage(path, hazard, zones, version="Version 2.54 (64-bit)"):
    """zones: {zone_name: {"": (z, ge1, ge2, ge3), "A": (...), "B": (...), "C": (...)}}"""
    pre, col = ("Flame", "Fire Zone") if hazard == "fire" else ("Gas", "Gas Zone")
    wb = Workbook()
    _cover(wb, f"{'Fire' if hazard == 'fire' else 'Gas'} Zone Coverage", version)
    hdr = [col, "Zero (0ooN)", "1 or more (≥ 1ooN)", "2 or more (≥ 2ooN)", "3 or more (≥ 3ooN)"]
    for sheet in (f"{pre} Coverage by Risk Grade", f"{pre} Coverage by Subzone"):
        ws = wb.create_sheet(sheet)
        ws.append([None, *hdr])  # real exports start in column B
        for zn, rows in zones.items():
            ws.append([None, zn, *rows[""]])
            if sheet.endswith("Risk Grade"):
                for g in ("A", "B", "C"):
                    if g in rows:
                        ws.append([None, f"  - Grade {g}", *rows[g]])
    wb.save(path)
    return path


def targets(path, detectors, target_names, matrix, family="Flame", version="Version 2.54 (64-bit)"):
    wb = Workbook()
    _cover(wb, "Target Data", version)
    ws = wb.create_sheet("Target Data")
    ws.append([None, f"{family} Detectors", *target_names])  # real exports start in column B
    for d, row in zip(detectors, matrix):
        ws.append([None, d, *["YES" if v else "NO" for v in row]])
    wb.save(path)
    return path
