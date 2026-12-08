#!/usr/bin/env python3
"""Split flat per-WOK daily targets (Sep-26) into WD/WE ikut pola file nasional.

Metode v2 (revisi Tri 2 Sep):
- Sumber share flat: tabel Tri (WOK_TARGETS), totalnya = target flat AREA 1
  (IO 1861~1860, RE 1777, PS 1464~1463).
- Pola resmi file nasional ih_dst_*.xlsx sheet T6K*: weekday > flat, weekend < flat
  (contoh AREA 1 IO: flat 1860 -> WD 1978, WE 1537).
- Tiap WOK: WD = flat * (WD_region_file / SUM_flat_region), WE = flat * (WE_region_file /
  SUM_flat_region), dibulatkan largest-remainder sehingga jumlah WOK per region
  PERSIS = baris region di file (SBU 816/613, SBT 569/466, SBS 593/458, dst).
  Otomatis AREA 1 total = 1978/1889/1556 dan 1537/1467/1209 (baris AREA di file
  beda +/-1 dari jumlah region utk RE/PS WE — ikut jumlah region).
- Branch = jumlah WOK anggotanya.

Output: targets_2026-09/target_wok_weekday_weekend_2026-09.xlsx + .json
"""
import json
from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR
from pathlib import Path
import openpyxl

ROOT = Path(__file__).resolve().parent
INCOMING = ROOT / "incoming"
OUTDIR = ROOT / "targets_2026-09"
SHEET_OF = {"IO": "T6KIO", "RE": "T6KRE", "PS": "T6KPS"}
METRICS = ("IO", "RE", "PS")

# --- target flat harian per WOK (tabel Tri, Target Daily Sep-26) ---
WOK_TARGETS = [
    ("SUMBAGUT", "BANDA ACEH", "ACEH BARAT SELATAN", 67, 64, 53),
    ("SUMBAGUT", "BANDA ACEH", "BIREUEN GAYO", 69, 66, 54),
    ("SUMBAGUT", "BANDA ACEH", "SABANG ACEH", 73, 70, 57),
    ("SUMBAGUT", "BINJAI", "LANGKAT BINJAI", 51, 49, 40),
    ("SUMBAGUT", "BINJAI", "LANGSA", 47, 44, 36),
    ("SUMBAGUT", "BINJAI", "LHOKSEUMAWE", 40, 38, 32),
    ("SUMBAGUT", "MEDAN", "KOTA MEDAN 1", 95, 91, 75),
    ("SUMBAGUT", "MEDAN", "KOTA MEDAN 2", 59, 56, 46),
    ("SUMBAGUT", "MEDAN", "SERDANG", 30, 29, 24),
    ("SUMBAGUT", "PADANG SIDEMPUAN", "SIDEMPUAN", 28, 27, 22),
    ("SUMBAGUT", "PADANG SIDEMPUAN", "TAPANULI NIAS", 40, 38, 31),
    ("SUMBAGUT", "PEMATANG SIANTAR", "KARO", 26, 25, 20),
    ("SUMBAGUT", "PEMATANG SIANTAR", "SERDANG BEDAGAI", 27, 25, 21),
    ("SUMBAGUT", "PEMATANG SIANTAR", "SIANTAR SAMOSIR", 44, 42, 35),
    ("SUMBAGUT", "RANTAU PRAPAT", "ASAHAN", 15, 14, 12),
    ("SUMBAGUT", "RANTAU PRAPAT", "LABUHAN BATU PADANG LAWAS", 51, 48, 40),
    ("SUMBAGTENG", "BATAM", "BATAM1", 69, 65, 53),
    ("SUMBAGTENG", "BATAM", "TANJUNG PINANG", 24, 23, 18),
    ("SUMBAGTENG", "BUKIT TINGGI", "AGAM", 52, 50, 40),
    ("SUMBAGTENG", "BUKIT TINGGI", "PAYAKUMBUH - PASAMAN", 54, 52, 42),
    ("SUMBAGTENG", "DUMAI", "DUMAI ROKAN HILIR", 38, 36, 29),
    ("SUMBAGTENG", "DUMAI", "ROKAN KUANTAN KAMPAR", 49, 47, 38),
    ("SUMBAGTENG", "PADANG", "PADANG - PESISIR MENTAWAI", 81, 78, 63),
    ("SUMBAGTENG", "PADANG", "SOLOK DHARMASRAYA", 46, 44, 36),
    ("SUMBAGTENG", "PEKANBARU", "INDRAGIRI PELALAWAN", 36, 35, 28),
    ("SUMBAGTENG", "PEKANBARU", "PEKANBARU - SIAK", 92, 88, 71),
    ("SUMBAGSEL", "BENGKULU", "KOTA BENGKULU", 81, 77, 65),
    ("SUMBAGSEL", "BENGKULU", "MUSI RAWAS", 50, 48, 40),
    ("SUMBAGSEL", "JAMBI", "MUARO JAMBI TANJUNG JABUNG", 33, 32, 27),
    ("SUMBAGSEL", "JAMBI", "TEBO BUNGO - KERINCI", 45, 43, 36),
    ("SUMBAGSEL", "LAMPUNG", "KOTA BANDAR LAMPUNG", 56, 53, 45),
    ("SUMBAGSEL", "LAMPUNG", "LAMPUNG BARAT - WAY KANAN", 39, 37, 31),
    ("SUMBAGSEL", "LAMPUNG", "LAMPUNG TENGAH", 45, 43, 36),
    ("SUMBAGSEL", "PALEMBANG", "MUSI BANYUASIN", 42, 40, 34),
    ("SUMBAGSEL", "PALEMBANG", "OGAN KOMERING", 39, 37, 31),
    ("SUMBAGSEL", "PALEMBANG", "PALEMBANG PRABUMULIH", 53, 51, 43),
    ("SUMBAGSEL", "PANGKAL PINANG", "BANGKA SELATAN", 39, 37, 31),
    ("SUMBAGSEL", "PANGKAL PINANG", "BANGKA UTARA", 36, 35, 29),
]
REGIONS = ("SUMBAGUT", "SUMBAGTENG", "SUMBAGSEL")


def pick_latest():
    files = sorted(INCOMING.glob("ih_dst_2???-??-??.xlsx"))
    assert files, "file nasional ih_dst tidak ditemukan di incoming/"
    return files[-1]


def region_wd_we(path):
    """{region: {metric: {'wd': day1, 'we': day5}}} dari sheet T6K* file nasional."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = {}
    for metric, sheet in SHEET_OF.items():
        ws = wb[sheet]
        for r in range(8, ws.max_row + 1):
            nm = ws.cell(r, 2).value
            if nm is None:
                continue
            nm = str(nm).strip()
            if nm in REGIONS:
                wd, we = ws.cell(r, 3).value, ws.cell(r, 7).value
                assert isinstance(wd, (int, float)) and isinstance(we, (int, float)), \
                    f"{sheet}/{nm}: WD/WE bukan angka ({wd}, {we})"
                out.setdefault(nm, {})[metric] = {"wd": int(wd), "we": int(we)}
            elif nm == "AREA":
                break
    wb.close()
    assert all(len(out.get(rg, {})) == 3 for rg in REGIONS), f"region kurang: {sorted(out)}"
    return out


def alloc_largest_remainder(flats, total):
    """Bagi `total` proporsional ke flats, largest-remainder, hasil int semua."""
    s = sum(flats)
    if s == 0:
        return [0] * len(flats)
    ideals = [f * total / s for f in flats]
    base = [int(Decimal(x).to_integral_value(rounding=ROUND_FLOOR)) for x in ideals]
    resid = total - sum(base)
    order = sorted(range(len(flats)), key=lambda i: (-(ideals[i] - base[i]), -flats[i], i))
    for i in order[:resid]:
        base[i] += 1
    return base


def main():
    f_nat = pick_latest()
    rw = region_wd_we(f_nat)
    print(f"sumber pola WD/WE: {f_nat.name}")

    rows = [dict(region=rg, branch=br, wok=wok, flat={"IO": io, "RE": re_, "PS": ps})
            for rg, br, wok, io, re_, ps in WOK_TARGETS]

    # alokasi WD & WE per region per metrik, dipatok = angka file
    alloc = {}  # (region, metric) -> ([wd...],[we...]) urut sama dgn rows
    print("\npatokan region (file): WD/WE -> hasil alokasi WOK")
    for rg in REGIONS:
        idx = [i for i, r in enumerate(rows) if r["region"] == rg]
        for m in METRICS:
            flats = [rows[i]["flat"][m] for i in idx]
            sflat = sum(flats)
            twd, twe = rw[rg][m]["wd"], rw[rg][m]["we"]
            wds = alloc_largest_remainder(flats, twd)
            wes = alloc_largest_remainder(flats, twe)
            alloc[(rg, m)] = (dict(zip(idx, wds)), dict(zip(idx, wes)))
            print(f"  {rg:10} {m}: flat {sflat:>4} -> WD {twd:>4} (x{twd/sflat:.4f})  "
                  f"WE {twe:>4} (x{twe/sflat:.4f}) | cek {sum(wds)==twd and sum(wes)==twe}")

    for i, r in enumerate(rows):
        rg = r["region"]
        r["wd"] = {m: alloc[(rg, m)][0][i] for m in METRICS}
        r["we"] = {m: alloc[(rg, m)][1][i] for m in METRICS}

    # branch = jumlah WOK
    branches = {}
    for r in rows:
        b = branches.setdefault((r["region"], r["branch"]),
                                {m: {"wd": 0, "we": 0, "flat": 0} for m in METRICS})
        for m in METRICS:
            b[m]["flat"] += r["flat"][m]
            b[m]["wd"] += r["wd"][m]
            b[m]["we"] += r["we"][m]

    # area total utk verifikasi
    area = {m: {"flat": 0, "wd": 0, "we": 0} for m in METRICS}
    for r in rows:
        for m in METRICS:
            area[m]["flat"] += r["flat"][m]
            area[m]["wd"] += r["wd"][m]
            area[m]["we"] += r["we"][m]
    print("\nverifikasi AREA 1 (hasil alokasi vs patokan Tri):")
    print("  flat:", {m: area[m]["flat"] for m in METRICS}, "(Tri: IO 1860 RE 1777 PS 1463)")
    print("  WD  :", {m: area[m]["wd"] for m in METRICS}, "(Tri: IO 1978 RE 1889 PS 1556)")
    print("  WE  :", {m: area[m]["we"] for m in METRICS}, "(Tri: IO 1537 RE 1468 PS 1208)")

    OUTDIR.mkdir(exist_ok=True)
    json.dump({"method": "v2 flat->WD uplift / WE discount, dipatok baris region file nasional",
               "source": f_nat.name, "wok": rows,
               "branch": [{"region": k[0], "branch": k[1], **v} for k, v in branches.items()]},
              open(OUTDIR / "target_wok_weekday_weekend_2026-09.json", "w"),
              ensure_ascii=False, indent=1)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Target WOK Sep-26"
    hdr = ["REGION", "BRANCH", "WOK"]
    for m in METRICS:
        hdr += [f"{m} Flat", f"{m} Weekday", f"{m} Weekend"]
    ws.append(hdr)
    for r in rows:
        line = [r["region"], r["branch"], r["wok"]]
        for m in METRICS:
            line += [r["flat"][m], r["wd"][m], r["we"][m]]
        ws.append(line)
    ws.append([])
    ws.append(["BRANCH TOTAL (jumlah WOK)"])
    ws.append(["REGION", "BRANCH"] + sum([[f"{m} WD", f"{m} WE"] for m in METRICS], []))
    for (rg, br), v in branches.items():
        line = [rg, br]
        for m in METRICS:
            line += [v[m]["wd"], v[m]["we"]]
        ws.append(line)
    ws.append([])
    ws.append(["AREA 1 TOTAL", "", ""] + sum([[area[m]["wd"], area[m]["we"]] for m in METRICS], []))
    for c, w in zip("ABCDEFGHI", (14, 20, 26, 9, 11, 11, 9, 11, 11)):
        ws.column_dimensions[c].width = w
    for c in ("A1", "B1", "C1"):
        pass
    xlsx = OUTDIR / "target_wok_weekday_weekend_2026-09.xlsx"
    wb.save(xlsx)
    print(f"\nOK -> {xlsx}")
    print(f"OK -> {OUTDIR / 'target_wok_weekday_weekend_2026-09.json'}")


if __name__ == "__main__":
    main()
