#!/usr/bin/env python3
"""Screenshot dashboard /daily-report/ → out/dash_A1.png + dash_SBU/SBT/SBS.png.

- dash_A1  : card tabel Region (IO/RE/PS Daily+MtD, ACH) — pengganti xlsx_A1.png
- dash_Sxx : card DETAIL PER WOK per tab region — pengganti xlsx_SBU/SBT/SBS.png
Jalan pakai venv: /home/ubuntu/tigereyes/pipelines/d2d_shot/.venv/bin/python (playwright).
Syarat: server 8899 hidup (serve /home/ubuntu/tigereyes/site).

Versi CELL FORMAT (--format cell): set localStorage `dash.salesFmt=cell`, halaman
baca data_cell.json (branch → cluster → cell); output jadi
out/dash_cell_A1|SBU|SBT|SBS.png supaya versi Old tidak ketimpa.
"""
import argparse, glob, os, sys
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "out")
URL = "http://127.0.0.1:8899/dashboard_v6/daily-report/"


TABS = [("SBU", "SUMBAGUT"), ("SBT", "SUMBAGTENG"), ("SBS", "SUMBAGSEL")]

# ───────────── v7.77 (04 Okt 2026): konek ke dashboard v6 yang sudah di-redesign ─────────────
# Tabel sekarang: <section id="xshot-main" class="xshot rt-card"> (utama) dan
# <section id="xshot-detail" class="xshot rt-card"> (detail per region, tab di ".rt-seg button").
# Bukan lagi div.rounded-2xl + get_by_role("button") seperti v5.
import re as _re

PRESET_BASE = ("try{localStorage.setItem('v5-dashboard-mode','household');"
               "localStorage.setItem('v5-dashboard-mode-decided','1');")
PRESET_EXTRAS = ("localStorage.setItem('tour.auto.daily-report','off');"
                 "}catch(e){}")


def preset_js(fmt):
    """Init script: mode household + format Old/Cell (dash.salesFmt)."""
    extra = ""
    if fmt == "cell":
        extra = "localStorage.setItem('dash.salesFmt','cell');"
    return PRESET_BASE + extra + PRESET_EXTRAS


def pick_chrome():
    # CHROME_PATH dulu (dipakai kalau ms-playwright kosong/beda versi), lalu bundle playwright,
    # lalu Chrome for Testing punya .agent-browser.
    env = os.environ.get("CHROME_PATH")
    if env and os.path.exists(env):
        return env
    for pat in ("~/.cache/ms-playwright/chromium*/chrome-linux*/chrome",
                "~/.agent-browser/browsers/chrome-*/chrome"):
        c = sorted(glob.glob(os.path.expanduser(pat)))
        if c:
            return c[-1]
    return None


def prep_page(pg, url, min_rows, fmt="old"):
    """Buka halaman v6, lewati chooser/preload/popup log update, tunggu tabel penuh."""
    pg.add_init_script(preset_js(fmt))
    pg.goto(url, wait_until="load")
    try:  # PreloadGate (unduh JSON awal sesi ~177MB di context fresh) nutupin layar sampai selesai
        pg.wait_for_selector('[data-test="preload-gate"]', state="detached", timeout=120000)
    except Exception:
        pass
    # FIX 8 Okt 2026: gate-nya fixed z-60 nutupin SEMUA card; kalau preload >timeout,
    # jangan pernah shoot dengan overlay — sembunyikan paksa via CSS (konten udah ke-render
    # di bawahnya; tabel udah muncul sebelum gate ilang, jadi aman).
    pg.add_style_tag(content='[data-test="preload-gate"]{display:none!important}'
                             '#updlog{display:none!important}.xshot-hide{display:none!important}'
                             '*,*::before,*::after{animation:none!important;'
                             'transition:none!important;scroll-behavior:auto!important}')
    pg.emulate_media(reduced_motion="reduce")
    pg.wait_for_selector("section.rt-card table", timeout=30000)
    pg.wait_for_function(
        "(n) => { const t = document.querySelectorAll('section.rt-card table');"
        " return t.length >= 1 && t[0].querySelectorAll('tbody tr').length >= n; }",
        arg=min_rows, timeout=30000)
    # jangan shoot selama card utama masih ketutup overlay apapun (elementFromPoint)
    pg.wait_for_function(
        "() => { const m = document.querySelector('#xshot-main'); if (!m) return false;"
        " const r = m.getBoundingClientRect();"
        " const t = document.elementFromPoint(r.left + r.width/2, Math.max(r.top + 40, 1));"
        " return !!t && (m === t || m.contains(t)); }",
        timeout=30000)
    pg.wait_for_timeout(800)
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(300)


def region_tab(pg, name):
    """Klik tab region di card detail (match tanpa peduli huruf besar/kecil)."""
    btn = pg.locator("#xshot-detail .rt-seg button").filter(
        has_text=_re.compile(r"^\s*" + _re.escape(name) + r"\s*$", _re.I))
    btn.first.click(timeout=10000)
    pg.wait_for_timeout(500)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--format", choices=["old", "cell"], default="old",
                    help="old = data.json (WOK) · cell = data_cell.json (cluster/cell)")
    args = ap.parse_args()
    fmt = args.format
    pfx = "dash_cell_" if fmt == "cell" else "dash_"

    os.makedirs(OUT, exist_ok=True)
    made = []
    with sync_playwright() as p:
        chrome = pick_chrome()
        kw = {"executable_path": chrome} if chrome else {}
        b = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-gpu"], **kw)
        pg = b.new_page(viewport={"width": 1880, "height": 1750},
                        device_scale_factor=2)
        # Preload gate halaman nge-fetch ~40 report JSON (±200 MB) di context fresh —
        # renderer OOM ("Target crashed") di VM 3,7 GB. Blokir semua JSON selain yang
        # dipakai halaman daily-report; gate tetap kebuka (fetch gagal dianggap selesai).
        keep = {"data.json", "data_cell.json", "targets.json", "daily_report.json",
                "preload_sizes.json"}
        def _route(route):
            u = route.request.url.split("?")[0]
            if u.endswith(".json") and u.rsplit("/", 1)[-1] not in keep:
                return route.abort()
            return route.continue_()
        pg.route("**/*.json", _route)
        prep_page(pg, URL, min_rows=3, fmt=fmt)

        main_card = pg.locator("#xshot-main")
        detail_card = pg.locator("#xshot-detail")
        if main_card.count() < 1 or detail_card.count() < 1:
            print("!! card #xshot-main / #xshot-detail nggak ketemu", file=sys.stderr)
            sys.exit(2)

        # Guard cell: halaman HARUS benar-benar sudah di mode Cell (kalau
        # localStorage gagal / data_cell.json nggak ada, jangan shoot format Old
        # pakai nama file cell).
        if fmt == "cell":
            try:
                ttl = detail_card.locator(".rt-title").inner_text()
            except Exception:
                ttl = ""
            if "cluster" not in ttl.lower():
                print(f"!! halaman belum di Cell Format (judul detail: {ttl!r})",
                      file=sys.stderr)
                sys.exit(3)

        # 1) A1 = tabel Region (card utama)
        f = os.path.join(OUT, f"{pfx}A1.png")
        main_card.screenshot(path=f, animations="disabled", timeout=60000)
        made.append(f)

        # 2) per-WOK / per-Cluster: klik tiap tab region, shot card detail
        for label, tab in TABS:
            region_tab(pg, tab)
            f = os.path.join(OUT, f"{pfx}{label}.png")
            detail_card.screenshot(path=f, animations="disabled", timeout=60000)
            made.append(f)

        # sanity full page
        pg.screenshot(path=os.path.join(OUT, f"{pfx}full.png"))
        b.close()

    for f in made:
        print(f, os.path.getsize(f))
    print("OK", len(made), "gambar", f"(format {fmt})")


if __name__ == "__main__":
    main()
