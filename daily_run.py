#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cron runner for the Daily Report Agent.

Runs the full pipeline (download -> report -> extract -> render -> publish) via
publish.py, then prints a SHORT status summary. This keeps the cron tick's
stdout small and readable (delivered verbatim back to the origin chat).

Exit code 0 on success (report posted to the target group), non-zero on failure
so a broken run is surfaced as an alert.
"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable


def main():
    print("Running Daily Report pipeline...", flush=True)
    # Full run: ingest (download newest files) + report + extract + render + publish.
    # publish sends to config telegram.send_to (currently "Daily Report Pagi").
    r = subprocess.run([PY, str(ROOT / "publish.py")], cwd=str(ROOT))
    if r.returncode != 0:
        print(f"\nFAILED (exit {r.returncode}) — report was NOT posted.", flush=True)
        sys.exit(r.returncode)
    # publish.py already sent to the group; short confirmation
    from datetime import datetime
    print(f"\nOK {datetime.now().strftime('%H:%M')} — report posted to the target group.", flush=True)


if __name__ == "__main__":
    main()