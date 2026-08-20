#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily Report Agent — shared Telethon helpers.
Loads Telegram account credentials from .env, builds a Telethon client
resolving to a chat by name, and provides download/send utilities.
"""
import os, sys, asyncio
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# ---- load .env (simple, no dotenv dependency) ----
def load_dotenv(path=ROOT / ".env"):
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env

ENV = load_dotenv()

def get_api_credentials():
    api_id = ENV.get("TELEGRAM_API_ID") or os.environ.get("TELEGRAM_API_ID")
    api_hash = ENV.get("TELEGRAM_API_HASH") or os.environ.get("TELEGRAM_API_HASH")
    if not api_id or not api_hash or api_hash == "your_api_hash_here":
        raise SystemExit(
            "ERROR: TELEGRAM_API_ID and TELEGRAM_API_HASH must be set in: "
            + str(ROOT / ".env")
            + "\nGet them at https://my.telegram.org -> API development tools."
        )
    return str(api_id).strip(), api_hash.strip()

def get_session_name():
    return ENV.get("TELEGRAM_SESSION") or "telegram_session"

async def resolve_chat(client, target):
    """target may be a numerical chat_id, '@username', or a title string."""
    target = str(target).strip()
    # numeric id -> direct
    if target.lstrip("-").isdigit():
        from telethon.tl.types import PeerChat, PeerChannel
        val = int(target)
        if val > 0:
            return await client.get_entity(PeerChannel(val))
        return await client.get_entity(PeerChat(-val))
    # @username or exact
    try:
        return await client.get_entity(target)
    except Exception:
        pass
    # fallback: search dialogs by title
    async for d in client.iter_dialogs():
        title = getattr(d.entity, "title", None) or getattr(d.entity, "name", None) or ""
        if title and title.strip().lower() == target.lower():
            return d.entity
    raise SystemExit(f"ERROR: could not find chat titled '{target}' in your dialogs.")


def get_group_name():
    """Only a fallback title — actual resolution happens in async context."""
    return os.environ.get("YOUR_GROUP_ENV", "Your Telegram Group")