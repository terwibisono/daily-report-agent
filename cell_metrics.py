#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report (versi Cell) — metrik PS per entitas dari data_cell.json.

Sumber: data_cell.json dashboard v6 (ih_nas yang tiap sales dipetakan
kab_adm -> cell -> cluster -> branch -> region).

Definisi kolom PERSIS sama dengan app/composables/useRegionReport.ts supaya
angka caption == angka di gambar dashboard:
  real = PS tanggal anchor (H-1)
  mtd  = PS akumulasi tanggal 1..anchor
  wow  = real vs real H-7                      (fraksi, mis. -0.465)
  mom  = MtD vs MtD bulan lalu tanggal sama    (kalau bulan anchor sudah tutup: vs bulan lalu PENUH)
Semua nilai wow/mom dikembalikan sebagai FRAKSI (bukan persen) supaya
langsung cocok dengan helper caption.py (pct() mengalikan 100).

Level entitas: AREA 1 / region / branch / CLUSTER (level bawah versi Cell).

Usage:
  python3 cell_metrics.py [data_cell.json] [out.json]
"""
import calendar
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

DEFAULT_DATA = os.environ.get(
    "DATA_CELL", "/home/ubuntu/tigereyes/site/dashboard_v6/data_cell.json")


def _add_days(s, n):
    return (date.fromisoformat(s) + timedelta(days=n)).isoformat()


def _prev_month(s):
    y, m = int(s[:4]), int(s[5:7])
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def _days_in_month(s):
    y, m = int(s[:4]), int(s[5:7])
    return calendar.monthrange(y, m)[1]


def load(path=None):
    """Baca data_cell.json, kembalikan dict metrik siap-pakai caption."""
    p = Path(path or DEFAULT_DATA)
    if not p.exists():
        raise FileNotFoundError(f"data_cell.json tidak ada: {p}")
    d = json.loads(p.read_text(encoding="utf-8"))
    dates = d.get("dates_ev") or []
    if not dates:
        raise ValueError("data_cell.json tanpa dates_ev")
    di = {t: i for i, t in enumerate(dates)}
    WC = d.get("wok_cl") or []          # index cluster per cell (wok)
    regions = d.get("regions") or []
    branches = d.get("branches") or []
    clusters = d.get("clusters") or []
    # cell yang nggak ke-mapping: nama "BELUM TER-MAPPING · <BRANCH>" (cluster "BELUM TER-MAPPING").
    # Baris ini tetap punya branch sales asli → tetap ikut total branch/region/Area 1;
    # di sini cuma dipisah supaya bisa ditampilkan sebagai blok sendiri.
    woks = d.get("woks") or []
    UNM = {i for i, n in enumerate(woks) if str(n).startswith("BELUM")}

    # ---- akumulasi PS (indeks 8) per (tanggal, entitas) — sama spt dashboard ----
    byReg, byBr, byCl, tot = {}, {}, {}, {}
    byBrUnm, byUnm = {}, {}
    brReg, clBr = {}, {}
    for u in d.get("daily_events") or []:
        di_, ri, bi, wi, v = u[0], u[1], u[2], u[3], u[8]
        tot[di_] = tot.get(di_, 0) + v
        k = di_ * 64 + ri
        byReg[k] = byReg.get(k, 0) + v
        k = di_ * 4096 + bi
        byBr[k] = byBr.get(k, 0) + v
        if wi in UNM:
            byBrUnm[k] = byBrUnm.get(k, 0) + v
            byUnm[di_] = byUnm.get(di_, 0) + v
        brReg.setdefault(bi, ri)
        if wi < len(WC):
            ci = WC[wi]
            if ci is not None and ci >= 0:
                k = di_ * 1024 + ci
                byCl[k] = byCl.get(k, 0) + v
                clBr.setdefault(ci, bi)

    anchor = dates[-1]
    mon, dom = anchor[:7], int(anchor[8:10])
    pm = _prev_month(mon)
    pm_days = _days_in_month(pm)
    closed = dom == _days_in_month(mon)
    h7 = _add_days(anchor, -7)

    def cells(src, keyfn, ent):
        def get(dt):
            return src.get(keyfn(di[dt], ent), 0) if dt in di else 0

        real = get(anchor)
        mtd = sum(get(f"{mon}-{i:02d}") for i in range(1, dom + 1))
        r7 = get(h7)
        wow = (real - r7) / r7 if r7 else None
        pm_full = sum(get(f"{pm}-{i:02d}") for i in range(1, pm_days + 1))
        pm_same = sum(get(f"{pm}-{i:02d}") for i in range(1, dom + 1))
        ref = pm_full if closed else pm_same
        mom = (mtd - ref) / ref if ref else None
        return {"h1": real, "wow": wow, "mtd": mtd, "mom": mom}

    def area_cells():
        def get(dt):
            return tot.get(di[dt], 0) if dt in di else 0

        real = get(anchor)
        mtd = sum(get(f"{mon}-{i:02d}") for i in range(1, dom + 1))
        r7 = get(h7)
        pm_full = sum(get(f"{pm}-{i:02d}") for i in range(1, pm_days + 1))
        pm_same = sum(get(f"{pm}-{i:02d}") for i in range(1, dom + 1))
        ref = pm_full if closed else pm_same
        return {"h1": real, "mtd": mtd,
                "wow": (real - r7) / r7 if r7 else None,
                "mom": (mtd - ref) / ref if ref else None}

    reg_m = {n: cells(byReg, lambda d_, e: d_ * 64 + e, i)
             for i, n in enumerate(regions)}
    br_m = {n: cells(byBr, lambda d_, e: d_ * 4096 + e, i)
            for i, n in enumerate(branches)}
    cl_m = {}
    for ci, n in enumerate(clusters):
        cl_m[n] = cells(byCl, lambda d_, e: d_ * 1024 + e, ci)

    # cluster -> (region, branch): bi dari clBr (hasil event), region dari brReg
    cl_region = {}
    for ci, n in enumerate(clusters):
        bi = clBr.get(ci)
        if bi is None or bi >= len(branches):
            continue
        ri = brReg.get(bi)
        if ri is None or ri >= len(regions):
            continue
        cl_region[n] = (regions[ri], branches[bi])

    # baris "BELUM TER-MAPPING" — blok sendiri di luar region/A1 (angka tetap
    # kehitung di total branch/region/Area 1, ini cuma potongannya)
    unm_branches = {n: cells(byBrUnm, lambda d_, e: d_ * 4096 + e, i)
                    for i, n in enumerate(branches)}
    unm_total = cells(byUnm, lambda d_, e: d_, 0)

    return {"anchor": anchor, "month": mon, "closed": closed,
            "source": d.get("source"), "generated": d.get("generated"),
            "area": area_cells(), "regions": reg_m, "branches": br_m,
            "clusters": cl_m, "cluster_region": cl_region,
            "unmapped": {"total": unm_total, "branches": unm_branches,
                         "cells": [woks[i] for i in sorted(UNM)]}}


if __name__ == "__main__":
    arg1 = sys.argv[1] if len(sys.argv) > 1 else None
    arg2 = sys.argv[2] if len(sys.argv) > 2 else None
    M = load(arg1)
    print(json.dumps({k: v for k, v in M.items() if k != "clusters"},
                     indent=1, ensure_ascii=False))
    print("clusters:", len(M["clusters"]), "| anchor:", M["anchor"],
          "| closed:", M["closed"])
    if arg2:
        Path(arg2).write_text(json.dumps(M, indent=1, ensure_ascii=False),
                              encoding="utf-8")
        print("Wrote ->", arg2, file=sys.stderr)
