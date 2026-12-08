"""Probe struktur DOM page /dashboard_v5/daily-report/ — cari section per-sheet (A1/SBU/SBT/SBS)."""
import glob, os
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8899/dashboard_v5/daily-report/"
OUT = "/home/ubuntu/tigereyes/pipelines/daily-report-agent/out"
os.makedirs(OUT, exist_ok=True)
CHROME = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium*/chrome-linux*/chrome")))[-1]

with sync_playwright() as p:
    b = p.chromium.launch(headless=True, executable_path=CHROME, args=["--no-sandbox", "--disable-gpu"])
    pg = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
    pg.goto(URL)
    pg.wait_for_timeout(2500)
    info = pg.evaluate("""() => {
      const out = {title: document.title, sections: []};
      document.querySelectorAll('section, .card, [id]').forEach(el => {
        if (el.id || el.tagName === 'SECTION' || el.className.includes('card'))
          out.sections.push({tag: el.tagName, id: el.id, cls: String(el.className).slice(0,80),
                             text: el.textContent.slice(0, 100).replace(/\\s+/g,' ')});
      });
      out.sections = out.sections.slice(0, 40);
      out.h2s = [...document.querySelectorAll('h1,h2,h3,h4')].map(h => h.textContent.trim().slice(0,60)).slice(0, 30);
      out.bodyLen = document.body.textContent.length;
      return out;
    }""")
    import json
    print(json.dumps(info, indent=1, ensure_ascii=False))
    pg.screenshot(path=f"{OUT}/probe_top.png", full_page=False)
    pg.screenshot(path=f"{OUT}/probe_full.png", full_page=True)
    b.close()
print("OK")
