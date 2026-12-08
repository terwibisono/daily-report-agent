#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — send results back to the Telegram group AS THE BOT
via Bot API (no user session needed), so the gateway bot never receives the
report burst as inbound messages (it never receives its own messages) ->
no "Interrupting current task" acks in the report topic.
Target chat id must be numeric (Bot API cannot resolve by name).

Posts (optional): caption text, table images, the updated xlsx.

Usage:
  python send_group.py --caption "caption..."
  python send_group.py --xlsx path.xlsx --caption "..."
  python send_group.py --xlsx path.xlsx --images img1.png img2.png --caption "..."
  --to -1001234567890   (default: config send_to)
"""
import argparse, glob, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import yaml
from telegram_client import bot_send_message, bot_send_photo, bot_send_document

HERMES = shutil.which("hermes") or "/home/ubuntu/.local/bin/hermes"

CFG_PATH = ROOT / "config.yaml"
CFG = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")) if CFG_PATH.exists() else {}


def parse_args():
    TG = CFG.get("telegram", {})
    default_target = TG.get("send_to") or TG.get("group", "Hesti Scheduler Reporting")
    if str(default_target).strip().lower() == "group":
        default_target = TG.get("group", "Hesti Scheduler Reporting")

    ap = argparse.ArgumentParser()
    ap.add_argument("--caption", default=None, help="opening caption text (sent as first text message)")
    ap.add_argument("--xlsx", default=None, help="updated report workbook path")
    ap.add_argument("--images", nargs="*", default=None, help="table images (paths or globs)")
    ap.add_argument("--image-captions", nargs="*", default=None,
                    help="captions aligned 1:1 with --images (attach each to its image)")
    ap.add_argument("--to", default=None, help="target chat id (numeric)")
    ap.add_argument("--tail", default=None,
                    help="teks tambahan yang dikirim SETELAH semua gambar (blok paling bawah)")
    ap.add_argument("--thread", type=int, default=None,
                    help="forum topic message_thread_id to post into (for topic groups)")
    ap.add_argument("--no-wa", action="store_true",
                    help="jangan mirror ke WhatsApp (default: mirror)")
    args = ap.parse_args()
    target = args.to or default_target
    # thread: explicit flag wins; else config default (cron runs use config)
    thread = args.thread if args.thread is not None else TG.get("send_thread")
    return args, target, thread


def send_whatsapp(caption, images, image_captions, tail=None):
    """Mirror the report to Tri's WhatsApp home channel (self-chat).

    Fail-open: any WA error is logged as a warning and never changes the
    exit code / never blocks the primary Telegram publish.
    """
    try:
        msgs = ([caption] if caption else []) + [
            f"MEDIA:{p} {cap}".strip()
            for p, cap in zip(images, image_captions or [])
        ]
        if tail:
            msgs.append(tail)
        for m in msgs:
            r = subprocess.run([HERMES, "send", "--to", "whatsapp", m],
                               capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                print(f"WARN: whatsapp send rc={r.returncode}: "
                      f"{(r.stdout + r.stderr).strip()[:200]}", file=sys.stderr)
            else:
                print("[wa] sent", m.split()[0] if m.startswith("MEDIA:") else "caption")
    except Exception as e:
        print(f"WARN: whatsapp send skipped: {e}", file=sys.stderr)


def send(target, thread, args):
    if not str(target).lstrip("-").isdigit():
        sys.exit(f"ERROR: target must be a numeric chat id for Bot API, got: {target}")
    print(f"Sending to -> {target}" + (f" thread={thread}" if thread else "") + " (via bot)")

    paths = []
    caps = []
    if args.caption:
        m = bot_send_message(target, args.caption, thread=thread)
        print(f"[sent] caption (id {m.get('message_id')})")

    if args.images:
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
                m = bot_send_photo(target, str(p), caption=cap, thread=thread)
                print(f"[sent] image {p.name} (id {m.get('message_id')})"
                      + (" (w/ caption)" if cap else ""))

    if args.xlsx:
        p = Path(args.xlsx)
        if p.exists():
            bot_send_document(target, str(p), thread=thread)
            print("[sent] xlsx", p.name)
        else:
            print("WARN: xlsx not found:", p, file=sys.stderr)

    if getattr(args, "tail", None):
        m = bot_send_message(target, args.tail, thread=thread)
        print(f"[sent] tail/blok bawah (id {m.get('message_id')})")

    # Mirror to WhatsApp after Telegram succeeded (fail-open).
    if getattr(args, "no_wa", False):
        print("[wa] dilewati (--no-wa)")
    else:
        send_whatsapp(args.caption, paths, caps, getattr(args, "tail", None))


def main():
    args, target, thread = parse_args()
    send(target, thread, args)


if __name__ == "__main__":
    main()