"""
Streamlit review queue for OutReach Agent.

Shows summary stats, lists companies pending review,
and allows humans to approve/reject/edit outreach emails.
"""

from __future__ import annotations

import json
from datetime import datetime

import streamlit as st

from config import SENT_LOG_PATH, STREAMLIT_PAGE_ICON, STREAMLIT_PAGE_TITLE
from database import (
    get_all_companies,
    get_pending_review_companies,
    get_summary_stats,
    init_db,
    update_email_text,
    update_review_status,
)
from logger_setup import get_logger

log = get_logger(__name__)

# ─── Page config ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title=STREAMLIT_PAGE_TITLE,
    page_icon=STREAMLIT_PAGE_ICON,
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Custom CSS ──────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');

* { font-family: 'Inter', sans-serif; }

.main .block-container {
    padding-top: 2rem;
    max-width: 1200px;
}

div[data-testid="stMetric"] {
    background: linear-gradient(135deg, #1e1e2e 0%, #2d2d44 100%);
    border: 1px solid rgba(139, 92, 246, 0.3);
    border-radius: 16px;
    padding: 1.2rem 1.5rem;
    box-shadow: 0 4px 20px rgba(0,0,0,0.3);
}

div[data-testid="stMetric"] label {
    color: #a5b4fc !important;
    font-weight: 500;
    font-size: 0.85rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}

div[data-testid="stMetric"] [data-testid="stMetricValue"] {
    color: #e2e8f0 !important;
    font-weight: 700;
    font-size: 2rem;
}

div[data-testid="stExpander"] {
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
    border: 1px solid rgba(99, 102, 241, 0.25);
    border-radius: 12px;
    margin-bottom: 1rem;
    overflow: hidden;
}

div[data-testid="stExpander"] summary {
    color: #c7d2fe;
    font-weight: 600;
}

.score-badge {
    display: inline-block;
    padding: 4px 14px;
    border-radius: 20px;
    font-weight: 700;
    font-size: 0.85rem;
}
.score-strong {
    background: linear-gradient(135deg, #065f46, #047857);
    color: #a7f3d0;
}
.score-possible {
    background: linear-gradient(135deg, #92400e, #b45309);
    color: #fde68a;
}
.score-weak {
    background: linear-gradient(135deg, #7f1d1d, #991b1b);
    color: #fca5a5;
}

.header-glow {
    background: linear-gradient(90deg, #6366f1, #8b5cf6, #a78bfa);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    font-weight: 800;
    font-size: 2.2rem;
    margin-bottom: 0;
}

.sub-header {
    color: #94a3b8;
    font-size: 1rem;
    margin-top: -0.5rem;
    margin-bottom: 2rem;
}

.stButton > button {
    border-radius: 10px;
    font-weight: 600;
    padding: 0.5rem 1.5rem;
    transition: all 0.2s ease;
}

.stButton > button:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(99, 102, 241, 0.4);
}

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0f0f1a 0%, #1a1a2e 100%);
}

[data-testid="stSidebar"] .stMarkdown h1,
[data-testid="stSidebar"] .stMarkdown h2,
[data-testid="stSidebar"] .stMarkdown h3 {
    color: #c7d2fe;
}
</style>
""", unsafe_allow_html=True)

# ─── Init DB ─────────────────────────────────────────────────────────────────
init_db()


def _log_sent(company_name: str) -> None:
    """Append a simulated send record to sent_log.txt."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] APPROVED & SENT (simulated): {company_name}\n"
    with open(SENT_LOG_PATH, "a") as f:
        f.write(line)
    log.info("Logged simulated send for '%s'", company_name)


def _fit_badge(fit: str, score: int) -> str:
    css = {"strong_fit": "score-strong", "possible_fit": "score-possible"}.get(fit, "score-weak")
    label = fit.replace("_", " ").title()
    return f'<span class="score-badge {css}">{label} ({score}/10)</span>'


# ─── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🔍 Filters")
    view_mode = st.radio(
        "Show",
        ["📋 Pending Review", "📊 All Companies", "✅ Approved", "❌ Rejected"],
        index=0,
    )
    st.markdown("---")
    st.markdown("## ℹ️ About")
    st.markdown(
        "**OutReach Agent** researches companies, "
        "scores their fit for B2B support automation, "
        "and drafts personalised outreach emails."
    )
    if st.button("🔄 Refresh Data"):
        st.rerun()


# ─── Header ──────────────────────────────────────────────────────────────────
st.markdown('<p class="header-glow">📬 OutReach Agent</p>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">AI-Powered B2B Outreach Review Queue</p>', unsafe_allow_html=True)

# ─── Summary metrics ────────────────────────────────────────────────────────
stats = get_summary_stats()

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total Companies", stats["total"])
col2.metric("Strong Fits", stats["strong_fits"])
col3.metric("Possible Fits", stats["possible_fits"])
col4.metric("Pending Review", stats["pending_review"])
col5.metric("Approved", stats["approved"])

st.markdown("")

col6, col7, col8, col9 = st.columns(4)
col6.metric("Processed", stats["processed"])
col7.metric("Weak Fits", stats["weak_fits"])
col8.metric("Rejected", stats["rejected"])
col9.metric("Failed", stats["failed"])

st.markdown("---")

# ─── Company list ────────────────────────────────────────────────────────────

if view_mode == "📋 Pending Review":
    companies = get_pending_review_companies()
    st.markdown(f"### 📋 Pending Review ({len(companies)})")
elif view_mode == "✅ Approved":
    all_c = get_all_companies()
    companies = [c for c in all_c if c["review_status"] == "approved"]
    st.markdown(f"### ✅ Approved ({len(companies)})")
elif view_mode == "❌ Rejected":
    all_c = get_all_companies()
    companies = [c for c in all_c if c["review_status"] == "rejected"]
    st.markdown(f"### ❌ Rejected ({len(companies)})")
else:
    companies = get_all_companies()
    st.markdown(f"### 📊 All Companies ({len(companies)})")

if not companies:
    st.info("No companies match this filter. Run the pipeline first with `python pipeline.py`.")
else:
    for company in companies:
        cid = company["id"]
        name = company["name"]
        fit = company.get("fit", "unknown")
        score = company.get("score", 0)
        industry = company.get("industry", "N/A")
        confidence = company.get("confidence", "N/A")
        review = company.get("review_status", "pending")
        proc_status = company.get("processing_status", "pending")

        badge = _fit_badge(fit, score)
        header = f"{name} — {badge}"

        with st.expander(f"{'🟢' if fit == 'strong_fit' else '🟡' if fit == 'possible_fit' else '🔴'} {name}  |  Score: {score}/10  |  {fit.replace('_',' ').title()}  |  Review: {review.title()}", expanded=False):

            # Info columns
            ic1, ic2, ic3, ic4 = st.columns(4)
            ic1.markdown(f"**Industry:** {industry}")
            ic2.markdown(f"**Confidence:** {confidence.title()}")
            ic3.markdown(f"**Status:** {proc_status.replace('_',' ').title()}")
            ic4.markdown(f"**Review:** {review.title()}")

            # Evidence
            evidence_raw = company.get("evidence", "[]")
            try:
                evidence_list = json.loads(evidence_raw) if isinstance(evidence_raw, str) else evidence_raw
            except json.JSONDecodeError:
                evidence_list = []

            if evidence_list:
                st.markdown("**📌 Evidence:**")
                for e in evidence_list:
                    st.markdown(f"- {e}")

            # Missing info
            missing_raw = company.get("missing_info", "[]")
            try:
                missing_list = json.loads(missing_raw) if isinstance(missing_raw, str) else missing_raw
            except json.JSONDecodeError:
                missing_list = []

            if missing_list:
                st.markdown("**⚠️ Missing Info:**")
                for m in missing_list:
                    st.markdown(f"- {m}")

            # Reasoning
            reasoning = company.get("reasoning", "")
            if reasoning:
                st.markdown(f"**💡 Reasoning:** {reasoning}")

            # Error message
            err = company.get("error_message", "")
            if err:
                st.error(f"**Error:** {err}")

            st.markdown("---")

            # Email draft section (for pending review items)
            email_draft = company.get("email_draft", "")
            if email_draft and review == "pending" and fit in ("strong_fit", "possible_fit"):
                st.markdown("**✉️ Email Draft:**")
                edited_email = st.text_area(
                    "Edit email before sending:",
                    value=email_draft,
                    height=350,
                    key=f"email_{cid}",
                )

                bcol1, bcol2, bcol3 = st.columns(3)

                if bcol1.button("✅ Approve & Send", key=f"approve_{cid}", type="primary"):
                    update_email_text(cid, edited_email)
                    update_review_status(cid, "approved")
                    _log_sent(name)
                    st.success(f"✅ Approved! Simulated send logged for {name}.")
                    st.rerun()

                if bcol2.button("❌ Reject", key=f"reject_{cid}"):
                    update_review_status(cid, "rejected")
                    st.warning(f"❌ Rejected outreach for {name}.")
                    st.rerun()

                if bcol3.button("💾 Save Edit", key=f"save_{cid}"):
                    update_email_text(cid, edited_email)
                    st.info(f"💾 Email draft saved for {name}.")

            elif email_draft:
                st.markdown("**✉️ Email Draft:**")
                st.code(email_draft, language=None)

# ─── Footer ──────────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown(
    '<p style="text-align:center; color:#64748b; font-size:0.8rem;">'
    'OutReach Agent v1.0 — AI-powered B2B outreach pipeline'
    '</p>',
    unsafe_allow_html=True,
)
