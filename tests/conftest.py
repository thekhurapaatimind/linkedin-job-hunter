import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "NOTION_API_KEY", "GOOGLE_SHEET_ID", "BLOCKED_COMPANIES"):
    os.environ.pop(k, None)
