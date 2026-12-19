"""
Central configuration for the OutReach Agent pipeline.

All tuneable constants live here so they can be changed in one place
without touching business logic.
"""

import os
from pathlib import Path

# ─── Paths ───────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = BASE_DIR / "outreach.db"
SENT_LOG_PATH = BASE_DIR / "sent_log.txt"
COMPANIES_CSV = DATA_DIR / "companies.csv"
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

# ─── Gemini API ──────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

if not GEMINI_API_KEY:
    # Try reading from .env or .env.example
    for env_file in [BASE_DIR / ".env", BASE_DIR / ".env.example"]:
        if env_file.exists():
            try:
                with open(env_file, "r") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            if k.strip() == "GEMINI_API_KEY":
                                GEMINI_API_KEY = v.strip().strip('"').strip("'")
                                break
            except Exception:
                pass
        if GEMINI_API_KEY:
            break

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_MAX_REQUESTS_PER_MINUTE = 5          # rate-limit ceiling
GEMINI_RETRY_COUNT = 1                       # retries on JSON parse failure
GEMINI_TIMEOUT_SECONDS = 60                  # per-request timeout
GEMINI_TEMPERATURE = 0.2                     # low temp → deterministic output

# ─── Scraping ────────────────────────────────────────────────────────────────
SCRAPE_TIMEOUT_SECONDS = 15
SCRAPE_MAX_RETRIES = 2
SCRAPE_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)
# Maximum characters of scraped text to send to Gemini
SCRAPE_MAX_CONTENT_LENGTH = 12_000

# ─── Scoring thresholds ─────────────────────────────────────────────────────
SCORE_STRONG_FIT = 7        # score >= this → "strong_fit"
SCORE_POSSIBLE_FIT = 4      # score >= this → "possible_fit"
                             # score < 4    → "weak_fit"

# ─── Email ───────────────────────────────────────────────────────────────────
SENDER_NAME = "Alex Morgan"
SENDER_TITLE = "Head of Partnerships"
PRODUCT_NAME = "SupportAI"
PRODUCT_TAGLINE = "AI-powered customer support automation"

# ─── Streamlit ───────────────────────────────────────────────────────────────
STREAMLIT_PAGE_TITLE = "OutReach Agent — Review Queue"
STREAMLIT_PAGE_ICON = "📬"
