#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — ingest from the Hesti Scheduler Reporting FORUM by topic.

Source structure (confirmed):
  Topic 'Area 1'   (id 11576) → regional daily (ih_dst_sumbag*) + summary (ih_daily_summary_sumbag*)
  Topic 'IH Daily' (id 8678)  → national daily (ih_dst_) + summary (ih_daily_summary_)

Usage:
  python ingest.py list
  python ingest.py login
  python ingest.py download                     # newest matching file per (kind, region)
  python ingest.py download --date 2026-08-19   # explicit date
  python ingest.py download --all               # every matching .xlsx found
"""
import argparse, asyncio, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import yaml
from telegram_client import get_api_credentials, get_session_name
from telethon.tl.types import DocumentAttributeFilename

CONFIG_PATH = ROOT / "config.yaml"
def load_config():
    if not CONFIG_PATH.exists():
        raise SystemExit("ERROR: config.yaml not found")
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))

CFG = load_config()
PG = CFG.get("paths", {})
INCOMING = Path(PG.get("incoming", ROOT / "incoming"))
STATE = Path(PG.get("state", ROOT / "state.json"))
TG = CFG.get("telegram", {})
CHANNEL = TG.get("channel", "Hesti Scheduler Reporting")
TOPICS = TG.get("topics", [])

def classify(fname):
    name = (fname or "").lower()
    if "sumbagut" in name: region = "SBU"
    elif "sumbagteng" in name: region = "SBT"
    elif "sumbagsel" in name: region = "SBS"
    else: region = "NT"
    if name.startswith("ih_daily_summary"): kind = "summary"
    elif name.startswith("ih_dst_"): kind = "daily"
    else: kind = None
    return region, kind

def get_fname(doc):
    for a in (getattr(doc, "attributes", None) or []):
        if isinstance(a, DocumentAttributeFilename):
            return a.file_name
    return getattr(doc, "name", None)

def norm_name(fname):
    """Hesti 23 Okt 2026: file baru bawa penanda '_adm' (format City Adm).

    Disimpan TANPA '_adm' biar semua konsumer lama (publish.py, d2d_data_rebuild.py
    yang glob `ih_dst_<region>_<tgl>.xlsx`) jalan apa adanya.
    """
    return re.sub(r"_adm(?=_|\.)", "", fname or "", flags=re.I)

async def get_session():
    from telethon import TelegramClient
    api_id, api_hash = get_api_credentials()
    session = get_session_name()
    client = TelegramClient(str(ROOT / session), int(api_id), api_hash)
    await client.connect()          # session already authorized; connect (no re-start)
    return client

async def iter_topic(client, chat, topic_id):
    async for msg in client.iter_messages(chat):
        rt = msg.reply_to
        if rt and (rt.reply_to_top_id or rt.reply_to_msg_id) == topic_id:
            yield msg

async def list_topic(client, chat, topic):
    print(f"=== Topic [{topic['label']}] (id {topic['id']}) ===")
    n = 0
    async for msg in iter_topic(client, chat, topic["id"]):
        if not msg.document:
            continue
        fname = get_fname(msg.document)
        if fname:
            print(f"  id={msg.id:>7}  {fname:<58} {msg.date:%Y-%m-%d %H:%M}")
            n += 1
    print(f"  -> {n} file(s)\n")

async def download_topic(client, chat, topic, date_filter, all_files, seen, downloaded):
    label = topic["label"]
    progress = {}
    async for msg in iter_topic(client, chat, topic["id"]):
        if not msg.document:
            continue
        fname = get_fname(msg.document)
        if not fname or not fname.lower().endswith(".xlsx"):
            continue
        fname = norm_name(fname)
        region, kind = classify(fname)
        if kind is None:
            continue
        if date_filter and date_filter not in fname:
            continue
        # track latest per (region, kind) so we don't grab an earlier date twice
        key = (region, kind)
        prev = progress.get(key)
        if prev is None or (prev[0].date is not None and msg.date > prev[0].date):
            progress[key] = (msg, fname)
    # Collect newest preferred set
    entries = sorted(progress.values(), key=lambda x: x[0].id, reverse=True)
    for msg, fname in entries:
        if msg.id in seen:
            print(f"  SKIP seen id={msg.id} {fname}")
            continue
        dest = INCOMING / fname
        p = dest; n = 1
        while p.exists():
            # file dengan nama sama sudah ada: kalau ukurannya identik = file yang sama
            # (mis. re-scan topic), skip. Beda ukuran = kemungkinan re-upload koreksi → simpan _n.
            try:
                if p.stat().st_size == (msg.document.size or -1):
                    print(f"  SKIP sudah ada (size sama) {p.name}")
                    seen.add(msg.id)
                    p = None
                    break
            except OSError:
                pass
            p = INCOMING / f"{Path(fname).stem}_{n}.xlsx"; n += 1
        if p is None:
            continue
        print(f"  DOWNLOAD id={msg.id} {fname} -> {p}")
        try:
            await client.download_media(msg, file=str(p))
            downloaded.append(fname)
            seen.add(msg.id)
            print(f"    ✓ downloaded {msg.id}")
        except Exception as e:
            print(f"  FAIL {fname}: {e}")

async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["list", "download", "login"])
    ap.add_argument("--date", default=None)
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()

    client = await get_session()
    try:
        if args.mode == "login":
            me = await client.get_me()
            print("Logged in as:", me.first_name, me.username or "", me.id if me else "")
            return
        chat = await client.get_entity(CHANNEL)
        print(f"Connected to channel: {getattr(chat,'title',CHANNEL)}")
        if args.mode == "list":
            for t in TOPICS:
                await list_topic(client, chat, t)
            return
        # download
        INCOMING.mkdir(parents=True, exist_ok=True)
        state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
        seen = set(state.get("seen", []))
        downloaded = []
        for t in TOPICS:
            print(f"--- downloading from '{t['label']}' ---")
            await download_topic(client, chat, t, args.date, args.all, seen, downloaded)
        state["seen"] = sorted(seen)
        STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
        print(f"\nDownloaded {len(downloaded)} new file(s) -> {INCOMING}")
        # Exit 3 when nothing new: lets cron wrappers skip the rest of the
        # pipeline (no duplicate publishes for stale data).
        if len(downloaded) == 0:
            print("No new files; skipping pipeline.", file=sys.stderr)
            sys.exit(3)
    finally:
        await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())