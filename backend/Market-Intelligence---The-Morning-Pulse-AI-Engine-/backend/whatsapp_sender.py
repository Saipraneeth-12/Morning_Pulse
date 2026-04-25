"""
whatsapp_sender.py — Morning Pulse AI
Sends the Morning Pulse PDF report via WhatsApp using Twilio.

Strategy:
1. Upload PDF to Twilio Media API → get a Twilio-hosted URL
2. Send that URL as media_url in the WhatsApp message
3. No ngrok needed — Twilio hosts the file itself
"""
import os
import io
import base64
import requests as req_lib
from datetime import datetime
from twilio.rest import Client

# ── Twilio Credentials ────────────────────────────────────────────────────────
ACCOUNT_SID   = "ACf992056d6ddcf04f106e184fbfb76ac0"
AUTH_TOKEN    = "ad1faf94c85c1f2bf3f1fc183f1609c9"
FROM_WHATSAPP = "whatsapp:+14155238886"
DEFAULT_TO    = "whatsapp:+919391065691"

client = Client(ACCOUNT_SID, AUTH_TOKEN)

PDF_SERVE_DIR = os.path.join(os.path.dirname(__file__), "served_pdfs")
os.makedirs(PDF_SERVE_DIR, exist_ok=True)


def _t(text: str, n: int = 100) -> str:
    if not text:
        return ""
    text = str(text).strip()
    return text[:n] + "…" if len(text) > n else text


def upload_pdf_to_twilio(pdf_bytes: bytes, role: str) -> str:
    """
    Upload PDF bytes to Twilio Media API.
    Returns the public Twilio media URL that can be used in messages.
    No ngrok needed — Twilio hosts the file.
    """
    safe     = role.replace("/", "-").replace(" ", "_")
    filename = f"MorningPulse_{safe}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

    # Twilio Media API endpoint
    url = f"https://mcs.us1.twilio.com/v1/Services/{ACCOUNT_SID}/Media"

    response = req_lib.post(
        url,
        auth=(ACCOUNT_SID, AUTH_TOKEN),
        files={
            "Media": (filename, io.BytesIO(pdf_bytes), "application/pdf"),
        },
        data={
            "FileName": filename,
        },
        timeout=30,
    )

    if response.status_code in (200, 201):
        media_sid = response.json().get("sid", "")
        media_url = f"https://mcs.us1.twilio.com/v1/Services/{ACCOUNT_SID}/Media/{media_sid}/Content"
        print(f"[whatsapp] ✓ PDF uploaded to Twilio | SID: {media_sid}")
        return media_url
    else:
        raise Exception(f"Twilio media upload failed: {response.status_code} {response.text[:200]}")


def build_full_report_message(data: dict, role: str) -> str:
    """Build a complete WhatsApp message with all 4 sections."""
    now   = datetime.now().strftime("%b %d, %Y  %I:%M %p")
    brief = _t(
        data.get("daily_brief") or
        data.get("fresh", {}).get("daily_brief", ""),
        160
    )

    all_articles = (
        data.get("fresh", {}).get("top_articles", []) +
        data.get("trending", {}).get("top_articles", []) +
        data.get("top_articles", [])
    )
    seen, unique = set(), []
    for a in all_articles:
        t = a.get("title", "")
        if t and t not in seen:
            seen.add(t)
            unique.append(a)

    comp_arts = [a for a in unique
                 if a.get("_category") == "competitor"
                 or any(k in a.get("source", "").lower()
                        for k in ["techcrunch", "guardian", "edsurge", "google news"])][:4]

    pain_arts = [a for a in unique
                 if a.get("_category") == "pain_point"
                 or any(k in a.get("source", "").lower()
                        for k in ["reddit", "linkedin"])][:3]

    trends = (data.get("top_trends") or
              data.get("fresh", {}).get("top_trends", []))[:5]

    actions = []
    for x in (data.get("strategic_moves") or [])[:3]:
        actions.append(x)
    for x in (data.get("growth_opportunities") or [])[:2]:
        if x not in actions:
            actions.append(x)
    for a in unique[:3]:
        act = a.get("recommended_action", "")
        if act and act not in actions:
            actions.append(act)
    actions = actions[:5]

    lines = [
        "━━━━━━━━━━━━━━━━━━━━━━━",
        "🌅 *MORNING PULSE AI*",
        f"📋 Daily Intelligence Report",
        f"👤 {role}",
        f"🕐 {now}",
        "━━━━━━━━━━━━━━━━━━━━━━━",
    ]

    if brief:
        lines += ["", "📌 *Summary*", brief]

    lines += ["", "━━━━━━━━━━━━━━━━━━━━━━━",
              "🏆 *1. COMPETITOR UPDATES*",
              "━━━━━━━━━━━━━━━━━━━━━━━"]
    if comp_arts:
        for i, a in enumerate(comp_arts, 1):
            urgency = a.get("urgency_score", 5)
            badge   = "🔴" if urgency >= 8 else "🟡" if urgency >= 5 else "🟢"
            title   = _t(a.get("title", ""), 90)
            action  = _t(a.get("recommended_action", ""), 80)
            lines.append(f"{badge} *{i}.* {title}")
            if action:
                lines.append(f"   ↳ {action}")
    else:
        lines.append("No major competitor updates today.")

    lines += ["", "━━━━━━━━━━━━━━━━━━━━━━━",
              "😤 *2. USER PAIN POINTS*",
              "━━━━━━━━━━━━━━━━━━━━━━━"]
    if pain_arts:
        for i, a in enumerate(pain_arts, 1):
            title  = _t(a.get("title", ""), 90)
            source = a.get("source", "")
            lines.append(f"• *{i}.* {title}")
            if source:
                lines.append(f"   📍 {source}")
    else:
        lines.append("No significant pain points detected today.")

    lines += ["", "━━━━━━━━━━━━━━━━━━━━━━━",
              "📈 *3. TRENDS*",
              "━━━━━━━━━━━━━━━━━━━━━━━"]
    trend_icons = ["📈", "🤖", "🎓", "💡", "🔥"]
    if trends:
        for i, trend in enumerate(trends):
            lines.append(f"{trend_icons[i % len(trend_icons)]} {_t(trend, 90)}")
    else:
        lines.append("AI personalised learning is rising rapidly.")

    lines += ["", "━━━━━━━━━━━━━━━━━━━━━━━",
              "⚡ *4. SUGGESTED ACTIONS*",
              "━━━━━━━━━━━━━━━━━━━━━━━"]
    if actions:
        for i, action in enumerate(actions, 1):
            lines.append(f"*{i}.* {_t(action, 100)}")
    else:
        lines.append("Review competitor moves and identify quick wins.")

    lines += ["", "━━━━━━━━━━━━━━━━━━━━━━━",
              "_Powered by Morning Pulse AI · Campus Cortex_"]

    return "\n".join(lines)


def send_whatsapp_report(
    data: dict,
    role: str,
    to: str = None,
    pdf_bytes: bytes = None,
    public_base_url: str = None,
) -> str:
    """
    Send the Morning Pulse report via WhatsApp.

    Priority order:
    1. Upload PDF to Twilio Media API → send as attachment (no ngrok needed)
    2. Use public_base_url if set → send PDF via media_url
    3. Fallback → send full structured text report

    Returns the Twilio message SID.
    """
    to_number = to or DEFAULT_TO

    # Strategy 1: Upload PDF to Twilio Media API (preferred — no ngrok needed)
    if pdf_bytes:
        try:
            media_url = upload_pdf_to_twilio(pdf_bytes, role)
            caption   = (
                f"🌅 *Morning Pulse AI — {role}*\n"
                f"📋 Daily Intelligence Report\n"
                f"📅 {datetime.now().strftime('%b %d, %Y  %I:%M %p')}\n\n"
                f"📎 Full PDF report attached below.\n"
                f"_Powered by Morning Pulse AI · Campus Cortex_"
            )
            message = client.messages.create(
                from_=FROM_WHATSAPP,
                body=caption,
                media_url=[media_url],
                to=to_number,
            )
            print(f"[whatsapp] ✓ PDF sent via Twilio Media | SID: {message.sid}")
            return message.sid
        except Exception as e:
            print(f"[whatsapp] Twilio media upload failed ({e}), trying public URL...")

    # Strategy 2: Use public URL (ngrok)
    public_base = public_base_url or os.environ.get("PUBLIC_URL", "")
    if pdf_bytes and public_base and "localhost" not in public_base:
        try:
            from whatsapp_sender import save_pdf_for_serving
            filename  = save_pdf_for_serving(pdf_bytes, role)
            media_url = f"{public_base.rstrip('/')}/pdf/{filename}"
            caption   = (
                f"🌅 *Morning Pulse AI — {role}*\n"
                f"📋 Daily Intelligence Report\n"
                f"📅 {datetime.now().strftime('%b %d, %Y  %I:%M %p')}\n\n"
                f"📎 Full PDF report attached.\n"
                f"_Powered by Morning Pulse AI · Campus Cortex_"
            )
            message = client.messages.create(
                from_=FROM_WHATSAPP,
                body=caption,
                media_url=[media_url],
                to=to_number,
            )
            print(f"[whatsapp] ✓ PDF sent via public URL | SID: {message.sid}")
            return message.sid
        except Exception as e:
            print(f"[whatsapp] Public URL send failed ({e}), falling back to text...")

    # Strategy 3: Full structured text report (always works)
    body = build_full_report_message(data, role)
    MAX_LEN = 1550

    if len(body) <= MAX_LEN:
        message = client.messages.create(
            from_=FROM_WHATSAPP,
            body=body,
            to=to_number,
        )
        print(f"[whatsapp] ✓ Text report sent | SID: {message.sid}")
        return message.sid
    else:
        # Split into two messages
        split_at = body.rfind("\n", 0, MAX_LEN)
        part1    = body[:split_at]
        part2    = body[split_at:].strip()

        msg1 = client.messages.create(from_=FROM_WHATSAPP, body=part1, to=to_number)
        print(f"[whatsapp] ✓ Part 1 sent | SID: {msg1.sid}")

        import time
        time.sleep(1)

        msg2 = client.messages.create(from_=FROM_WHATSAPP, body=part2, to=to_number)
        print(f"[whatsapp] ✓ Part 2 sent | SID: {msg2.sid}")
        return msg1.sid


def save_pdf_for_serving(pdf_bytes: bytes, role: str) -> str:
    """Save PDF locally for serving via FastAPI /pdf/ endpoint."""
    safe  = role.replace("/", "-").replace(" ", "_")
    fname = f"MorningPulse_{safe}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    with open(os.path.join(PDF_SERVE_DIR, fname), "wb") as f:
        f.write(pdf_bytes)
    return fname
