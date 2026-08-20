#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — ingest from the configured Telegram FORUM by topic.

Source structure (example — replace with your real topics):
  Topic 'Regional' → regional daily ({prefix}{region}*) + summary ({summary_prefix}{region}*)
  Topic 'National' → national daily ({prefix}_) + summary ({summary_prefix}_)

Usage:
  python ingest.py list
  python ingest.py login
  python ingest.py download                     # newest matching file per (kind, region)
  python ingest.py download --date 2026-08-19   # explicit date
  python ingest.py download --all               # every matching .xlsx found
"""
import argparse, asyncio, json, os, sys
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
CHANNEL = TG.get("channel", "Your Telegram Group")
TOPICS = TG.get("topics", [])

# Data-driven filename mapping. Real deployments put these in config.yaml under
# `telegram.filename:` (see config.example.yaml). The defaults here are the
# pattern used when no config dict is provided. `classify()` maps a filename to
# (region, kind) so the same code works for any company's naming convention.
REGION_KEYWORDS = {
    "south": "R1",   # filename contains '<south>'  -> region 'R1'
    "north": "R2",   # filename contains '<north>'  -> region 'R2'
}
DAILY_PREFIX = "daily"        # '<DAILY_PREFIX>_<region>_<date>.xlsx'
SUMMARY_PREFIX = "summary"    # '<SUMMARY_PREFIX>_<region>_<date>.xlsx'

def classify(fname):
    """Map a data-filename to (region, kind).

    Filenames follow: <prefix><region><...>_<date>.xlsx where <region> is a
    keyword for the region. The keyword → region mapping is intentionally data-
    driven via REGION_KEYWORDS so company-internal naming is not hard-coded here.
    """
    from telethon.tl.types import DocumentAttributeFilename  # noqa: F401
    name = (fname or "").lower()
    region = "NT"  # national default
    for kw, reg in REGION_KEYWORDS.items():
        if kw in name:
            region = reg
            break
    if name.startswith(SUMMARY_PREFIX): kind = "summary"
    elif name.startswith(DAILY_PREFIX): kind = "daily"
    else: kind = None
    return region, kind

def get_fname(doc):
    for a in (getattr(doc, "attributes", None) or []):
        if isinstance(a, DocumentAttributeFilename):
            return a.file_name
    return getattr(doc, "name", None)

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
            p = INCOMING / f"{Path(fname).stem}_{n}.xlsx"; n += 1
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
    finally:
        await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())