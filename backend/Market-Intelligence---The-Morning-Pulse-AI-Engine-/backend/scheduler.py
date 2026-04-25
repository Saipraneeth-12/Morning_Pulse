"""
scheduler.py — Morning Pulse AI
Runs the pipeline ONLY for the currently active role (set by the user in the UI).
Scheduled at 3:31 AM IST every day.
Scrapes data only for the selected role — not all roles.
"""
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime
import json
import os

from scraper import scrape_news
from cleaner import clean_articles
from ranker import rank_news
from gemini_processor import analyze
from pdf_report import build_pdf
from mailer import send_report_email

# ── Schedule config ───────────────────────────────────────────────────────────
RUN_HOUR   = 4    # 3 AM IST
RUN_MINUTE = 11   # 31 minutes

# ── Role config file — written by the API when user changes role ──────────────
ROLE_CONFIG_FILE = os.path.join(os.path.dirname(__file__), "scheduled_role.json")
DEFAULT_ROLE     = "Institute Owner"
DEFAULT_EMAIL    = "saipraneethkukunoor45@gmail.com"


def get_scheduled_role():
    """Read the currently selected role and email from config file."""
    try:
        if os.path.exists(ROLE_CONFIG_FILE):
            with open(ROLE_CONFIG_FILE, "r") as f:
                data = json.load(f)
                role  = data.get("role",  DEFAULT_ROLE)
                email = data.get("email", DEFAULT_EMAIL)
                print(f"[scheduler] Active role: {role} | email: {email}")
                return role, email
    except Exception as e:
        print(f"[scheduler] Could not read role config: {e}")
    return DEFAULT_ROLE, DEFAULT_EMAIL


def run_pipeline_for_role(role: str):
    """Full pipeline for ONE role only — returns (data, pdf_bytes)"""
    print(f"  [{role}] Scraping (role-specific only)...")
    news = scrape_news(role)
    if not news:
        raise ValueError(f"No articles scraped for {role}")

    news = clean_articles(news)
    news = rank_news(news, role)
    top  = news[:12]

    print(f"  [{role}] Analyzing with Gemini ({len(top)} articles)...")
    data = analyze(top, role)

    print(f"  [{role}] Generating PDF...")
    pdf  = build_pdf(data, role)

    return data, pdf


scheduler = BlockingScheduler(timezone="Asia/Kolkata")


@scheduler.scheduled_job(
    CronTrigger(hour=RUN_HOUR, minute=RUN_MINUTE, timezone="Asia/Kolkata")
)
def morning_pulse():
    start = datetime.now()
    role, recipient = get_scheduled_role()

    print(f"\n{'='*60}")
    print(f"Morning Pulse AI — Scheduled run at {start.strftime('%Y-%m-%d %H:%M:%S IST')}")
    print(f"Role: {role}")
    print(f"Recipient: {recipient}")
    print(f"{'='*60}")

    try:
        data, pdf = run_pipeline_for_role(role)
        print(f"  [{role}] ✓ Pipeline complete")
    except Exception as e:
        print(f"  [{role}] ✗ Pipeline error: {e}")
        data = {
            "daily_brief":          f"Pipeline error for {role}: {e}",
            "top_articles":         [],
            "top_trends":           [],
            "growth_opportunities": [],
            "threats":              [],
            "missed_opportunities": [],
            "strategic_moves":      [],
            "tools_to_watch":       [],
            "hiring_signals":       [],
        }
        pdf = None

    print(f"\nSending scheduled email to {recipient}...")
    try:
        send_report_email(
            all_reports={role: data},
            pdf_attachments={role: pdf} if pdf else None,
            recipient=recipient,
        )
        print(f"✓ Email sent to {recipient} at {datetime.now().strftime('%H:%M:%S IST')}")
    except Exception as e:
        print(f"✗ Email failed: {e}")

    # Also send WhatsApp report
    print(f"\nSending WhatsApp report...")
    try:
        from whatsapp_sender import send_whatsapp_report, DEFAULT_TO
        import os
        public_base = os.environ.get("PUBLIC_URL", "http://localhost:8000")
        sid = send_whatsapp_report(
            data=data,
            role=role,
            to=DEFAULT_TO,
            pdf_bytes=pdf,
            public_base_url=public_base,
        )
        print(f"✓ WhatsApp sent | SID: {sid}")
    except Exception as e:
        print(f"✗ WhatsApp failed: {e}")

    elapsed = (datetime.now() - start).seconds
    print(f"\nDone in {elapsed}s")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    role, recipient = get_scheduled_role()
    print(f"╔══════════════════════════════════════════╗")
    print(f"║     Morning Pulse AI — Scheduler         ║")
    print(f"╚══════════════════════════════════════════╝")
    print(f"Scheduled: {RUN_HOUR:02d}:{RUN_MINUTE:02d} IST every day")
    print(f"Active role: {role}")
    print(f"Email will be sent to: {recipient}")
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"\nPress Ctrl+C to stop.\n")
    scheduler.start()
