#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — generate the 4 caption blocks from summary.json,
exactly matching Tri's template.

Template (per sheet):
  <SheetTitle>
  (H-1 PS | WoW | PS MtD Aug | MoM)
  <name> ➖ <h1> | <wow%> | <mtd> | <mom%>
  ...
  🔻 Bottom 3 MoM PS MtD
  (H-1 PS | WoW | PS MtD Aug | MoM)
  ...3 rows...
  🔻 Bottom 3 WoW PS
  (H-1 PS | WoW | PS MtD Aug | MoM)
  ...3 rows...

Sheet titles:
  A1 -> 'PS Performance Update'   (region rows + bottom-3 from branch rows)
  SBU -> 'REGION_ONE'            (WOK rows bottom-3)
  SBT -> 'REGION_TWO'
  SBS -> 'REGION_THREE'

Row format: '%s ➖ %s | %s%% | %s | %s%%' with % = *100, one decimal; sign for %
Usage:
  python caption.py [summary.json] [out.txt]
"""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

SHEET_TITLE = {"A1": "PS Performance Update",
               "SBU": "REGION ONE", "SBT": "REGION TWO", "SBS": "REGION THREE"}
# A1 region display order
# the real region names are data-driven; here they're placeholders
REGION_LABEL = {"REGION ONE": "R1", "REGION TWO": "R2", "REGION THREE": "R3"}
HDR = "(H-1 PS | WoW | PS MtD Aug | MoM)"

def pct(v):
    if v is None:
        return "-"
    p = v * 100
    s = "+" if p > 0 else ("-" if p < 0 else "")
    return f"{s}{abs(p):.1f}%"

def fmt_int(v):
    return f"{v:,.0f}" if v is not None else "-"

def row_line(name, o):
    return f"{name} ➖ {fmt_int(o['h1'])} | {pct(o['wow'])} | {fmt_int(o['mtd'])} | {pct(o['mom'])}"

def bottom3(rows, key):
    """Rows sorted by key, take 3 worst (lowest). key='mom' or 'wow'."""
    valid = [r for r in rows if r[1][key] is not None]
    valid.sort(key=lambda x: x[1][key])
    return valid[:3]

def caption_for(sheet, sh):
    title = SHEET_TITLE[sheet]
    if sheet == "A1":
        # top rows = region rows ordered as AREA1, SBU, SBT, SBS
        def order(n):
            # region display order: total, then R1, R2, R3 (data-driven in real dep.)
            return {"AREA_TOTAL": 0, "REGION_ONE": 1, "REGION_TWO": 2, "REGION_THREE": 3}.get(n, 9)
        top = sorted(sh["region"], key=lambda x: order(x[0]))
        rows_for_bottom = sh["wok"]  # A1 branch-level rows are in 'wok' list
        lines = [title, HDR]
        for n, o in top:
            lines.append(row_line(REGION_LABEL.get(n, n), o))
        lines += ["", "🔻 Bottom 3 MoM PS MtD", HDR]
        lines += [row_line(n, o) for n, o in bottom3(rows_for_bottom, "mom")]
        lines += ["", "🔻 Bottom 3 WoW PS", HDR]
        lines += [row_line(n, o) for n, o in bottom3(rows_for_bottom, "wow")]
        return "\n".join(lines)
    else:
        # regional: no leading rows, only bottom-3 from WOK
        wok = sh["wok"]
        out = [title, HDR]
        out += ["", "🔻 Bottom 3 MoM PS MtD", HDR]
        out += [row_line(n, o) for n, o in bottom3(wok, "mom")]
        out += ["", "🔻 Bottom 3 WoW PS", HDR]
        out += [row_line(n, o) for n, o in bottom3(wok, "wow")]
        return "\n".join(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json", nargs="?", default=str(ROOT / "summary.json"))
    ap.add_argument("out", nargs="?", default=None)
    args = ap.parse_args()
    data = json.loads(Path(args.json).read_text(encoding="utf-8"))
    blocks = []
    for sheet in ("A1", "SBU", "SBT", "SBS"):
        if sheet in data["sheets"]:
            blocks.append(caption_for(sheet, data["sheets"][sheet]))
    text = "\n\n".join(blocks)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"\nWrote -> {args.out}", file=sys.stderr)

if __name__ == "__main__":
    main()