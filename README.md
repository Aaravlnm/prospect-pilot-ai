# OutReach Agent

AI-powered B2B outreach pipeline that researches companies, scores their fit for a customer support automation product, drafts personalized outreach emails, and provides a human review queue via Streamlit.

## Architecture

```
CSV Input → Research Agent (scrape) → Gemini Scoring → Email Draft → Human Review (Streamlit) → Simulated Send
```

### Module Overview

| Module | Purpose |
|--------|---------|
| `config.py` | Central configuration constants |
| `logger_setup.py` | Rotating file + console logging |
| `models.py` | Pydantic models for validation |
| `database.py` | SQLite CRUD with idempotency |
| `scraper.py` | httpx + BeautifulSoup4 scraping |
| `gemini_client.py` | Gemini API with rate limiting |
| `email_drafter.py` | Personalized email generation |
| `pipeline.py` | Main orchestrator |
| `app.py` | Streamlit review UI |

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set your Gemini API key
export GEMINI_API_KEY="your-api-key-here"

# 3. Run the research pipeline
python pipeline.py

# 4. Launch the review UI
streamlit run app.py
```

## Company Input

Place your CSV at `data/companies.csv` with columns:
- `name` — Company name
- `website` — Company URL (optional)
- `description` — Short description

## Scoring Criteria

Companies are scored 0-10 based on:
- Industry fit (ecommerce, logistics, SaaS, fintech, travel, food delivery, consumer services)
- Customer base size
- Support query volume indicators
- Public support activity (help centers, FAQs, contact forms)
- Growth signals (hiring, funding)
- Automation potential in workflows

## Classification

| Score | Fit |
|-------|-----|
| 7-10 | Strong Fit |
| 4-6 | Possible Fit |
| 0-3 | Weak Fit |

## Rate Limiting

Gemini API calls are rate-limited to 5 requests/minute (configurable in `config.py`).

## Email Sending

Email sending is **simulated only**. Approved emails are logged to `sent_log.txt`.
