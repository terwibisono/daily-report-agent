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
    return ENV.get("TELEGRAM_SESSION") or "hesti_report"

async def resolve_chat(client, target):
    """target may be a numerical chat_id, '@username', or a title string."""
    target = str(target).strip()
    # numeric id -> direct
    if target.lstrip("-").isdigit():
        val = int(target)
        # -100... ids are supergroups/channels (PeerChannel); plain negative
        # ids are small groups (PeerChat). Fall back to iter_dialogs by id,
        # which resolves even when the entity isn't in Telethon's cache.
        try:
            from telethon.tl.types import PeerChat, PeerChannel
            if str(val).startswith("-100"):
                return await client.get_entity(PeerChannel(abs(val)))
            if val < 0:
                return await client.get_entity(PeerChat(abs(val)))
            return await client.get_entity(PeerChannel(val))
        except Exception:
            pass
        async for d in client.iter_dialogs():
            if d.id == val:
                return d.entity
        raise SystemExit(f"ERROR: could not find chat id {target} in your dialogs.")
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
    return os.environ.get("HESTI_GROUP", "Hesti Scheduler Reporting")


# ---- Bot API send helpers (post reports AS the bot, not the user session) ----
# The gateway bot never receives its own messages, so posting as the bot means
# the report burst does NOT become inbound messages -> no "Interrupting" acks.
import requests as _requests


def get_bot_token():
    """Bot token: env var or project .env, else the Hermes gateway .env."""
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() or ENV.get("TELEGRAM_BOT_TOKEN", "").strip()
    if tok:
        return tok
    hermes_env = Path.home() / ".hermes" / ".env"
    if hermes_env.exists():
        for line in hermes_env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.partition("=")[2].strip().strip('"').strip("'")
    raise SystemExit("ERROR: TELEGRAM_BOT_TOKEN not found (env, project .env, or ~/.hermes/.env)")


def _bot_url(method):
    return f"https://api.telegram.org/bot{get_bot_token()}/{method}"


def _bot_check(resp):
    j = resp.json()
    if not j.get("ok"):
        raise RuntimeError(f"Bot API {resp.url.split('/')[-1]} failed: {j.get('description')}")
    return j["result"]


def bot_send_message(chat_id, text, thread=None):
    data = {"chat_id": str(chat_id), "text": text}
    if thread:
        data["message_thread_id"] = int(thread)
    return _bot_check(_requests.post(_bot_url("sendMessage"), data=data, timeout=60))


def bot_send_photo(chat_id, image_path, caption=None, thread=None):
    data = {"chat_id": str(chat_id)}
    if caption:
        data["caption"] = caption
    if thread:
        data["message_thread_id"] = int(thread)
    with open(image_path, "rb") as f:
        files = {"photo": (Path(image_path).name, f, "image/png")}
        resp = _requests.post(_bot_url("sendPhoto"), data=data, files=files, timeout=120)
    return _bot_check(resp)


def bot_send_document(chat_id, path, thread=None):
    data = {"chat_id": str(chat_id)}
    if thread:
        data["message_thread_id"] = int(thread)
    with open(path, "rb") as f:
        files = {"document": (Path(path).name, f, "application/octet-stream")}
        resp = _requests.post(_bot_url("sendDocument"), data=data, files=files, timeout=120)
    return _bot_check(resp)