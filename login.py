#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
One-time Telethon login for the Daily Report Agent.
Run this YOURSELF in a terminal on this PC:
  1) Terminal will print "Please enter your phone" — press Enter (it reads from .env).
  2) Telegram sends a code to your phone/SMS.
  3) Type the code into THIS terminal yourself (never share it).
  4) If asked for a 2FA password, type it yourself too.
Once done, the session saves and the agent stays logged in.

Usage:  python login.py           (uses TELEGRAM_PHONE from .env)
"""
import os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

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
        sys.exit("ERROR: TELEGRAM_API_ID / TELEGRAM_API_HASH not set in .env")
    return str(api_id).strip(), api_hash.strip()

def main():
    api_id, api_hash = get_api_credentials()
    phone = ENV.get("TELEGRAM_PHONE") or os.environ.get("TELEGRAM_PHONE", "")
    session = ENV.get("TELEGRAM_SESSION") or "telegram_session"

    from telethon import TelegramClient
    client = TelegramClient(str(ROOT / session), int(api_id), api_hash)

    print("=" * 60)
    print("ONE-TIME LOGIN — Hermes Daily Report Agent")
    print("=" * 60)
    print(f"Account: {phone}")
    print("A code will be sent to your Telegram. Enter it yourself below.")
    print("=" * 60)

    # Interactive: input() reads directly from console (you, not the agent)
    client.start(
        phone=lambda: phone,
        code_callback=lambda: input("Enter the Telegram login code: "),
        password=lambda: input("Enter your 2FA password (if asked): "),
    )

    me = await client.get_me()
    print("\n✅ LOGIN SUCCESSFUL")
    print(f"   Name : {me.first_name} {me.last_name or ''}".strip())
    print(f"   Phone: {me.phone or ''}")
    print(f"   ID   : {me.id}")
    print("\nSession saved. The agent can now run automatically — no more logins.")
    client.disconnect()

if __name__ == "__main__":
    main()