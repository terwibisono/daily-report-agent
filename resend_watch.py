#!/usr/bin/env python3
"""Watcher re-send Daily Report WA (9 Sep 2026 insiden gambar H-2).

Nunggu ih_nas_summary_2026-09-08.csv muncul di OBS (upstream telat hari ini),
lalu:
  1. jalankan dashboard_d2d_chain.sh (flock-aman vs sweep crontab)
  2. verifikasi data.json dates_ev terakhir == 2026-09-08
  3. re-shoot dashboard (shoot_dashboard.py, server 8899)
  4. kirim ulang burst ke WA saja (TG nggak diulang — sudah ke-post pagi)
Exit codes: 0 ok, 3 deadline 14:00 lewat tanpa file, 4 data.json belum sampai,
5 shoot gagal, 6 WA send gagal.
"""
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

TARGET = "ih_nas_summary_2026-09-08.csv"
BUCKET = "obs://tsel-data-landing-dwh/gd_sls_ar1/trinandawib/SALES/Daily/ih_nas_summary_"
DEADLINE = datetime(2026, 9, 9, 19, 0).timestamp()  # diperpanjang 14:00→19:00, upstream terbukti bisa upload sampai 18:11 WIB (9 Sep: 14:13 masih belum ada)
DR = Path("/home/ubuntu/tigereyes/pipelines/daily-report-agent")
DATA_JSON = Path("/home/ubuntu/tigereyes/site/dashboard_v6/data.json")
HERMES = "/home/ubuntu/.local/bin/hermes"
SHEETS = ["A1", "SBU", "SBT", "SBS"]
POLL = 300


def log(m):
    print(f"[{datetime.now():%F %T}] {m}", flush=True)


def obs_has_target():
    r = subprocess.run(["obsutil", "ls", BUCKET],
                       capture_output=True, text=True, timeout=180)
    return TARGET in r.stdout


def main():
    log(f"mulai — nunggu {TARGET} di OBS (deadline 14:00 WIB)")
    found = False
    while time.time() < DEADLINE:
        try:
            if obs_has_target():
                log("file OBS muncul — jalankan chain rebuild")
                subprocess.run(["/home/ubuntu/tigereyes/household/40-newsales/d2d/dashboard_d2d_chain.sh"],
                               timeout=1800, capture_output=True, text=True)
                last = json.loads(DATA_JSON.read_text())["dates_ev"][-1]
                log(f"dates_ev terakhir: {last}")
                if last != "2026-09-08":
                    log("data.json belum sampai 08 — stop tanpa kirim")
                    sys.exit(4)
                found = True
                break
        except SystemExit:
            raise
        except Exception as e:
            log(f"warn: {e}")
        time.sleep(POLL)
    if not found:
        log("DEADLINE 14:00 lewat, file OBS nggak muncul")
        sys.exit(3)

    log("re-shoot dashboard")
    r = subprocess.run(["/home/ubuntu/tigereyes/pipelines/d2d_shot/.venv/bin/python", "shoot_dashboard.py"],
                       cwd=str(DR), timeout=300)
    if r.returncode != 0 or not (DR / "out" / "dash_A1.png").exists():
        log("shoot gagal")
        sys.exit(5)
    log("shoot OK")

    blocks = [b for b in (DR / "captions.txt").read_text(encoding="utf-8").split("\n\n")
              if b.strip()]
    if len(blocks) != len(SHEETS):
        log(f"captions.txt block={len(blocks)} tidak cocok {SHEETS}")
        sys.exit(6)
    opening = ("Dear abang kakak berikut update sales Performance H-1\n"
               "08-09-2026\n(revisi: gambar sebelumnya salah tanggal)")
    msgs = [opening] + [
        f"MEDIA:{DR / 'out' / f'dash_{s}.png'} {cap}"
        for s, cap in zip(SHEETS, blocks)
    ]
    for m in msgs:
        r = subprocess.run([HERMES, "send", "--to", "whatsapp", m],
                           capture_output=True, text=True, timeout=120)
        head = "caption" if not m.startswith("MEDIA:") else m.split()[0]
        log(f"wa rc={r.returncode} {head}: {(r.stdout + r.stderr).strip()[:120]}")
        if r.returncode != 0:
            sys.exit(6)
        time.sleep(2)
    log("SELESAI — WA terkirim ulang dengan gambar H-1 08 Sep")


if __name__ == "__main__":
    main()
