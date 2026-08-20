#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — run the user's existing reporting script in AUTO mode.
Finds downloaded summary + daily files in incoming/, builds the CLI args, and
calls the script's --auto (no popups). Leaves the processing logic 100% as-is;
this module only wires in the file paths.

Usage:
  python run_report.py                        # finds files by region, runs daily.py
  python run_report.py --daily FILE --summary FILE [--prev FILE]
  python run_report.py --report PATH          # override the output workbook
"""
import argparse, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import yaml
from ingest import classify  # reuse ingest's filename classifier (region, kind)

_HAS_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

def load_cfg():
    p = ROOT / "config.yaml"
    if p.exists():
        return yaml.safe_load(p.read_text(encoding="utf-8"))
    return {}

CFG = load_cfg()
PGN = CFG.get("paths", {})
INCOMING = Path(PGN.get("incoming", ROOT / "incoming"))
REPORT = CFG.get("report", {})
DEFAULT_SCRIPT = REPORT.get("script") or str(ROOT / "daily.py")
DEFAULT_WORKDIR = REPORT.get("workdir") or ROOT
REPORT_XLSX = REPORT.get("report_xlsx")

def find_files(in_dir, kind):
    """Return {region: Path} for 'daily' or 'summary' files in in_dir."""
    out = {}
    if not in_dir.exists():
        return out
    for p in sorted(in_dir.iterdir()):
        if p.is_file() and p.suffix.lower() in (".xlsx", ".xlsm"):
            region, k = classify(p.name)
            if not k or k != kind:
                continue
            out.setdefault(region, p)
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--daily", nargs="+", default=None)
    ap.add_argument("--summary", nargs="+", default=None)
    ap.add_argument("--prev", nargs="+", default=None)
    ap.add_argument("--report", default=None)
    ap.add_argument("--script", default=DEFAULT_SCRIPT)
    ap.add_argument("--workdir", default=DEFAULT_WORKDIR)
    args = ap.parse_args()

    report_xlsx = args.report or REPORT_XLSX

    if args.daily or args.summary:
        def m(files, mapt):
            for f in files or []:
                r, _ = classify(Path(f).name)
                if r:
                    mapt.setdefault(r, Path(f))
        daily_map, summary_map, prev_map = {}, {}, {}
        m(args.daily, daily_map)
        m(args.summary, summary_map)
        m(args.prev, prev_map)
    else:
        daily_map = find_files(INCOMING, "daily")
        summary_map = find_files(INCOMING, "summary")
        prev_map = {}
        print("Auto-detected daily files:", {k: str(v) for k, v in daily_map.items()})
        print("Auto-detected summary files:", {k: str(v) for k, v in summary_map.items()})

    if not daily_map:
        print("NO daily file(s) found in incoming/. Nothing to run.", file=sys.stderr)
        return

    regions = [r for r in ("NT", "SBU", "SBT", "SBS") if r in daily_map]
    cmd = [sys.executable, str(args.script), "--auto"]
    # Group ALL daily files under ONE --daily, ALL summary under ONE --summary
    for r in regions:
        cmd += ["--daily", str(daily_map[r])]
    for r in regions:
        if r in summary_map:
            cmd += ["--summary", str(summary_map[r])]
    for r in regions:
        if r in prev_map:
            cmd += ["--prev", str(prev_map[r])]
    if report_xlsx:
        cmd += ["--report", str(report_xlsx)]

    print("Running:", " ".join(str(x) for x in cmd))
    try:
        res = subprocess.run(cmd, cwd=args.workdir, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        print("daily.py timed out after 600s.", file=sys.stderr)
        sys.exit(2)
    print("STDOUT:\n" + (res.stdout or ""))
    if res.stderr:
        print("STDERR:\n" + res.stderr, file=sys.stderr)
    print("exit_code:", res.returncode)
    sys.exit(res.returncode)

if __name__ == "__main__":
    main()