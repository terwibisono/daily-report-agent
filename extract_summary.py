#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — extract structured numbers from the updated workbook into
summary.json. This is the ONLY thing the AI caption reads (no hallucination).

Reading recipe (same for every sheet):
  col B = name (AREA/REGION/BRANCH/WOK)
  col Q = H-1 PS ; col S = WoW ; col U = PS MtD Aug ; col V = MoM

Row-level logic (from the workbook layout):
  Sheet A1  : first region rows (REGION_ONE/REGION_TWO/REGION_THREE + top-level),
              then branch rows per region.
  Sheet SBU/SBT/SBS : WOK rows first, then 'BRANCH' divider, then branch rows,
              then 'REGION' total.

Usage:
  python extract_summary.py "path/to/report.xlsx" [out_summary.json]
"""
import argparse, json, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import openpyxl

NAME, H1, WOW, MTD, MOM = 2, 17, 19, 21, 22
# Data-driven in a real deployment — these are placeholder region tokens.
KNOWN_REGION = {"REGION_ONE", "REGION_TWO", "REGION_THREE", "AREA_TOTAL"}
DIVIDERS = {"BRANCH", "REGION", "AREA"}

def clean(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 6)
    return None

def row_obj(ws, r):
    return {"h1": clean(ws.cell(r, H1).value), "wow": clean(ws.cell(r, WOW).value),
            "mtd": clean(ws.cell(r, MTD).value), "mom": clean(ws.cell(r, MOM).value)}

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
    wb.close()
    out_path = Path(args.out_json) if args.out_json else (ROOT / "summary.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"\nWrote -> {out_path}", file=sys.stderr)

if __name__ == "__main__":
    main()