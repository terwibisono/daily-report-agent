#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — full end-to-end run (orchestrator for one delivery).

Steps (in order):
  1. ingest  – download the newest daily+summary files from the group
  2. run_report – feed files into daily_openpyxl.py (updates Daily Report A1.xlsx)
  3. recalc   – LibreOffice headless: evaluate all formulas into cached values
     (openpyxl does not recalculate; Excel did this automatically on Windows)
  4. extract  – read the recalculated workbook into summary.json
  5. caption  – build the 4 caption blocks (per sheet) from summary.json
  6. render   – export each sheet's exact table range to a PNG (LibreOffice)
  7. publish  – send opening line + 4 (image, caption) pairs back to the group

Each step can be skipped with --skip <step...> so it can be re-run/DRY.

Usage:
  python publish.py                    # run all steps
  python publish.py --skip ingest      # skip download step (use existing incoming/)
  python publish.py --skip publish     # everything except sending
  python publish.py --to "Some Group"  # send to a specific target
"""
import argparse, subprocess, sys, glob, re
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import yaml
import caption as cap

CFG_PATH = ROOT / "config.yaml"
CFG = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")) if CFG_PATH.exists() else {}

REPORT_XLSX = Path(CFG.get("report", {}).get("workbook")
                   or CFG.get("report", {}).get("report_xlsx")
                   or r"E:/TELKOMSEL/HESTI Daily/Daily Report A1.xlsx")
RECALC_DIR = ROOT / "work" / "recalc"
RECALC_XLSX = RECALC_DIR / REPORT_XLSX.name
SHEETS = ["A1", "SBU", "SBT", "SBS"]
TITLE = {"A1": "PS Performance Update", "SBU": "SUMBAGUT", "SBT": "SUMBAGTENG", "SBS": "SUMBAGSEL"}


def run(cmd, label):
    print(f"\n=== {label} ===", flush=True)
    r = subprocess.run(cmd, cwd=str(ROOT))
    if r.returncode != 0:
        print(f"!! step failed: {label}", file=sys.stderr)
        sys.exit(r.returncode)


def report_date():
    """Return the H-1 report date from the NEWEST file in incoming/.

    Uses the max date found across filenames, not the first alphabetically,
    so an older file (e.g. 2026-08-19) can't shadow today's.
    """
    best = None
    for f in glob.glob(str(ROOT / "incoming" / "*.xlsx")):
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", Path(f).name)
        if m:
            d = m.groups()
            if best is None or d > best:
                best = d
    if best:
        return f"{best[2]}-{best[1]}-{best[0]}"
    return datetime.now().strftime("%d-%m-%Y")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip", nargs="*", default=[],
                    choices=["ingest", "run_report", "recalc", "extract", "render", "caption", "publish"])
    ap.add_argument("--to", default=None)
    ap.add_argument("--thread", type=int, default=None,
                    help="forum topic message_thread_id (passed to send_group.py)")
    ap.add_argument("--dry", action="store_true", help="do everything except publish")
    args = ap.parse_args()

    if "ingest" not in args.skip:
        run([sys.executable, "ingest.py", "download"], "ingest (download)")

    if "run_report" not in args.skip:
        run([sys.executable, "run_report.py"], "run report (daily_openpyxl.py)")

    if "recalc" not in args.skip:
        run(["soffice", "--headless", "--convert-to", "xlsx",
             "--outdir", str(RECALC_DIR), str(REPORT_XLSX)], "recalc formulas (LibreOffice)")

    if "extract" not in args.skip:
        run([sys.executable, "extract_summary.py", str(RECALC_XLSX)], "extract summary.json")

    if "render" not in args.skip:
        # Sumber gambar: screenshot dashboard /daily-report/ (playwright).
        # Playwright nggak ada di venv project — pakai venv d2d_shot kalau ada.
        # Kalau shoot gagal / server 8899 mati → fallback render Excel (LibreOffice).
        shoot_py = str(Path("/home/ubuntu/tigereyes/pipelines/d2d_shot/.venv/bin/python"))
        if not (Path(shoot_py).exists() and
                subprocess.run([shoot_py, "-c", "import playwright"],
                               capture_output=True).returncode == 0):
            shoot_py = None
        dash_ok = False
        if shoot_py:
            print("\n=== render dashboard screenshots (playwright) ===", flush=True)
            r = subprocess.run([shoot_py, str(ROOT / "shoot_dashboard.py")], cwd=str(ROOT))
            dash_ok = (r.returncode == 0 and (ROOT / "out" / "dash_A1.png").exists())
        else:
            print("WARN: venv playwright nggak ketemu", file=sys.stderr)
        if not dash_ok:
            print("WARN: dashboard shots gagal/nggak ada, fallback ke render Excel",
                  file=sys.stderr)
            run([sys.executable, "render_linux.py", str(RECALC_XLSX), str(ROOT / "out"),
                 "--sheets", ",".join(SHEETS), "--no-recalc"],
                "render sheet images (LibreOffice, fallback)")

    # ---- build captions from summary.json (no subprocess needed) ----
    import json
    summary_path = ROOT / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    blocks = {}
    # Bulan MtD di caption ikut bulan tanggal data H-1 (bukan hardcoded).
    from datetime import datetime as _dt
    mtd_mon = _dt.strptime(report_date(), "%d-%m-%Y").strftime("%b")
    for s in SHEETS:
        if s in summary["sheets"]:
            blocks[s] = cap.caption_for(s, summary["sheets"][s], mon=mtd_mon)

    # save one captions file for the record
    (ROOT / "captions.txt").write_text(
        "\n\n".join(blocks[s] for s in SHEETS if s in blocks), encoding="utf-8")

    # sync copy ke dashboard v5 (submenu Daily Report) — best effort, JANGAN blokir publish
    try:
        import shutil
        site = Path("/home/ubuntu/tigereyes/site/dashboard_v6/daily_report.json")
        site.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(summary_path, site)
        print(f"[sync] {site}", flush=True)
    except Exception as e:
        print(f"WARN: sync daily_report.json gagal: {e}", flush=True)

    if args.dry:
        print("\n[dry] would publish:", {s: len(blocks.get(s, "")) for s in SHEETS})
        for s in SHEETS:
            if s in blocks:
                print(f"\n----- {s} ({TITLE[s]}) -----\n{blocks[s]}")
        return

    if "publish" not in args.skip:
        opening = f"Dear abang kakak berikut update sales Performance H-1\n{report_date()}"
        # Gambar: screenshot dashboard (dash_*) — fallback xlsx_* dari render lama.
        base = "dash" if (ROOT / "out" / "dash_A1.png").exists() else "xlsx"
        img_list = [str(ROOT / "out" / f"{base}_{s}.png") for s in SHEETS]
        cap_list = [blocks[s] for s in SHEETS if s in blocks]
        cmd = [sys.executable, "send_group.py", "--caption", opening]
        if args.to:
            cmd += ["--to", args.to]
        if args.thread:
            cmd += ["--thread", str(args.thread)]
        if img_list:
            cmd += ["--images"] + img_list
        if cap_list:
            cmd += ["--image-captions"] + cap_list
        print("\n=== publish ===")
        r = subprocess.run(cmd, cwd=str(ROOT))
        if r.returncode != 0:
            sys.exit(r.returncode)

    print("\n✅ Done. All steps completed.")


if __name__ == "__main__":
    main()