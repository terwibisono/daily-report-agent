"""Probe 2: selektor spesifik page daily-report (banner, card, tab, scroll width)."""
import glob, os, json
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8899/dashboard_v5/daily-report/"
CHROME = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium*/chrome-linux*/chrome")))[-1]

with sync_playwright() as p:
    b = p.chromium.launch(headless=True, executable_path=CHROME, args=["--no-sandbox", "--disable-gpu"])
    pg = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
    pg.goto(URL)
    pg.wait_for_timeout(2500)
    info = pg.evaluate("""() => {
      const r = {};
      // semua elemen dengan class mengandung kata kunci
      const pick = (sel) => [...document.querySelectorAll(sel)].slice(0,12).map(el => ({
        tag: el.tagName, id: el.id || null, cls: String(el.className).slice(0,120),
        rect: (({x,y,width,height}) => ({x:Math.round(x),y:Math.round(y),w:Math.round(width),h:Math.round(height)}))(el.getBoundingClientRect()),
        txt: el.textContent.trim().slice(0,60).replace(/\\s+/g,' ')
      }));
      r.tables = pick('table');
      r.scrolls = [...document.querySelectorAll('*')].filter(el => el.scrollWidth > el.clientWidth + 4).slice(0,10)
        .map(el => ({tag: el.tagName, cls: String(el.className).slice(0,80), sw: el.scrollWidth, cw: el.clientWidth}));
      // tombol tab SUMBAGUT dst
      r.btns = [...document.querySelectorAll('button')].map(el => el.textContent.trim()).filter(t => /SUMBA/.test(t));
      // header/banner
      r.headers = [...document.querySelectorAll('header, .sticky, [class*=banner], [class*=head]')].slice(0,10)
        .map(el => ({tag: el.tagName, cls: String(el.className).slice(0,100),
                     rect: (({x,y,width,height}) => ({x:Math.round(x),y:Math.round(y),w:Math.round(width),h:Math.round(height)}))(el.getBoundingClientRect()),
                     txt: el.textContent.trim().slice(0,70).replace(/\\s+/g,' ')}));
      r.docW = document.documentElement.scrollWidth;
      r.cards = [...document.querySelectorAll('div')].filter(el => el.querySelector('table') && el.getBoundingClientRect().height > 100 && el.getBoundingClientRect().height < 4000).slice(0,8)
        .map(el => ({cls: String(el.className).slice(0,80),
                     rect: (({x,y,width,height}) => ({x:Math.round(x),y:Math.round(y),w:Math.round(width),h:Math.round(height)}))(el.getBoundingClientRect())}));
      return r;
    }""")
    print(json.dumps(info, indent=1, ensure_ascii=False))
    b.close()
