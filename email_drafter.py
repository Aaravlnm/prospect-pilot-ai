"""
Email drafting module.

Generates personalised outreach emails based on the Gemini analysis
and company details. Uses a template approach with dynamic evidence
insertion.
"""

from __future__ import annotations

from config import PRODUCT_NAME, PRODUCT_TAGLINE, SENDER_NAME, SENDER_TITLE
from logger_setup import get_logger

log = get_logger(__name__)


def draft_email(
    company_name: str,
    industry: str,
    evidence: list[str],
    reasoning: str,
    score: int,
    fit: str,
) -> str:
    """
    Generate a personalised outreach email.

    The email references concrete evidence found during research
    so it doesn't feel generic.
    """
    # Pick the top 3 evidence points for the email body
    top_evidence = evidence[:3]
    evidence_bullets = "\n".join(f"  • {e}" for e in top_evidence) if top_evidence else "  • Your growing customer base and operational scale"

    # Adjust tone based on fit
    if fit == "strong_fit":
        opener = (
            f"I've been following {company_name}'s growth in the {industry} space "
            f"and I'm genuinely impressed by what your team has built."
        )
        value_prop = (
            f"Based on my research, I believe {PRODUCT_NAME} could be a game-changer "
            f"for your customer support operations."
        )
    elif fit == "possible_fit":
        opener = (
            f"I came across {company_name} while researching leading companies "
            f"in the {industry} sector, and your trajectory caught my attention."
        )
        value_prop = (
            f"I think there could be a strong alignment between {PRODUCT_NAME} "
            f"and the customer experience challenges that come with scaling."
        )
    else:
        opener = (
            f"I noticed {company_name} while researching innovative companies "
            f"in the {industry} space."
        )
        value_prop = (
            f"I'd love to explore whether {PRODUCT_NAME} might complement "
            f"your existing operations."
        )

    email = f"""Subject: Helping {company_name} scale customer support with AI

Hi there,

{opener}

{value_prop} Here's what stood out to me during my research:

{evidence_bullets}

{PRODUCT_NAME} — {PRODUCT_TAGLINE} — helps companies like yours:
  • Reduce first-response time by up to 60%
  • Automate repetitive support workflows
  • Scale support without linearly scaling headcount

I'd love to set up a quick 15-minute call to discuss how we can tailor {PRODUCT_NAME} to {company_name}'s specific needs.

Would any time next week work for a brief chat?

Best regards,
{SENDER_NAME}
{SENDER_TITLE}
"""
    log.info("Drafted email for '%s' (%d chars).", company_name, len(email))
    return email.strip()
