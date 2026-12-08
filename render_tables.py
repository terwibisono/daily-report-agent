#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — render each sheet of Daily Report A1.xlsx to PNG using
EXCEL NATIVE formatting.

Method: use xlwings to export each sheet as PDF via Excel's native
ExportAsFixedFormat (preserves exact colors/borders/merges/fonts), then render
the PDF page(s) to PNG with PyMuPDF (fitz). No window/focus/clipboard hacks.

Dependencies: xlwings + MS Excel, PyMuPDF.

Usage:
  python render_tables.py "path/to/Daily Report A1.xlsx" out --sheets A1,SBU,SBT,SBS
Prints generated PNG paths to stdout (one per line).
"""
import argparse, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


# Exact table ranges the user provided (copy this exact cell block as an image)
SHEET_RANGES = {
    "A1": "B2:Y23",
    "SBU": "B2:Y28",
    "SBT": "B2:Y21",
    "SBS": "B2:Y23",
}


def export_sheet_pdf(app, ws, pdf_path, range_ref="B2:Y23"):
    """Set print area to the exact table range, fit to one page, export to PDF."""
    try:
        ws.activate()
    except Exception:
        pass
    ws.api.PageSetup.PrintArea = range_ref
    ws.api.PageSetup.Zoom = False
    ws.api.PageSetup.Orientation = 2  # xlLandscape
    ws.api.PageSetup.FitToPagesWide = 1
    ws.api.PageSetup.FitToPagesTall = 1
    ws.api.PageSetup.LeftMargin = 0
    ws.api.PageSetup.RightMargin = 0
    ws.api.PageSetup.TopMargin = 0
    ws.api.PageSetup.BottomMargin = 0
    ws.api.ExportAsFixedFormat(0, str(pdf_path))  # 0 = xlTypePDF
    return Path(pdf_path).exists()


def pdf_to_png(pdf_path, out_png, dpi=200):
    import fitz
    doc = fitz.open(str(pdf_path))
    if len(doc) == 0:
        return False
    page = doc[0]
    # render at higher zoom for sharpness
    zoom = max(1.5, dpi / 72)
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat)
    tmp = str(Path(out_png).with_suffix(".tmp.png"))
    pix.save(tmp)
    doc.close()
    # auto-crop whitespace so only the table remains
    trim_whitespace(tmp, out_png, pad=10)
    try:
        Path(tmp).unlink(missing_ok=True)
    except Exception:
        pass
    return True


def trim_whitespace(src, dst, pad=10, tol=12):
    """Crop away uniform white margins around the table, then save at 2x downscale
    so the PNG is a reasonable size (Telegram-friendly)."""
    from PIL import Image, ImageChops
    img = Image.open(src).convert("RGB")
    # background is white
    bg = Image.new("RGB", img.size, (255, 255, 255))
    diff = ImageChops.difference(img, bg).convert("L")
    bbox = diff.getbbox()
    if bbox:
        w, h = img.size
        x0, y0, x1, y1 = bbox
        x0 = max(0, x0 - pad); y0 = max(0, y0 - pad)
        x1 = min(w, x1 + pad); y1 = min(h, y1 + pad)
        img = img.crop((x0, y0, x1, y1))
    else:
        x0 = y0 = 0
        x1, y1 = img.size
    # cap max dimension ~2200px so file isn't bloated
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
    ap.add_argument("--dpi", type=int, default=160)
    args = ap.parse_args()
    xlsx = Path(args.xlsx)
    if not xlsx.exists():
        sys.exit(f"ERROR: {xlsx} not found")
    outdir = Path(args.outdir) if args.outdir else (ROOT / "out")
    outdir.mkdir(parents=True, exist_ok=True)

    import xlwings as xw
    app = xw.App(visible=False)
    app.display_alerts = False
    app.screen_updating = False
    generated = []
    tmpdir = Path(tempfile.mkdtemp())
    try:
        wb = app.books.open(str(xlsx))
        for sheet in [s.strip() for s in args.sheets.split(",") if s.strip()]:
            if not any(s.name == sheet for s in wb.sheets):
                print(f"# skip (no sheet): {sheet}", file=sys.stderr)
                continue
            ws = wb.sheets[sheet]
            pdf_path = tmpdir / f"{sheet}.pdf"
            out_png = outdir / f"xlsx_{sheet}.png"
            range_ref = SHEET_RANGES.get(sheet, "B2:Y23")
            try:
                ok = export_sheet_pdf(app, ws, pdf_path, range_ref)
                if not ok or not pdf_path.exists():
                    print(f"# pdf export fail: {sheet}", file=sys.stderr)
                    continue
                if pdf_to_png(pdf_path, out_png, args.dpi):
                    generated.append(out_png)
                    print(out_png)
                else:
                    print(f"# pdf->png fail: {sheet}", file=sys.stderr)
            except Exception as e:
                print(f"# err {sheet}: {e}", file=sys.stderr)
        wb.close()
    except Exception as e:
        print(f"EXCEL ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        try:
            app.quit()
        except Exception:
            pass
    print(f"---- generated {len(generated)} image(s) ----", file=sys.stderr)


if __name__ == "__main__":
    main()