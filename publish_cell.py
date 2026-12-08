#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report — VERSI CELL FORMAT (post terpisah, target sama dgn versi Old).

Versi Old tetap dijalankan publish.py (sumber Hesti) — script ini hanya
menambah versi ke-2:
  1. shoot  – screenshot halaman /daily-report/ dalam mode Cell
              (shoot_dashboard.py --format cell → out/dash_cell_A1|SBU|SBT|SBS.png)
  2. caption – 4 blok dari data_cell.json (cell_metrics + caption.caption_*_cell);
              level bawah = CLUSTER (versi Old pakai WOK)
  3. publish – kirim ke target & thread yang sama (config.yaml), via send_group.py

Angka caption & gambar dua-duanya dari data_cell.json → selalu konsisten.

Usage:
  python publish_cell.py                 # shoot + kirim
  python publish_cell.py --skip shoot    # pakai dash_cell_*.png yang sudah ada
  python publish_cell.py --dry           # render + caption, jangan kirim
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import caption as cap
import cell_metrics as cm
import publish as pub

SHEETS = ["A1", "SBU", "SBT", "SBS"]
SHOOT_PY = "/home/ubuntu/tigereyes/pipelines/d2d_shot/.venv/bin/python"


def anchor_ddmmyyyy(anchor):
    return datetime.strptime(anchor, "%Y-%m-%d").strftime("%d-%m-%Y")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip", nargs="*", default=[], choices=["shoot", "publish"])
    ap.add_argument("--to", default=None)
    ap.add_argument("--thread", type=int, default=None)
    ap.add_argument("--dry", action="store_true", help="jangan kirim")
    ap.add_argument("--no-wa", action="store_true",
                    help="jangan mirror ke WhatsApp (default: mirror)")
    args = ap.parse_args()

    # ---- 1. metrik (sekaligus cek data_cell.json ada) ----
    M = cm.load()
    anchor = M["anchor"]
    mon = datetime.strptime(anchor, "%Y-%m-%d").strftime("%b")
    print(f"[cell] anchor data_cell.json = {anchor} (sumber {M['source']}, "
          f"generated {M['generated']})", flush=True)

    # guard: H-1 Hesti vs anchor data_cell — kalau beda, tetap jalan (gambar &
    # caption dua-duanya dari data_cell → konsisten), tapi kasih warning keras.
    hesti = pub.report_date()                       # DD-MM-YYYY
    if hesti != anchor_ddmmyyyy(anchor):
        print(f"WARN: tanggal Hesti ({hesti}) != anchor data_cell "
              f"({anchor_ddmmyyyy(anchor)}) — versi Cell pakai anchor data_cell.",
              file=sys.stderr, flush=True)

    # ---- 2. gambar ----
    if "shoot" not in args.skip:
        if not (Path(SHOOT_PY).exists() and
                subprocess.run([SHOOT_PY, "-c", "import playwright"],
                               capture_output=True).returncode == 0):
            sys.exit(f"ERROR: playwright venv tidak ada di {SHOOT_PY}")
        print("\n=== shoot dashboard (Cell Format) ===", flush=True)
        r = subprocess.run([SHOOT_PY, str(ROOT / "shoot_dashboard.py"),
                            "--format", "cell"], cwd=str(ROOT))
        if r.returncode != 0:
            sys.exit(f"ERROR: shoot cell gagal (exit {r.returncode})")

    imgs = [ROOT / "out" / f"dash_cell_{s}.png" for s in SHEETS]
    missing = [str(p) for p in imgs if not p.exists()]
    if missing:
        sys.exit("ERROR: gambar cell tidak lengkap: " + ", ".join(missing))

    # ---- 3. caption ----
    blocks = cap.cell_blocks(M, mon=mon)
    # blok "Belum Termapping" — bagian sendiri di LUAR region/A1, dikirim sebagai
    # pesan terakhir (setelah 4 gambar). Angka tetap bagian total region/Area 1.
    tail = cap.unmapped_block(M, mon=mon)
    (ROOT / "captions_cell.txt").write_text(
        "\n\n".join(blocks[s] for s in SHEETS) + (("\n\n" + tail) if tail else ""),
        encoding="utf-8")
    opening = ("Dear abang kakak berikut update sales Performance H-1 "
               "(Cluster Format)\n" + anchor_ddmmyyyy(anchor))

    if args.dry:
        print("\n[dry] opening:\n" + opening)
        for s in SHEETS:
            print(f"\n----- {s} -----\n{blocks[s]}")
        print(f"\n----- Belum Termapping (tail) -----\n{tail or '(kosong — blok dilewati)'}")
        return

    # ---- 4. kirim ----
    if "publish" in args.skip:
        return
    cmd = [sys.executable, "send_group.py", "--caption", opening,
           "--images"] + [str(p) for p in imgs] + \
          ["--image-captions"] + [blocks[s] for s in SHEETS]
    if tail:
        cmd += ["--tail", tail]
    if args.to:
        cmd += ["--to", args.to]
    if args.thread:
        cmd += ["--thread", str(args.thread)]
    if args.no_wa:
        cmd += ["--no-wa"]
    print("\n=== publish (Cell Format) ===", flush=True)
    r = subprocess.run(cmd, cwd=str(ROOT))
    if r.returncode != 0:
        sys.exit(r.returncode)
    # marker anti-dobel: cron wrapper (daily_report_run.py) skip kalau anchor ini
    # sudah pernah terkirim. Ditulis di sini supaya post MANUAL pun tercatat.
    try:
        (ROOT / ".last_sent.json").write_text(
            json.dumps({"anchor": anchor,
                        "ts": datetime.now().isoformat(timespec="seconds")}),
            encoding="utf-8")
    except Exception as e:
        print(f"WARN: gagal tulis marker anti-dobel: {e}", flush=True)
    print("\n✅ Done (Cell Format).")


if __name__ == "__main__":
    main()
