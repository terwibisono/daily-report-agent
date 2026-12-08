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
  SBU -> 'SUMBAGUT'               (WOK rows bottom-3)
  SBT -> 'SUMBAGTENG'
  SBS -> 'SUMBAGSEL'

Row format: '%s ➖ %s | %s%% | %s | %s%%' with % = *100, one decimal; sign for %
Usage:
  python caption.py [summary.json] [out.txt]
"""
import argparse, json, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent

SHEET_TITLE = {"A1": "PS Performance Update",
               "SBU": "SUMBAGUT", "SBT": "SUMBAGTENG", "SBS": "SUMBAGSEL"}
# A1 region display order
REGION_LABEL = {"SUMBAGUT": "SBU", "SUMBAGTENG": "SBT", "SUMBAGSEL": "SBS"}
# Bulan MtD dinamis — diisi caption_for(mon) dari publish.py (bulan tanggal data H-1)
HDR = "(H-1 PS | WoW | PS MtD {mon} | MoM)"

def hdr(mon):
    return HDR.format(mon=mon)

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

def bottom3d(d, key):
    """Sama seperti bottom3 tapi input dict name->obj (dipakai versi Cell)."""
    valid = [(n, o) for n, o in d.items() if o.get(key) is not None]
    valid.sort(key=lambda x: x[1][key])
    return valid[:3]

# ── Versi CELL FORMAT ────────────────────────────────────────────────────
# Level bawah versi Cell = CLUSTER (bukan WOK). Sumber angka: data_cell.json
# lewat cell_metrics.load() — definisi kolom sama dgn dashboard, jadi caption
# == gambar yang dikirim. Sheet A1 tetap branch-level (sama spt versi lama).
CELL_TITLE = {s: t + " (Cluster Format)" for s, t in SHEET_TITLE.items()}
CELL_REGION = {"SBU": "SUMBAGUT", "SBT": "SUMBAGTENG", "SBS": "SUMBAGSEL"}

def caption_for_cell(sheet, M, mon=""):
    """Caption versi Cell Format. M = hasil cell_metrics.load()."""
    title = CELL_TITLE.get(sheet, SHEET_TITLE.get(sheet, sheet))
    lbl = ""
    if sheet == "A1":
        rows = [("AREA 1", M["area"])]
        for r in ("SUMBAGUT", "SUMBAGTENG", "SUMBAGSEL"):
            if r in M["regions"]:
                rows.append((REGION_LABEL.get(r, r), M["regions"][r]))
        bottom_src = M["branches"]
    else:
        region = CELL_REGION.get(sheet, sheet)
        rows = []
        bottom_src = {n: o for n, o in M["clusters"].items()
                      if (M.get("cluster_region") or {}).get(n, ("", ""))[0] == region}
        lbl = " — Cluster"
    out = [title, hdr(mon)]
    out += [row_line(n, o) for n, o in rows]
    out += ["", f"🔻 Bottom 3 MoM PS MtD{lbl}", hdr(mon)]
    out += [row_line(n, o) for n, o in bottom3d(bottom_src, "mom")]
    out += ["", f"🔻 Bottom 3 WoW PS{lbl}", hdr(mon)]
    out += [row_line(n, o) for n, o in bottom3d(bottom_src, "wow")]
    return "\n".join(out)

def cell_blocks(M, mon=""):
    """Kembalikan {sheet: caption} versi Cell untuk A1/SBU/SBT/SBS."""
    return {s: caption_for_cell(s, M, mon=mon) for s in ("A1", "SBU", "SBT", "SBS")}

UNM_TITLE = "Belum Termapping (Cluster Format)"

def unmapped_block(M, mon=""):
    """Blok sendiri utk baris yang kab_adm-nya tak ke-mapping (cell 'BELUM TER-MAPPING · <BRANCH>').

    Ditaruh di LUAR blok region/A1 (pesan terpisah paling bawah), kolom sama dgn blok lain.
    Angka baris-baris ini TETAP bagian dari total branch/region/Area 1 — blok ini cuma
    potongan yang bisa dilihat terpisah. Return "" kalau memang nggak ada baris
    (biar pemanggil tinggal skip).
    """
    U = (M or {}).get("unmapped") or {}
    br = U.get("branches") or {}
    tot = U.get("total")
    rows = [(n, o) for n, o in br.items() if (o.get("h1") or o.get("mtd"))]
    rows.sort(key=lambda x: (-x[1]["h1"], -x[1]["mtd"], x[0]))
    if not rows and not (tot and tot.get("mtd")):
        return ""
    out = [UNM_TITLE, hdr(mon)]
    out += [row_line(n, o) for n, o in rows] or ["(tidak ada)"]
    if tot:
        out += ["", row_line("TOTAL", tot)]
    return "\n".join(out)

def caption_for(sheet, sh, mon=""):
    """mon = singkatan bulan MtD (contoh 'Sep') — ikut bulan tanggal data H-1."""
    title = SHEET_TITLE[sheet]
    if sheet == "A1":
        # top rows = region rows ordered as AREA1, SBU, SBT, SBS
        def order(n):
            return {"AREA 1": 0, "SUMBAGUT": 1, "SUMBAGTENG": 2, "SUMBAGSEL": 3}.get(n, 9)
        top = sorted(sh["region"], key=lambda x: order(x[0]))
        rows_for_bottom = sh["wok"]  # A1 branch-level rows are in 'wok' list
        lines = [title, hdr(mon)]
        for n, o in top:
            lines.append(row_line(REGION_LABEL.get(n, n), o))
        lines += ["", "🔻 Bottom 3 MoM PS MtD", hdr(mon)]
        lines += [row_line(n, o) for n, o in bottom3(rows_for_bottom, "mom")]
        lines += ["", "🔻 Bottom 3 WoW PS", hdr(mon)]
        lines += [row_line(n, o) for n, o in bottom3(rows_for_bottom, "wow")]
        return "\n".join(lines)
    else:
        # regional: no leading rows, only bottom-3 from WOK
        wok = sh["wok"]
        out = [title, hdr(mon)]
        out += ["", "🔻 Bottom 3 MoM PS MtD", hdr(mon)]
        out += [row_line(n, o) for n, o in bottom3(wok, "mom")]
        out += ["", "🔻 Bottom 3 WoW PS", hdr(mon)]
        out += [row_line(n, o) for n, o in bottom3(wok, "wow")]
        return "\n".join(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json", nargs="?", default=str(ROOT / "summary.json"))
    ap.add_argument("out", nargs="?", default=None)
    ap.add_argument("--mon", default=None,
                    help="singkatan bulan MtD (contoh: Sep). Default: bulan sekarang.")
    args = ap.parse_args()
    mon = args.mon or datetime.now().strftime("%b")
    data = json.loads(Path(args.json).read_text(encoding="utf-8"))
    blocks = []
    for sheet in ("A1", "SBU", "SBT", "SBS"):
        if sheet in data["sheets"]:
            blocks.append(caption_for(sheet, data["sheets"][sheet], mon=mon))
    text = "\n\n".join(blocks)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"\nWrote -> {args.out}", file=sys.stderr)

if __name__ == "__main__":
    main()