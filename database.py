"""
SQLite persistence layer.

Handles schema creation, CRUD operations, and idempotency checks.
All public functions accept/return plain dicts or Pydantic models —
no raw SQL leaks into other modules.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Any, Generator, Optional

from config import DB_PATH
from logger_setup import get_logger
from models import (
    CompanyInput,
    FitCategory,
    ProcessingStatus,
    ReviewStatus,
)

log = get_logger(__name__)

# ─── Schema ──────────────────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL UNIQUE,
    website          TEXT,
    description      TEXT    DEFAULT '',
    scraped_text     TEXT,
    industry         TEXT,
    fit              TEXT    DEFAULT 'unknown',
    score            INTEGER DEFAULT 0,
    evidence         TEXT    DEFAULT '[]',
    missing_info     TEXT    DEFAULT '[]',
    confidence       TEXT    DEFAULT 'low',
    reasoning        TEXT    DEFAULT '',
    email_draft      TEXT    DEFAULT '',
    review_status    TEXT    DEFAULT 'pending',
    processing_status TEXT   DEFAULT 'pending',
    error_message    TEXT    DEFAULT '',
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER IF NOT EXISTS trg_companies_updated
AFTER UPDATE ON companies
BEGIN
    UPDATE companies SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
"""


# ─── Connection helpers ──────────────────────────────────────────────────────

def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def _transaction() -> Generator[sqlite3.Connection, None, None]:
    conn = _get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ─── Initialisation ─────────────────────────────────────────────────────────

def init_db() -> None:
    """Create tables if they don't exist."""
    with _transaction() as conn:
        conn.executescript(_SCHEMA)
    log.info("Database initialised at %s", DB_PATH)


# ─── CRUD ────────────────────────────────────────────────────────────────────

def upsert_company(company: CompanyInput) -> int:
    """
    Insert a company if it doesn't exist yet (idempotency by name).
    Returns the row id.
    """
    with _transaction() as conn:
        row = conn.execute(
            "SELECT id FROM companies WHERE name = ?", (company.name,)
        ).fetchone()
        if row:
            log.debug("Company '%s' already exists (id=%d), skipping insert.", company.name, row["id"])
            return row["id"]
        cur = conn.execute(
            "INSERT INTO companies (name, website, description) VALUES (?, ?, ?)",
            (company.name, company.website, company.description),
        )
        log.info("Inserted company '%s' (id=%d).", company.name, cur.lastrowid)
        return cur.lastrowid  # type: ignore[return-value]


def update_scraped_text(company_id: int, text: str) -> None:
    with _transaction() as conn:
        conn.execute(
            "UPDATE companies SET scraped_text = ?, processing_status = ? WHERE id = ?",
            (text, ProcessingStatus.SCRAPED.value, company_id),
        )
    log.debug("Saved scraped text for company id=%d (%d chars).", company_id, len(text))


def update_scoring(company_id: int, analysis: dict[str, Any]) -> None:
    """Persist Gemini analysis fields."""
    with _transaction() as conn:
        conn.execute(
            """UPDATE companies
               SET industry = ?, fit = ?, score = ?,
                   evidence = ?, missing_info = ?, confidence = ?,
                   reasoning = ?, processing_status = ?
               WHERE id = ?""",
            (
                analysis["industry"],
                analysis["fit"],
                analysis["score"],
                json.dumps(analysis.get("evidence", [])),
                json.dumps(analysis.get("missing_info", [])),
                analysis["confidence"],
                analysis["reasoning"],
                ProcessingStatus.SCORED.value,
                company_id,
            ),
        )
    log.info("Saved scoring for company id=%d (score=%d, fit=%s).", company_id, analysis["score"], analysis["fit"])


def update_email_draft(company_id: int, draft: str) -> None:
    with _transaction() as conn:
        conn.execute(
            "UPDATE companies SET email_draft = ?, processing_status = ? WHERE id = ?",
            (draft, ProcessingStatus.EMAIL_DRAFTED.value, company_id),
        )
    log.debug("Saved email draft for company id=%d.", company_id)


def update_review_status(company_id: int, status: str) -> None:
    with _transaction() as conn:
        conn.execute(
            "UPDATE companies SET review_status = ? WHERE id = ?",
            (status, company_id),
        )
    log.info("Updated review status for company id=%d → %s.", company_id, status)


def update_email_text(company_id: int, text: str) -> None:
    with _transaction() as conn:
        conn.execute(
            "UPDATE companies SET email_draft = ? WHERE id = ?",
            (text, company_id),
        )
    log.debug("Updated email draft text for company id=%d.", company_id)


def mark_failed(company_id: int, error: str) -> None:
    with _transaction() as conn:
        conn.execute(
            "UPDATE companies SET processing_status = ?, error_message = ? WHERE id = ?",
            (ProcessingStatus.FAILED.value, error, company_id),
        )
    log.warning("Marked company id=%d as FAILED: %s", company_id, error)


def get_company(company_id: int) -> Optional[dict]:
    conn = _get_connection()
    row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_company_by_name(name: str) -> Optional[dict]:
    conn = _get_connection()
    row = conn.execute("SELECT * FROM companies WHERE name = ?", (name,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_companies() -> list[dict]:
    conn = _get_connection()
    rows = conn.execute("SELECT * FROM companies ORDER BY score DESC, name ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_pending_review_companies() -> list[dict]:
    """Companies scored as strong/possible fit but not yet reviewed."""
    conn = _get_connection()
    rows = conn.execute(
        """SELECT * FROM companies
           WHERE fit IN (?, ?)
             AND review_status = ?
             AND processing_status = ?
           ORDER BY score DESC""",
        (
            FitCategory.STRONG_FIT.value,
            FitCategory.POSSIBLE_FIT.value,
            ReviewStatus.PENDING.value,
            ProcessingStatus.EMAIL_DRAFTED.value,
        ),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_summary_stats() -> dict[str, int]:
    """Aggregate counts for the Streamlit dashboard."""
    conn = _get_connection()
    total = conn.execute("SELECT COUNT(*) as c FROM companies").fetchone()["c"]
    processed = conn.execute(
        "SELECT COUNT(*) as c FROM companies WHERE processing_status NOT IN ('pending')"
    ).fetchone()["c"]
    strong = conn.execute(
        "SELECT COUNT(*) as c FROM companies WHERE fit = ?",
        (FitCategory.STRONG_FIT.value,),
    ).fetchone()["c"]
    possible = conn.execute(
        "SELECT COUNT(*) as c FROM companies WHERE fit = ?",
        (FitCategory.POSSIBLE_FIT.value,),
    ).fetchone()["c"]
    weak = conn.execute(
        "SELECT COUNT(*) as c FROM companies WHERE fit = ?",
        (FitCategory.WEAK_FIT.value,),
    ).fetchone()["c"]
    pending_review = conn.execute(
        """SELECT COUNT(*) as c FROM companies
           WHERE fit IN (?, ?)
             AND review_status = ?
             AND processing_status = ?""",
        (
            FitCategory.STRONG_FIT.value,
            FitCategory.POSSIBLE_FIT.value,
            ReviewStatus.PENDING.value,
            ProcessingStatus.EMAIL_DRAFTED.value,
        ),
    ).fetchone()["c"]
    approved = conn.execute(
        "SELECT COUNT(*) as c FROM companies WHERE review_status = ?",
        (ReviewStatus.APPROVED.value,),
    ).fetchone()["c"]
    rejected = conn.execute(
        "SELECT COUNT(*) as c FROM companies WHERE review_status = ?",
        (ReviewStatus.REJECTED.value,),
    ).fetchone()["c"]
    failed = conn.execute(
        "SELECT COUNT(*) as c FROM companies WHERE processing_status = ?",
        (ProcessingStatus.FAILED.value,),
    ).fetchone()["c"]
    conn.close()
    return {
        "total": total,
        "processed": processed,
        "strong_fits": strong,
        "possible_fits": possible,
        "weak_fits": weak,
        "pending_review": pending_review,
        "approved": approved,
        "rejected": rejected,
        "failed": failed,
    }


def is_already_processed(name: str) -> bool:
    """Idempotency check — has this company already been fully processed?"""
    conn = _get_connection()
    row = conn.execute(
        "SELECT processing_status FROM companies WHERE name = ?", (name,)
    ).fetchone()
    conn.close()
    if not row:
        return False
    return row["processing_status"] in (
        ProcessingStatus.SCORED.value,
        ProcessingStatus.EMAIL_DRAFTED.value,
    )
