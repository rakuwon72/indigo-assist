"""Settings in one place. Nothing secret lives here; the API key is read from .env by the SDK."""
import os
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = Path(os.getenv("CHAT_RUNTIME", ROOT / "runtime"))           # everything the app writes; safe to delete
RUNTIME.mkdir(exist_ok=True)
load_dotenv(ROOT / ".env")

SEED_DB = ROOT / "data" / "indigo_chatbot.db"   # never modified
LIVE_DB = RUNTIME / "live.db"                    # working copy the bot changes
KB_DIR = ROOT / "knowledge_base"

# The dummy flights are generated around this moment, so it is the server clock.
NOW = datetime.fromisoformat(os.getenv("CHAT_NOW", "2026-12-25T12:00:00+05:30"))

MODEL = "claude-haiku-5-5"
PRICE = {"input": 0.10, "output": 0.50, "cache_write": 0.125, "cache_read": 0.01}  # USD per million tokens

EMBED_MODEL = "intfloat/multilingual-e5-small"

# Guide section 5.2: bound the loop by steps, tokens and wall clock.
MAX_STEPS, MAX_CONTEXT_CHARS, DEADLINE_S = 3, 9000, 6.0
CANDIDATES, KEEP = 12, 5
MAX_TOOL_ROUNDS = 5
# Every booking change needs a one-time code. While FIXED_OTP is set, that code is used every time and nothing is really
# sent. For real codes: set FIXED_OTP="" in .env and connect an email or SMS service in airline.deliver().
FIXED_OTP = os.getenv("FIXED_OTP", "000000")
OTP_MINUTES, OTP_TRIES, OTP_SENDS = 10, 5, 3
CARE_PHONE = "0124-6173838"
