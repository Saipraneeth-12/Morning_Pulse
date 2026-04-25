"""
api.py — Morning Pulse AI
TTL-based cache: serves instantly from cache, auto-refreshes every 2 hours in background.
Users NEVER wait for scraping — they always get cached data immediately.
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from concurrent.futures import ThreadPoolExecutor
from pydantic import BaseModel
import asyncio
import io
import time
import threading
import os
from typing import List
from datetime import datetime

from scraper import scrape_news
from cleaner import clean_articles
from ranker import rank_news
from gemini_processor import analyze
from pdf_report import build_pdf
from competitor_tracker import get_competitor_alerts
from chatbot import chat as chatbot_chat

app = FastAPI(title="Morning Pulse AI", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── TTL Cache ─────────────────────────────────────────────────────────────────
# Structure: { key: { "data": ..., "ts": float, "loading": bool } }
CACHE_TTL_SECONDS = 2 * 60 * 60   # 2 hours
_cache: dict = {}
_cache_lock = threading.Lock()

executor = ThreadPoolExecutor(max_workers=6)

# Roles to pre-warm on startup
ALL_ROLES = [
    "Institute Owner",
    "Backend Developer",
    "Data Engineer",
    "Founder / Entrepreneur",
    "Product Builder",
]


def _cache_get(key: str):
    """Return cached data if still fresh, else None."""
    with _cache_lock:
        entry = _cache.get(key)
        if not entry:
            return None
        age = time.time() - entry["ts"]
        if age < CACHE_TTL_SECONDS:
            return entry["data"]
        return None  # expired


def _cache_set(key: str, data):
    with _cache_lock:
        _cache[key] = {"data": data, "ts": time.time(), "loading": False}


def _cache_age_str(key: str) -> str:
    """Human-readable age of a cache entry."""
    with _cache_lock:
        entry = _cache.get(key)
        if not entry:
            return "not cached"
        age = int(time.time() - entry["ts"])
        if age < 60:
            return f"{age}s ago"
        if age < 3600:
            return f"{age // 60}m ago"
        return f"{age // 3600}h ago"


def _is_loading(key: str) -> bool:
    with _cache_lock:
        return _cache.get(key, {}).get("loading", False)


def _set_loading(key: str, val: bool):
    with _cache_lock:
        if key not in _cache:
            _cache[key] = {"data": None, "ts": 0, "loading": val}
        else:
            _cache[key]["loading"] = val


# ── Pipeline ──────────────────────────────────────────────────────────────────

def _run_pipeline(role: str) -> dict:
    """Full scrape + AI analysis pipeline. Returns report dict."""
    news = scrape_news(role)
    if not news:
        raise ValueError("No articles scraped.")
    news = clean_articles(news)
    news = rank_news(news, role)

    fresh_news    = [n for n in news if n.get("_tier") == "fresh"][:15]
    trending_news = [n for n in news if n.get("_tier") in ("trending", "unknown")][:15]

    def _ensure_diversity(articles: list, max_total: int = 15) -> list:
        source_groups: dict = {
            "reddit": [], "linkedin": [], "hacker news": [],
            "guardian": [], "newsdata": [], "google news": [],
            "edsurge": [], "techcrunch": [], "other": [],
        }
        for a in articles:
            src = a.get("source", "").lower()
            matched = any(
                source_groups[g].append(a) or True
                for g in source_groups if g in src
            )
            if not matched:
                source_groups["other"].append(a)
        priority = []
        for items in source_groups.values():
            priority.extend(items[:2])
        priority_titles = {a["title"] for a in priority}
        others = [a for a in articles if a["title"] not in priority_titles]
        combined = priority + others
        combined.sort(key=lambda x: x.get("score", 0), reverse=True)
        return combined[:max_total]

    fresh_div    = _ensure_diversity(fresh_news)
    trending_div = _ensure_diversity(trending_news)

    fresh_result    = analyze(fresh_div,    role) if fresh_div    else _empty_block(role, "fresh")
    trending_result = analyze(trending_div, role) if trending_div else _empty_block(role, "trending")

    def _reattach(gemini_arts, raw_arts):
        raw_map = {a.get("title", "").lower()[:60]: a for a in raw_arts}
        for art in gemini_arts:
            key = art.get("title", "").lower()[:60]
            raw = raw_map.get(key, {})
            if not art.get("source") and raw.get("source"):
                art["source"] = raw["source"]
            if not art.get("link") and raw.get("link"):
                art["link"] = raw["link"]
            if not art.get("published_date") and raw.get("published_date"):
                art["published_date"] = raw["published_date"]
        return gemini_arts

    if fresh_result.get("top_articles"):
        fresh_result["top_articles"] = _reattach(fresh_result["top_articles"], fresh_div)
    if trending_result.get("top_articles"):
        trending_result["top_articles"] = _reattach(trending_result["top_articles"], trending_div)

    return {
        "fresh":              fresh_result,
        "trending":           trending_result,
        "daily_brief":        fresh_result.get("daily_brief", ""),
        "top_trends":         fresh_result.get("top_trends", []),
        "growth_opportunities": fresh_result.get("growth_opportunities", []),
        "threats":            fresh_result.get("threats", []),
        "missed_opportunities": fresh_result.get("missed_opportunities", []),
        "strategic_moves":    fresh_result.get("strategic_moves", []),
        "tools_to_watch":     fresh_result.get("tools_to_watch", []),
        "hiring_signals":     fresh_result.get("hiring_signals", []),
        "_cached_at":         datetime.now().strftime("%H:%M, %b %d"),
    }


def _run_competitors(role: str) -> dict:
    return get_competitor_alerts(role)


def _run_trends(role: str, report_data: dict) -> dict:
    """Derive trends from already-cached report articles — no re-scraping."""
    from gemini_processor import generate_trends_forecast
    fresh_arts    = report_data.get("fresh", {}).get("top_articles", [])
    trending_arts = report_data.get("trending", {}).get("top_articles", [])
    cached_news = [
        {
            "title":       a.get("title", ""),
            "source":      a.get("source", ""),
            "_category":   "tech_trend",
            "description": a.get("short_summary", "") or a.get("what_happened", ""),
        }
        for a in (fresh_arts + trending_arts)
    ]
    if not cached_news:
        from gemini_processor import _fallback_trends_response
        result = _fallback_trends_response(role)
    else:
        result = generate_trends_forecast(cached_news, role)
    result["_cached_at"] = datetime.now().strftime("%H:%M, %b %d")
    return result


def _empty_block(role, tier):
    label = "last 48 hours" if tier == "fresh" else "trending past news"
    return {
        "daily_brief": f"No {label} articles found for {role}.",
        "top_articles": [], "top_trends": [], "growth_opportunities": [],
        "threats": [], "missed_opportunities": [], "strategic_moves": [],
        "tools_to_watch": [], "hiring_signals": [],
    }


# ── Background refresh ────────────────────────────────────────────────────────

def _background_refresh_role(role: str):
    """Refresh report + competitors + trends for one role in background."""
    rkey = f"report_{role}"
    ckey = f"competitors_{role}"
    tkey = f"trends_{role}"

    if _is_loading(rkey):
        print(f"[cache] {role} already refreshing, skipping")
        return

    _set_loading(rkey, True)
    print(f"[cache] Background refresh started for: {role}")
    try:
        report = _run_pipeline(role)
        _cache_set(rkey, report)
        print(f"[cache] ✓ Report refreshed for {role}")

        competitors = _run_competitors(role)
        _cache_set(ckey, competitors)
        print(f"[cache] ✓ Competitors refreshed for {role}")

        trends = _run_trends(role, report)
        _cache_set(tkey, trends)
        print(f"[cache] ✓ Trends refreshed for {role}")

    except Exception as e:
        print(f"[cache] ✗ Background refresh failed for {role}: {e}")
        _set_loading(rkey, False)


def _schedule_background_refresh():
    """Run every 2 hours — refresh only the currently cached roles (not all roles)."""
    while True:
        time.sleep(CACHE_TTL_SECONDS)
        print(f"\n[cache] ═══ Scheduled 2-hour refresh ═══")
        # Only refresh roles that are already in cache (were previously requested)
        with _cache_lock:
            cached_roles = [
                k.replace("report_", "")
                for k in list(_cache.keys())
                if k.startswith("report_")
            ]
        if not cached_roles:
            print("[cache] No cached roles to refresh — skipping")
            continue
        for role in cached_roles:
            threading.Thread(
                target=_background_refresh_role,
                args=(role,),
                daemon=True,
            ).start()


# ── Startup ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    # NO pre-warming — only scrape when user requests data or 2h timer fires
    # Start background refresh scheduler (fires every 2h for cached roles only)
    threading.Thread(target=_schedule_background_refresh, daemon=True).start()
    print("[api] ✓ Startup complete — 2h scheduler started (no pre-warming)")
    print("[api] Scraping will only happen on first user request or every 2 hours")


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/report")
async def report(role: str = "Institute Owner"):
    rkey = f"report_{role}"

    # 1. Serve from cache instantly if fresh
    cached = _cache_get(rkey)
    if cached:
        print(f"[api] ✓ Cache HIT for report/{role} ({_cache_age_str(rkey)})")
        return cached

    # 2. Cache miss or expired — run pipeline (first load or manual refresh)
    print(f"[api] Cache MISS for report/{role} — running pipeline")
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(executor, _run_pipeline, role)
        _cache_set(rkey, result)
        return result
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/competitor-alerts")
async def competitor_alerts(role: str = "Institute Owner"):
    ckey = f"competitors_{role}"

    cached = _cache_get(ckey)
    if cached:
        print(f"[api] ✓ Cache HIT for competitors/{role} ({_cache_age_str(ckey)})")
        return cached

    print(f"[api] Cache MISS for competitors/{role} — running pipeline")
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(executor, _run_competitors, role)
        _cache_set(ckey, result)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/trends")
async def trends_forecast(role: str = "Institute Owner"):
    tkey = f"trends_{role}"
    rkey = f"report_{role}"

    # Serve from cache instantly
    cached = _cache_get(tkey)
    if cached:
        print(f"[api] ✓ Cache HIT for trends/{role} ({_cache_age_str(tkey)})")
        return cached

    # Derive from report cache (no re-scraping)
    report_cached = _cache_get(rkey)
    if report_cached:
        print(f"[api] Deriving trends from report cache for {role}")
        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(executor, _run_trends, role, report_cached)
            _cache_set(tkey, result)
            return result
        except Exception as e:
            print(f"[trends] Derive failed: {e}")

    # Full fallback — run report pipeline first then derive trends
    print(f"[api] Cache MISS for trends/{role} — running full pipeline")
    try:
        loop = asyncio.get_event_loop()
        report_data = await loop.run_in_executor(executor, _run_pipeline, role)
        _cache_set(rkey, report_data)
        result = await loop.run_in_executor(executor, _run_trends, role, report_data)
        _cache_set(tkey, result)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/download-report")
async def download_report(role: str = "Institute Owner"):
    rkey = f"report_{role}"
    data = _cache_get(rkey)
    if not data:
        try:
            loop = asyncio.get_event_loop()
            data = await loop.run_in_executor(executor, _run_pipeline, role)
            _cache_set(rkey, data)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    try:
        pdf_bytes = build_pdf(data, role)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {e}")

    safe_role = role.replace("/", "-").replace(" ", "_")
    filename  = f"MorningPulse_{safe_role}_{datetime.now().strftime('%Y%m%d')}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


class ChatMessage(BaseModel):
    role:        str
    message:     str
    history:     List[dict] = []
    competitors: dict = {}


class SendEmailRequest(BaseModel):
    role:      str
    recipient: str


class SendWhatsAppRequest(BaseModel):
    role: str
    to:   str = "+919391065691"


def _save_scheduled_role(role: str, email: str):
    """Persist the active role + email so scheduler.py picks it up."""
    import json, os
    config_path = os.path.join(os.path.dirname(__file__), "scheduled_role.json")
    try:
        with open(config_path, "w") as f:
            json.dump({"role": role, "email": email}, f)
        print(f"[api] Saved scheduled role: {role} → {email}")
    except Exception as e:
        print(f"[api] Could not save scheduled role: {e}")


@app.post("/set-scheduled-role")
async def set_scheduled_role(body: SendEmailRequest):
    _save_scheduled_role(body.role, body.recipient)
    return {"status": "saved", "role": body.role, "email": body.recipient}


@app.get("/pdf/{filename}")
async def serve_pdf(filename: str):
    """Serve a temporarily saved PDF for Twilio media_url."""
    from whatsapp_sender import PDF_SERVE_DIR
    filepath = os.path.join(PDF_SERVE_DIR, filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="PDF not found")
    return FileResponse(
        filepath,
        media_type="application/pdf",
        filename=filename,
    )


@app.post("/send-whatsapp")
async def send_whatsapp(body: SendWhatsAppRequest):
    """Send the Morning Pulse PDF report via WhatsApp (Twilio)."""
    rkey = f"report_{body.role}"
    report_data = _cache_get(rkey)

    if not report_data:
        try:
            loop = asyncio.get_event_loop()
            report_data = await loop.run_in_executor(executor, _run_pipeline, body.role)
            _cache_set(rkey, report_data)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Could not load report: {e}")

    # Generate the same PDF as email
    try:
        pdf_bytes = build_pdf(report_data, body.role)
    except Exception as e:
        pdf_bytes = None
        print(f"[whatsapp] PDF generation failed: {e}")

    try:
        from whatsapp_sender import send_whatsapp_report
        # Ensure proper whatsapp: prefix
        to_number = body.to.strip()
        if not to_number.startswith("whatsapp:"):
            to_number = f"whatsapp:+{to_number.lstrip('+')}"

        # Detect public base URL (use ngrok/public URL in production)
        # For local testing, Twilio needs a publicly accessible URL
        # Set PUBLIC_URL env var to your ngrok URL when testing
        public_base = os.environ.get("PUBLIC_URL", "http://localhost:8000")

        loop = asyncio.get_event_loop()
        sid  = await loop.run_in_executor(
            executor,
            lambda: send_whatsapp_report(
                data=report_data,
                role=body.role,
                to=to_number,
                pdf_bytes=pdf_bytes,
                public_base_url=public_base,
            )
        )
        return {"status": "sent", "sid": sid, "to": body.to}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"WhatsApp send failed: {str(e)}")


@app.post("/send-email")
async def send_email(body: SendEmailRequest):
    """Send the Morning Pulse report to a given email address."""
    # Also save this as the scheduled role for future automated sends
    _save_scheduled_role(body.role, body.recipient)

    rkey = f"report_{body.role}"
    report_data = _cache_get(rkey)

    # If not cached, run pipeline first
    if not report_data:
        try:
            loop = asyncio.get_event_loop()
            report_data = await loop.run_in_executor(executor, _run_pipeline, body.role)
            _cache_set(rkey, report_data)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Could not load report: {e}")

    # Generate PDF
    try:
        pdf_bytes = build_pdf(report_data, body.role)
    except Exception as e:
        pdf_bytes = None
        print(f"[email] PDF generation failed: {e}")

    # Send email
    try:
        from mailer import send_report_email
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            executor,
            lambda: send_report_email(
                all_reports={body.role: report_data},
                pdf_attachments={body.role: pdf_bytes} if pdf_bytes else None,
                recipient=body.recipient,
            )
        )
        return {"status": "sent", "recipient": body.recipient}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Email failed: {str(e)}")


@app.post("/chat")
async def chat_endpoint(body: ChatMessage):
    rkey = f"report_{body.role}"
    report_data = _cache_get(rkey)
    if not report_data:
        try:
            loop = asyncio.get_event_loop()
            report_data = await loop.run_in_executor(executor, _run_pipeline, body.role)
            _cache_set(rkey, report_data)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Could not load report for chat: {e}")
    try:
        loop = asyncio.get_event_loop()
        reply = await loop.run_in_executor(
            executor,
            lambda: chatbot_chat(
                message=body.message,
                role=body.role,
                report=report_data,
                competitors=body.competitors,
                history=body.history,
            ),
        )
        return {"reply": reply}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/cache")
def clear_cache():
    """Clear all cache — next request will re-scrape."""
    with _cache_lock:
        _cache.clear()
    return {"status": "cache cleared"}


@app.get("/cache/status")
def cache_status():
    """Show cache age for all keys — useful for debugging."""
    with _cache_lock:
        status = {}
        for key, entry in _cache.items():
            age = int(time.time() - entry["ts"])
            expires_in = max(0, CACHE_TTL_SECONDS - age)
            status[key] = {
                "age_seconds":    age,
                "age_human":      f"{age // 60}m {age % 60}s",
                "expires_in":     f"{expires_in // 60}m",
                "cached_at":      entry.get("data", {}).get("_cached_at", "unknown") if isinstance(entry.get("data"), dict) else "n/a",
                "loading":        entry.get("loading", False),
            }
    return {"ttl_hours": 2, "entries": status}


@app.get("/health")
def health():
    with _cache_lock:
        keys = list(_cache.keys())
    return {
        "status":       "ok",
        "cached_keys":  keys,
        "cache_ttl_h":  2,
    }
