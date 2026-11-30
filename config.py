import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "9252965478:AAGW-qo8PhUAEKJatuDyk5NEEPZoFGbqQaw")
ADMIN_ID = int(os.getenv("ADMIN_ID", "6614462564"))  # Твой Telegram ID

DOWNLOAD_DIR = "downloads"
MAX_FILE_SIZE_MB = 49  # Лимит Telegram Bot API — 50 МБ
