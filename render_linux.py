#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — render sheets to PNG on LINUX using LibreOffice headless.

Replaces the Windows-only render_tables.py (xlwings + MS Excel).

Method (per sheet, deterministic 1 page per sheet):
  1. Recalc: soffice --convert-to xlsx  -> in-memory evaluated values.
     (openpyxl does NOT recalculate formulas; LibreOffice does.)
  2. Per sheet: build a temp workbook containing ONLY that sheet, set
     PrintArea = real table extent (B2:AE{max_row}), landscape,
     fit-to-1-page-wide/tall, zero margins.
  3. soffice --convert-to pdf  -> 1 page -> PyMuPDF -> PNG (whitespace crop).

Usage:
  python render_linux.py "path/Daily Report A1.xlsx" <outdir> [--sheets A1,SBU,SBT,SBS]
Prints generated PNG paths to stdout (one per line).
"""
import argparse, subprocess, sys, tempfile
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

import patch_databars

ROOT = Path(__file__).resolve().parent

SOFFICE = "soffice"


def soffice_convert(src, outdir, fmt):
    """Run LibreOffice headless convert; returns produced file path."""
    outdir.mkdir(parents=True, exist_ok=True)
    cmd = [SOFFICE, "--headless", "--convert-to", fmt, "--outdir", str(outdir), str(src)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"soffice failed: {r.stderr.strip()}")
    produced = outdir / f"{Path(src).stem}.{fmt}"
    if not produced.exists():
        raise RuntimeError(f"soffice output not found: {produced}")
    return produced


def build_single_sheet_workbook(recalc_xlsx, sheet, out_path):
    """Copy sheet `sheet` from recalc'd workbook into a fresh workbook with
    print area + fit-to-page setup. Returns True on success."""
    wb = openpyxl.load_workbook(str(recalc_xlsx), data_only=True)  # values only
    if sheet not in wb.sheetnames:
        wb.close()
        return False
    ws = wb[sheet]
    for sn in list(wb.sheetnames):
        if sn != sheet:
            del wb[sn]
    max_r = ws.max_row
    max_c = ws.max_column
    if max_r < 3 or max_c < 2:
        wb.close()
        return False
    col_end = get_column_letter(max_c)
    ws.print_area = f"B2:{col_end}{max_r}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.page_setup.scale = None
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = 0
    ws.page_margins.right = 0
    ws.page_margins.top = 0
    ws.page_margins.bottom = 0
    wb.save(str(out_path))
    wb.close()
    return True


def pdf_to_png(pdf_path, out_png, dpi=200):
    import fitz
    doc = fitz.open(str(pdf_path))
    if len(doc) == 0:
        doc.close()
        return False
    page = doc[0]
    zoom = max(1.5, dpi / 72)
    tmp = str(Path(out_png).with_suffix(".tmp.png"))
    page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).save(tmp)
    doc.close()
    trim_whitespace(tmp, out_png, pad=10)
    try:
        Path(tmp).unlink(missing_ok=True)
    except Exception:
        pass
    return True


def trim_whitespace(src, dst, pad=10):
    from PIL import Image, ImageChops
    img = Image.open(src).convert("RGB")
    bg = Image.new("RGB", img.size, (255, 255, 255))
    diff = ImageChops.difference(img, bg).convert("L")
    bbox = diff.getbbox()
    if bbox:
        w, h = img.size
        x0, y0, x1, y1 = bbox
        x0 = max(0, x0 - pad); y0 = max(0, y0 - pad)
        x1 = min(w, x1 + pad); y1 = min(h, y1 + pad)
        img = img.crop((x0, y0, x1, y1))
    maxdim = 2200
    w, h = img.size
    if max(w, h) > maxdim:
        scale = maxdim / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    img.save(dst, "PNG", optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("outdir", nargs="?", default=None)
    ap.add_argument("--sheets", default="A1,SBU,SBT,SBS")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--no-recalc", action="store_true",
                    help="skip LibreOffice recalc step (input already recalculated)")
    args = ap.parse_args()
    xlsx = Path(args.xlsx)
    if not xlsx.exists():
        sys.exit(f"ERROR: {xlsx} not found")
    outdir = Path(args.outdir) if args.outdir else (ROOT / "out")
    outdir.mkdir(parents=True, exist_ok=True)

    sheets = [s.strip() for s in args.sheets.split(",") if s.strip()]

    tmpdir = Path(tempfile.mkdtemp(prefix="render_linux_"))
    try:
        # 1) recalc via LibreOffice so formulas carry evaluated values
        #    (skip with --no-recalc when the workbook was already recalculated)
        if args.no_recalc:
            recalc_xlsx = xlsx
        else:
            recalc_xlsx = soffice_convert(xlsx, tmpdir / "recalc", "xlsx")
        # 2) per-sheet render
        generated = []
        for sn in sheets:
            one = tmpdir / f"{sn}.xlsx"
            if not build_single_sheet_workbook(recalc_xlsx, sn, one):
                print(f"# skip (no sheet): {sn}", file=sys.stderr)
                continue
            # openpyxl broke dataBar cfvo scale (min/max -> val=0);
            # restore auto min/max BEFORE LibreOffice renders the PDF,
            # otherwise bar lengths are not proportional to the values.
            patch_databars.patch_file(one)
            pdf = soffice_convert(one, tmpdir / f"pdf_{sn}", "pdf")
            out_png = outdir / f"xlsx_{sn}.png"
            if pdf_to_png(pdf, out_png, args.dpi):
                generated.append(out_png)
                print(out_png)
            else:
                print(f"# no page for {sn}", file=sys.stderr)
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)
    print(f"---- generated {len(generated)} image(s) ----", file=sys.stderr)


if __name__ == "__main__":
    main()