#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — full end-to-end run (orchestrator for one delivery).

Steps (in order):
  1. ingest  – download the newest daily+summary files from the group
  2. run_report – feed files into the reporting script (updates the workbook)
  3. extract  – read the workbook into summary.json
  4. caption  – build the 4 caption blocks (per sheet) from summary.json
  5. render   – export each sheet's exact table range to a PNG (Excel-native)
  6. publish  – send opening line + 4 (image, caption) pairs back to the group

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

REPORT_XLSX = Path(CFG.get("report", {}).get("workbook", "path/to/report.xlsx"))
SHEETS = ["A1", "SBU", "SBT", "SBS"]
TITLE = {"A1": "PS Performance Update", "SBU": "REGION_ONE", "SBT": "REGION_TWO", "SBS": "REGION_THREE"}


def run(cmd, label):
    print(f"\n=== {label} ===", flush=True)
    r = subprocess.run(cmd, cwd=str(ROOT))
    if r.returncode != 0:
        print(f"!! step failed: {label}", file=sys.stderr)
        sys.exit(r.returncode)


def report_date():
    for f in sorted(glob.glob(str(ROOT / "incoming" / "*.xlsx"))):
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", Path(f).name)
        if m:
            return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return datetime.now().strftime("%d-%m-%Y")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip", nargs="*", default=[],
                    choices=["ingest", "run_report", "extract", "render", "caption", "publish"])
    ap.add_argument("--to", default=None)
    ap.add_argument("--dry", action="store_true", help="do everything except publish")
    args = ap.parse_args()

    if "ingest" not in args.skip:
        run([sys.executable, "ingest.py", "download"], "ingest (download)")

    if "run_report" not in args.skip:
        run([sys.executable, "run_report.py"], "run report (daily.py)")

    if "extract" not in args.skip:
        run([sys.executable, "extract_summary.py", str(REPORT_XLSX)], "extract summary.json")

    if "render" not in args.skip:
        run([sys.executable, "render_tables.py", str(REPORT_XLSX), str(ROOT / "out"),
             "--sheets", ",".join(SHEETS)], "render sheet images (Excel-native)")

    # ---- build captions from summary.json (no subprocess needed) ----
    import json
    summary_path = ROOT / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    blocks = {}
    for s in SHEETS:
        if s in summary["sheets"]:
            blocks[s] = cap.caption_for(s, summary["sheets"][s])

    # save one captions file for the record
    (ROOT / "captions.txt").write_text(
        "\n\n".join(blocks[s] for s in SHEETS if s in blocks), encoding="utf-8")

    if args.dry:
        print("\n[dry] would publish:", {s: len(blocks.get(s, "")) for s in SHEETS})
        for s in SHEETS:
            if s in blocks:
                print(f"\n----- {s} ({TITLE[s]}) -----\n{blocks[s]}")
        return

    if "publish" not in args.skip:
        opening = CFG.get("send", {}).get("greeting",
                       "Good morning, here is today's Sales Performance (H-1)")
        opening = f"{opening}\n{report_date()}"
        img_list = [str(ROOT / "out" / f"xlsx_{s}.png") for s in SHEETS]
        cap_list = [blocks[s] for s in SHEETS if s in blocks]
        cmd = [sys.executable, "send_group.py", "--caption", opening]
        if args.to:
            cmd += ["--to", args.to]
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