from __future__ import annotations

import time
from typing import Callable

import requests

from jobhunter.notifications.base import Notifier

TELEGRAM_LIMIT = 4096


class TelegramNotifier(Notifier):
    def __init__(self, bot_token: str, chat_id: str, retries: int = 2, post: Callable = requests.post,
                 sleep: Callable[[float], None] = time.sleep):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.retries = retries
        self._post = post
        self._sleep = sleep

    def send(self, text: str) -> bool:
        if not self.bot_token or not self.chat_id:
            print("[Telegram] Bot token or chat id missing; alert skipped.")
            return False
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {"chat_id": self.chat_id, "text": text, "parse_mode": "HTML",
                   "disable_web_page_preview": True}
        for attempt in range(self.retries + 1):
            try:
                resp = self._post(url, json=payload, timeout=15)
                if resp.status_code == 429 and attempt < self.retries:
                    wait = resp.json().get("parameters", {}).get("retry_after", 3)
                    self._sleep(min(int(wait), 30))
                    continue
                resp.raise_for_status()
                return True
            except Exception as exc:  # noqa: BLE001 - network error, 4xx, bad JSON
                print(f"[Telegram] send failed (attempt {attempt + 1}): {exc}")
                if attempt < self.retries:
                    self._sleep(2)
        return False
