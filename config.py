import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
_DB_SETTING = Path(os.getenv('DATABASE_PATH', str(BASE_DIR / 'data' / 'scout.db')))
DB_PATH = _DB_SETTING if _DB_SETTING.is_absolute() else (BASE_DIR / _DB_SETTING).resolve()
GITHUB_TOKEN = os.getenv('GITHUB_TOKEN', '').strip()
OLLAMA_URL = os.getenv('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
OLLAMA_MODEL = os.getenv('OLLAMA_MODEL', 'qwen3.5:9b')
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID', '').strip()
ALERT_MIN_SCORE = int(os.getenv('ALERT_MIN_SCORE', '55'))
