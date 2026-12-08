#!/usr/bin/env python3
# Quick targeted scan: Area 1 topic, newest files, look for 2026-08-20 sumbagsel
import asyncio, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import yaml
from telegram_client import get_api_credentials, get_session_name
from telethon import TelegramClient
from telethon.tl.types import DocumentAttributeFilename

CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
AREA1 = None
for t in CFG["telegram"]["topics"]:
    if t["label"] == "Area 1":
        AREA1 = t

def get_fname(doc):
    for a in (getattr(doc, "attributes", None) or []):
        if isinstance(a, DocumentAttributeFilename):
            return a.file_name
    return getattr(doc, "name", None)

async def main():
    api_id, api_hash = get_api_credentials()
    client = TelegramClient(str(ROOT / get_session_name()), int(api_id), api_hash)
    await client.connect()
    chat = await client.get_entity(CFG["telegram"]["channel"])
    print("=== Area 1 topic, newest 40 docs ===")
    n = 0
    async for msg in client.iter_messages(chat, limit=60):
        rt = msg.reply_to
        if rt and (rt.reply_to_top_id or rt.reply_to_msg_id) == AREA1["id"]:
            if not msg.document:
                continue
            fname = get_fname(msg.document)
            if not fname:
                continue
            mark = "  <== TARGET" if "sumbagsel_2026-08-20" in fname else ""
            print(f"  id={msg.id:>7}  {fname:<58} {msg.date:%Y-%m-%d %H:%M}{mark}")
            n += 1
            if n >= 40:
                break
    await client.disconnect()

asyncio.run(main())