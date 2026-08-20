#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — send results back to the Telegram group via your account.
Posts (optional): caption text, the updated xlsx, table images.

Usage:
  python send_group.py --caption "caption..."
  python send_group.py --xlsx path.xlsx --caption "..."
  python send_group.py --xlsx path.xlsx --images img1.png img2.png --caption "..."
  --to "Target Group" or --to -1001234567890   (default: config send_to, or source group)
"""
import argparse, asyncio, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import yaml
from telegram_client import get_api_credentials, get_session_name, resolve_chat

CFG_PATH = ROOT / "config.yaml"
CFG = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")) if CFG_PATH.exists() else {}

def parse_args():
    TG = CFG.get("telegram", {})
    default_target = TG.get("send_to") or TG.get("group", "Your Telegram Group")
    if str(default_target).strip().lower() == "group":
        default_target = TG.get("group", "Your Telegram Group")

    ap = argparse.ArgumentParser()
    ap.add_argument("--caption", default=None, help="opening caption text (sent as first text message)")
    ap.add_argument("--xlsx", default=None, help="updated report workbook path")
    ap.add_argument("--images", nargs="*", default=None, help="table images (paths or globs)")
    ap.add_argument("--image-captions", nargs="*", default=None,
                    help="captions aligned 1:1 with --images (attach each to its image)")
    ap.add_argument("--to", default=None, help="target group name or id")
    args = ap.parse_args()
    target = args.to or default_target
    return args, target

async def send(client, target, args):
    chat = await resolve_chat(client, target)
    title = getattr(chat, "title", getattr(chat, "id", target))
    print(f"Sending to -> {target} (resolved: {title})")

    if args.caption:
        await client.send_message(chat, args.caption)
        print("[sent] caption")

    if args.images:
        import glob
        paths = []
        for g in args.images:
            paths += glob.glob(g)
        # Preserve the caller's order (publish.py already passes them as
        # A1, SBU, SBT, SBS) so captions stay paired with the right image.
        caps = list(args.image_captions or [])
        for i, img in enumerate(paths):
            p = Path(img)
            if p.exists() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                cap = None
                if caps:
                    # need same count; if fewer, use the last available
                    cap = caps[i] if i < len(caps) else caps[-1]
                await client.send_file(chat, str(p), caption=cap)
                print(f"[sent] image {p.name}" + (" (w/ caption)" if cap else ""))

    if args.xlsx:
        p = Path(args.xlsx)
        if p.exists():
            await client.send_file(chat, str(p))
            print("[sent] xlsx", p.name)
        else:
            print("WARN: xlsx not found:", p, file=sys.stderr)

async def main():
    args, target = parse_args()
    api_id, api_hash = get_api_credentials()
    session = get_session_name()
    from telethon import TelegramClient
    client = TelegramClient(str(ROOT / session), int(api_id), api_hash)
    await client.start()
    try:
        await send(client, target, args)
    finally:
        await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())