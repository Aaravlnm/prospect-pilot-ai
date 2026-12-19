"""
Main pipeline orchestrator.

Reads the CSV, runs scraping -> Gemini analysis -> scoring -> email draft
for each company, persisting results to SQLite at every step.
"""

from __future__ import annotations

import json
import sys

import pandas as pd

from config import COMPANIES_CSV, SCORE_POSSIBLE_FIT, SCORE_STRONG_FIT
from database import (
    init_db,
    is_already_processed,
    mark_failed,
    update_email_draft,
    update_scoring,
    update_scraped_text,
    upsert_company,
)
from email_drafter import draft_email
from gemini_client import analyse_company
from logger_setup import get_logger
from models import CompanyInput, FitCategory
from scraper import scrape_company

log = get_logger(__name__)


def _load_companies(csv_path: str) -> list[CompanyInput]:
    log.info("Loading companies from %s", csv_path)
    try:
        df = pd.read_csv(csv_path)
    except FileNotFoundError:
        log.error("CSV file not found: %s", csv_path)
        sys.exit(1)
    except Exception as exc:
        log.error("Error reading CSV: %s", exc)
        sys.exit(1)

    required_cols = {"name", "website", "description"}
    missing = required_cols - set(df.columns)
    if missing:
        log.error("CSV is missing required columns: %s", missing)
        sys.exit(1)

    companies: list[CompanyInput] = []
    for idx, row in df.iterrows():
        try:
            company = CompanyInput(
                name=row.get("name", ""),
                website=row.get("website", None),
                description=row.get("description", ""),
            )
            companies.append(company)
        except Exception as exc:
            log.warning("Skipping invalid row %d: %s", idx, exc)

    log.info("Loaded %d valid companies from CSV.", len(companies))
    return companies


def _classify_fit(score: int) -> str:
    if score >= SCORE_STRONG_FIT:
        return FitCategory.STRONG_FIT.value
    elif score >= SCORE_POSSIBLE_FIT:
        return FitCategory.POSSIBLE_FIT.value
    else:
        return FitCategory.WEAK_FIT.value


def process_company(company: CompanyInput) -> None:
    """Full pipeline for a single company."""
    log.info("=" * 60)
    log.info("Processing: %s", company.name)

    # Idempotency check
    if is_already_processed(company.name):
        log.info("'%s' already processed. Skipping.", company.name)
        return

    company_id = upsert_company(company)

    # Scrape
    scraped_text = ""
    if company.website:
        try:
            scraped_text = scrape_company(company.website)
            update_scraped_text(company_id, scraped_text)
        except Exception as exc:
            log.error("Scraping failed for '%s': %s", company.name, exc)
            scraped_text = ""
    else:
        log.info("No website for '%s'. Using description only.", company.name)

    # Gemini analysis
    try:
        analysis = analyse_company(
            name=company.name,
            description=company.description,
            scraped_text=scraped_text,
        )
    except Exception as exc:
        log.error("Gemini call failed for '%s': %s", company.name, exc)
        mark_failed(company_id, f"Gemini error: {exc}")
        return

    if analysis is None:
        fallback = {
            "industry": "unknown",
            "fit": FitCategory.UNKNOWN.value,
            "score": 0,
            "evidence": [],
            "missing_info": ["All - Gemini analysis failed"],
            "confidence": "low",
            "reasoning": "Automated analysis failed after retries.",
        }
        update_scoring(company_id, fallback)
        return

    # Classify and save
    classified_fit = _classify_fit(analysis.score)
    analysis_dict = analysis.model_dump()
    analysis_dict["fit"] = classified_fit
    update_scoring(company_id, analysis_dict)

    # Draft email
    email = draft_email(
        company_name=company.name,
        industry=analysis.industry,
        evidence=analysis.evidence,
        reasoning=analysis.reasoning,
        score=analysis.score,
        fit=classified_fit,
    )
    update_email_draft(company_id, email)

    log.info("Done '%s': score=%d, fit=%s", company.name, analysis.score, classified_fit)


def run_pipeline() -> None:
    """Execute the full pipeline for all companies in the CSV."""
    log.info("Starting OutReach Agent pipeline")
    init_db()

    companies = _load_companies(str(COMPANIES_CSV))
    if not companies:
        log.warning("No companies to process.")
        return

    success, fail = 0, 0
    for i, c in enumerate(companies, 1):
        log.info("Company %d/%d", i, len(companies))
        try:
            process_company(c)
            success += 1
        except Exception as exc:
            log.error("Unhandled error for '%s': %s", c.name, exc)
            fail += 1

    log.info("Pipeline complete. Success: %d, Failed: %d", success, fail)


if __name__ == "__main__":
    run_pipeline()
