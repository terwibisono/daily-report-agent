#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Assemble the final daily report delivery: opening line + 4 captions + image mapping."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import caption as C

# Date from summary.json (or today)
import json, re, glob
data = json.loads((ROOT / "summary.json").read_text(encoding="utf-8"))
# Derive the report date from downloaded source filenames in incoming/ (they carry the date)
import glob
date_str = None
for f in sorted(glob.glob(f"{ROOT}/incoming/*.xlsx")):
    m = re.search(r"(\d{4}-\d{2}-\d{2})", Path(f).name)
    if m:
        d = m.group(1).split("-")
        date_str = f"{d[2]}-{d[1]}-{d[0]}"  # DD-MM-YYYY
        break
if not date_str:
    from datetime import datetime
    date_str = datetime.now().strftime("%d-%m-%Y")

opening = f"Dear abang kakak berikut update sales Performance H-1\n{date_str}"

blocks = []
for sheet in ("A1", "SBU", "SBT", "SBS"):
    if sheet in data["sheets"]:
        blocks.append(C.caption_for(sheet, data["sheets"][sheet]))

full = opening + "\n\n" + "\n\n".join(blocks)
print(full)
(ROOT / "final_message.txt").write_text(full, encoding="utf-8")
print("\n---- final_message.txt written ----", file=sys.stderr)

# image mapping for delivery (Excel-native xlsx_*.png)
import glob
sheet_map = {"A1": "xlsx_A1", "SBU": "xlsx_SBU", "SBT": "xlsx_SBT", "SBS": "xlsx_SBS"}
for sheet, pat in sheet_map.items():
    cands = glob.glob(str(ROOT / f"out/{pat}.png"))
    if cands:
        print(f"IMAGE[{sheet}] = {cands[0]}", file=sys.stderr)