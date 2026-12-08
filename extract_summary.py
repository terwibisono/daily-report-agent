#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — extract structured numbers from the updated workbook into
summary.json. This is the ONLY thing the AI caption reads (no hallucination).

Reading recipe (same for every sheet):
  col B = name (AREA/REGION/BRANCH/WOK)
  col Q = H-1 PS ; col S = WoW ; col U = PS MtD Aug ; col V = MoM

Row-level logic (from the workbook layout):
  Sheet A1  : first region rows (SUMBAGUT/SUMBAGTENG/SUMBAGSEL/AREA 1),
              then branch rows per region.
  Sheet SBU/SBT/SBS : WOK rows first, then 'BRANCH' divider, then branch rows,
              then 'REGION' total.

Usage:
  python extract_summary.py "path/to/Daily Report A1.xlsx" [out_summary.json]
"""
import argparse, json, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import openpyxl

NAME, H1, WOW, MTD, MOM = 2, 17, 19, 21, 22
# Kolom Ach Hesti (NT/A1/SBU/SBT/SBS, row2/row3 header):
#   I=9 Ach IO | P=16 Ach RE | W=23 Ach PS | X=24 PS to IO | Y=25 PS to RE
#   G=7 MtD IO | N=14 MtD RE (buat verifikasi silang vs data.json)
ACH_IO, ACH_RE, ACH_PS, P2IO, P2RE = 9, 16, 23, 24, 25
MTD_IO, MTD_RE = 7, 14
KNOWN_REGION = {"SUMBAGUT", "SUMBAGTENG", "SUMBAGSEL", "AREA 1"}
DIVIDERS = {"BRANCH", "REGION", "AREA"}

def clean(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 6)
    return None

def row_obj(ws, r):
    return {"h1": clean(ws.cell(r, H1).value), "wow": clean(ws.cell(r, WOW).value),
            "mtd": clean(ws.cell(r, MTD).value), "mom": clean(ws.cell(r, MOM).value),
            "ach_io": clean(ws.cell(r, ACH_IO).value), "ach_re": clean(ws.cell(r, ACH_RE).value),
            "ach_ps": clean(ws.cell(r, ACH_PS).value),
            "mtd_io": clean(ws.cell(r, MTD_IO).value), "mtd_re": clean(ws.cell(r, MTD_RE).value),
            "p2io": clean(ws.cell(r, P2IO).value), "p2re": clean(ws.cell(r, P2RE).value)}

def extract_sheet(ws):
    region, branch, wok = [], [], []
    # locate the BRANCH divider row (if any)
    div_branch = None
    for r in range(1, ws.max_row + 1):
        v = ws.cell(r, 2).value
        if v and str(v).strip().upper() == "BRANCH":
            div_branch = r
            break
    for r in range(2, ws.max_row + 1):
        nm = ws.cell(r, 2).value
        if not nm:
            continue
        s = str(nm).strip()
        if s.upper() in DIVIDERS or s.upper() in ("PS DAILY", "PS MTD"):
            continue
        obj = row_obj(ws, r); obj["row"] = r
        if s in KNOWN_REGION:
            region.append([s, obj])
        elif div_branch is not None and r > div_branch:
            branch.append([s, obj])
        else:
            wok.append([s, obj])
    return region, branch, wok

def fix_area_row(sh):
    """Baris AREA 1 di file nasional Hesti bisa 0 walau region-nya terisi
    (kejadian sejak 29 Okt 2026). Turunkan AREA 1 dari 3 region supaya caption
    A1 tidak nampilin 0 / 0.0%. Return True kalau dipatch."""
    if not sh:
        return False
    area = next((o for n, o in sh.get("region", []) if n == "AREA 1"), None)
    regs = [o for n, o in sh.get("region", []) if n != "AREA 1"]
    if area is None or not regs or area.get("h1"):
        return False
    h1 = sum(o.get("h1") or 0 for o in regs)
    if h1 <= 0:
        return False
    area["h1"] = round(h1, 6)
    # wow diturunkan dari h1/(1+wow) tiap region (= angka H-7)
    try:
        h7 = sum(o["h1"] / (1 + o["wow"]) for o in regs
                 if o.get("h1") is not None and o.get("wow") is not None and o["wow"] > -1)
        if h7 > 0:
            area["wow"] = round(area["h1"] / h7 - 1, 6)
    except (KeyError, ZeroDivisionError):
        pass
    if not area.get("mtd"):
        area["mtd"] = round(sum(o.get("mtd") or 0 for o in regs), 6)
    if area.get("mom") is None and area.get("mtd"):
        prev = [o["mtd"] / (1 + o["mom"]) for o in regs
                if o.get("mtd") is not None and o.get("mom") is not None and o["mom"] > -1]
        if prev:
            area["mom"] = round(area["mtd"] / sum(prev) - 1, 6)
    print("!! AREA 1 di file sumber 0 — diturunkan dari jumlah region", file=sys.stderr)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("out_json", nargs="?", default=None)
    args = ap.parse_args()
    xlsx = Path(args.xlsx)
    if not xlsx.exists():
        sys.exit(f"ERROR: {xlsx} not found")
    wb = openpyxl.load_workbook(str(xlsx), data_only=True)
    summary = {"source": str(xlsx), "generated_at": datetime.now().isoformat(timespec="seconds"), "sheets": {}}
    for sn in ("A1", "SBU", "SBT", "SBS", "NT"):
        if sn not in wb.sheetnames:
            continue
        region, branch, wok = extract_sheet(wb[sn])
        summary["sheets"][sn] = {"region": region, "branch": branch, "wok": wok}
    fix_area_row(summary["sheets"].get("A1"))
    wb.close()
    out_path = Path(args.out_json) if args.out_json else (ROOT / "summary.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"\nWrote -> {out_path}", file=sys.stderr)

if __name__ == "__main__":
    main()