"""Skicka meddelanden till Telegram.

Så här skaffar du token och chat-id (en gång):
  1. Öppna Telegram, sök på @BotFather, skriv /newbot och följ instruktionerna.
     Du får en token, t.ex. 123456:ABC-DEF...
  2. Skicka ett valfritt meddelande till din nya bot.
  3. Öppna https://api.telegram.org/bot<TOKEN>/getUpdates i webbläsaren och
     leta upp "chat":{"id": ...}. Det talet är ditt chat-id.
  4. Lägg dem i miljövariablerna TELEGRAM_BOT_TOKEN och TELEGRAM_CHAT_ID
     (aldrig i kod eller i config.toml).

Saknas variablerna skrivs meddelandet bara ut i terminalen (torrkörning).
"""
from __future__ import annotations

import os
from pathlib import Path

import requests

API = "https://api.telegram.org/bot{token}/{method}"


def _credentials():
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    return (token, chat) if token and chat else (None, None)


def is_configured() -> bool:
    return _credentials()[0] is not None


def send_text(text: str) -> bool:
    """Skicka text. Returnerar True om det skickades, False vid torrkörning."""
    token, chat = _credentials()
    if not token:
        print("[Telegram ej konfigurerat – torrkörning]\n" + text)
        return False
    # Telegram tillåter max 4096 tecken per meddelande
    for i in range(0, len(text), 4000):
        r = requests.post(API.format(token=token, method="sendMessage"),
                          data={"chat_id": chat, "text": text[i:i + 4000]}, timeout=30)
        r.raise_for_status()
    return True


def send_photo(path: Path, caption: str = "") -> bool:
    token, chat = _credentials()
    if not token:
        print(f"[Telegram ej konfigurerat – skulle skicka bild {path.name}]")
        return False
    with open(path, "rb") as f:
        r = requests.post(API.format(token=token, method="sendPhoto"),
                          data={"chat_id": chat, "caption": caption[:1000]},
                          files={"photo": f}, timeout=60)
    r.raise_for_status()
    return True
