"""
mailer.py — Morning Pulse AI
Sends a structured HTML email in the correct order:
  1. Competitor Updates
  2. User Pain Points
  3. Trends (AI-personalised learning rising)
  4. Suggested Actions
"""
import smtplib
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from datetime import datetime

# ── Config ────────────────────────────────────────────────────────────────────
SMTP_HOST    = "smtp.gmail.com"
SMTP_PORT    = 587
SENDER_EMAIL = "saipraneethkukunoor45@gmail.com"
SENDER_PASS  = "dskm vbru skct xarx"   # Gmail App Password
RECIPIENT    = "saipraneethkukunoor45@gmail.com"

ROLE_COLORS = {
    "Institute Owner":        "#6366f1",
    "Backend Developer":      "#0ea5e9",
    "Data Engineer":          "#a855f7",
    "Founder / Entrepreneur": "#22c55e",
    "Product Builder":        "#f59e0b",
}

ROLE_ICONS = {
    "Institute Owner":        "🏫",
    "Backend Developer":      "⚙️",
    "Data Engineer":          "📊",
    "Founder / Entrepreneur": "🚀",
    "Product Builder":        "🛠️",
}


# ── Section builders ──────────────────────────────────────────────────────────

def _section_header(number: str, title: str, icon: str, color: str) -> str:
    return f"""
    <div style="margin:28px 0 12px;">
      <div style="display:flex;align-items:center;gap:10px;padding:10px 16px;
                  background:{color}18;border-left:4px solid {color};border-radius:0 8px 8px 0;">
        <span style="font-size:18px;">{icon}</span>
        <div>
          <div style="font-size:10px;color:{color};font-weight:700;
                      text-transform:uppercase;letter-spacing:0.1em;">Section {number}</div>
          <div style="font-size:16px;font-weight:800;color:#f1f5f9;">{title}</div>
        </div>
      </div>
    </div>"""


def _competitor_card(article: dict, idx: int) -> str:
    """Card for competitor update articles."""
    urgency = article.get("urgency_score", 5)
    u_color = "#ef4444" if urgency >= 8 else ("#f59e0b" if urgency >= 5 else "#22c55e")
    link    = article.get("link", "")
    source  = article.get("source", "")
    date    = article.get("published_date", "")
    link_btn = (f'<a href="{link}" style="display:inline-block;background:#0ea5e922;color:#0ea5e9;'
                f'padding:3px 10px;border-radius:6px;font-size:11px;text-decoration:none;'
                f'font-weight:700;">↗ Read</a>') if link else ""

    return f"""
    <div style="background:#1a1d27;border-radius:10px;padding:14px 16px;
                margin-bottom:10px;border-left:3px solid {u_color};">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap;">
        <div style="flex:1;">
          <div style="font-size:13px;font-weight:700;color:#f1f5f9;margin-bottom:4px;">
            {idx}. {article.get('title', '')}
          </div>
          <div style="font-size:11px;color:#64748b;margin-bottom:6px;">
            {f'<span style="color:#6366f1;font-weight:600;">{source}</span>' if source else ''}
            {f' · {date}' if date else ''}
          </div>
          <div style="font-size:12px;color:#94a3b8;">{article.get('short_summary', '')}</div>
        </div>
        <div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px;">
          <span style="background:{u_color}22;color:{u_color};padding:2px 8px;
                       border-radius:10px;font-size:10px;font-weight:700;white-space:nowrap;">
            Urgency {urgency}/10
          </span>
          {link_btn}
        </div>
      </div>
    </div>"""


def _pain_point_card(article: dict, idx: int) -> str:
    """Card for user pain point articles (Reddit, teacher forums)."""
    source = article.get("source", "")
    link   = article.get("link", "")
    link_btn = (f'<a href="{link}" style="color:#f59e0b;font-size:11px;text-decoration:none;'
                f'font-weight:700;">↗ View Post</a>') if link else ""

    return f"""
    <div style="background:#1a1d27;border-radius:10px;padding:14px 16px;
                margin-bottom:10px;border-left:3px solid #f59e0b;">
      <div style="font-size:13px;font-weight:700;color:#f1f5f9;margin-bottom:4px;">
        {idx}. {article.get('title', '')}
      </div>
      <div style="font-size:11px;color:#64748b;margin-bottom:6px;">
        {f'<span style="color:#f59e0b;font-weight:600;">{source}</span>' if source else ''}
      </div>
      <div style="font-size:12px;color:#94a3b8;margin-bottom:6px;">
        {article.get('short_summary', '') or article.get('why_it_matters', '')}
      </div>
      {link_btn}
    </div>"""


def _trend_item(trend: str, idx: int) -> str:
    icons = ["📈", "🤖", "🎓", "💡", "🔥", "⚡"]
    icon  = icons[idx % len(icons)]
    return f"""
    <div style="display:flex;align-items:flex-start;gap:10px;padding:10px 0;
                border-bottom:1px solid #2d3148;">
      <span style="font-size:18px;flex-shrink:0;">{icon}</span>
      <div style="font-size:13px;color:#cbd5e1;line-height:1.5;">{trend}</div>
    </div>"""


def _action_item(action: str, idx: int) -> str:
    return f"""
    <div style="display:flex;align-items:flex-start;gap:12px;padding:10px 14px;
                background:#1a1d27;border-radius:8px;margin-bottom:8px;">
      <div style="background:#6366f1;color:#fff;border-radius:50%;width:22px;height:22px;
                  display:flex;align-items:center;justify-content:center;
                  font-size:11px;font-weight:800;flex-shrink:0;line-height:22px;
                  text-align:center;">{idx}</div>
      <div style="font-size:13px;color:#e2e8f0;line-height:1.5;">{action}</div>
    </div>"""


def _build_role_email(role: str, data: dict) -> str:
    """Build the 4-section email body for one role."""
    color = ROLE_COLORS.get(role, "#6366f1")
    icon  = ROLE_ICONS.get(role, "📌")
    brief = data.get("daily_brief", "")

    # Separate articles by category
    all_articles = (
        data.get("fresh", {}).get("top_articles", []) +
        data.get("trending", {}).get("top_articles", []) +
        data.get("top_articles", [])
    )

    # Deduplicate
    seen, unique_articles = set(), []
    for a in all_articles:
        t = a.get("title", "")
        if t and t not in seen:
            seen.add(t)
            unique_articles.append(a)

    # Categorise by source/category
    competitor_articles = [
        a for a in unique_articles
        if a.get("_category") == "competitor"
        or any(k in a.get("source", "").lower() for k in ["techcrunch", "guardian", "edsurge", "newsdata", "google news"])
    ][:5]

    pain_point_articles = [
        a for a in unique_articles
        if a.get("_category") == "pain_point"
        or "reddit" in a.get("source", "").lower()
        or "linkedin" in a.get("source", "").lower()
    ][:4]

    # Trends
    trends = (
        data.get("top_trends", []) or
        data.get("fresh", {}).get("top_trends", [])
    )[:6]

    # Suggested actions — combine strategic moves + growth opportunities
    actions = []
    for item in data.get("strategic_moves", [])[:3]:
        actions.append(item)
    for item in data.get("growth_opportunities", [])[:3]:
        if item not in actions:
            actions.append(item)
    # Also pull recommended_action from top articles
    for a in unique_articles[:3]:
        act = a.get("recommended_action", "")
        if act and act not in actions:
            actions.append(act)
    actions = actions[:6]

    # ── Build HTML sections ────────────────────────────────────────────────────

    # Section 1: Competitor Updates
    comp_html = _section_header("1", "Competitor Updates", "🏆", "#ef4444")
    if competitor_articles:
        comp_html += "".join(_competitor_card(a, i+1) for i, a in enumerate(competitor_articles))
    else:
        comp_html += '<p style="color:#64748b;font-size:13px;padding:8px 0;">No competitor updates found today.</p>'

    # Section 2: User Pain Points
    pain_html = _section_header("2", "User Pain Points", "😤", "#f59e0b")
    if pain_point_articles:
        pain_html += "".join(_pain_point_card(a, i+1) for i, a in enumerate(pain_point_articles))
    else:
        pain_html += '<p style="color:#64748b;font-size:13px;padding:8px 0;">No pain point signals found today.</p>'

    # Section 3: Trends
    trends_html = _section_header("3", "Trends — AI Personalised Learning Rising", "📈", "#a855f7")
    if trends:
        trends_html += "".join(_trend_item(t, i) for i, t in enumerate(trends))
    else:
        trends_html += '<p style="color:#64748b;font-size:13px;padding:8px 0;">No trend data available.</p>'

    # Section 4: Suggested Actions
    actions_html = _section_header("4", "Suggested Actions", "⚡", "#22c55e")
    if actions:
        actions_html += "".join(_action_item(a, i+1) for i, a in enumerate(actions))
    else:
        actions_html += '<p style="color:#64748b;font-size:13px;padding:8px 0;">No actions generated.</p>'

    return f"""
    <!-- Role Header -->
    <div style="background:linear-gradient(135deg,{color}22,#1a1d27);border-radius:12px;
                padding:20px;margin-bottom:8px;border:1px solid {color}44;">
      <div style="font-size:22px;font-weight:800;color:#fff;">{icon} {role}</div>
      <div style="font-size:13px;color:#94a3b8;margin-top:8px;line-height:1.6;
                  font-style:italic;">{brief}</div>
    </div>

    {comp_html}
    {pain_html}
    {trends_html}
    {actions_html}

    <hr style="border:none;border-top:1px solid #2d3148;margin:32px 0 24px;">
    """


def build_html(all_reports: dict, date_str: str) -> str:
    """Build full email HTML for all roles."""
    roles_html = "".join(
        _build_role_email(role, data)
        for role, data in all_reports.items()
    )

    toc = "".join(
        f'<span style="background:{ROLE_COLORS.get(r,"#6366f1")}22;'
        f'color:{ROLE_COLORS.get(r,"#6366f1")};padding:4px 12px;border-radius:20px;'
        f'font-size:12px;font-weight:700;margin:4px;display:inline-block;">'
        f'{ROLE_ICONS.get(r,"")} {r}</span>'
        for r in all_reports.keys()
    )

    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
</head>
<body style="margin:0;padding:0;background:#0f1117;
             font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
  <div style="max-width:680px;margin:0 auto;padding:24px 16px;">

    <!-- Header -->
    <div style="text-align:center;padding:32px 0 20px;">
      <div style="font-size:30px;font-weight:800;color:#fff;letter-spacing:-0.5px;">
        🌅 Morning Pulse AI
      </div>
      <div style="font-size:13px;color:#64748b;margin-top:6px;">
        Daily Market Intelligence Report
      </div>
      <div style="font-size:12px;color:#475569;margin-top:4px;">{date_str}</div>
      <div style="margin-top:16px;">{toc}</div>
    </div>

    <!-- Report structure legend -->
    <div style="background:#1a1d27;border-radius:10px;padding:14px 16px;margin-bottom:24px;">
      <div style="font-size:11px;color:#64748b;font-weight:700;
                  text-transform:uppercase;letter-spacing:0.08em;margin-bottom:8px;">
        Report Structure
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        <span style="font-size:12px;color:#ef4444;">🏆 1. Competitor Updates</span>
        <span style="color:#2d3148;">·</span>
        <span style="font-size:12px;color:#f59e0b;">😤 2. User Pain Points</span>
        <span style="color:#2d3148;">·</span>
        <span style="font-size:12px;color:#a855f7;">📈 3. Trends</span>
        <span style="color:#2d3148;">·</span>
        <span style="font-size:12px;color:#22c55e;">⚡ 4. Suggested Actions</span>
      </div>
    </div>

    <hr style="border:none;border-top:1px solid #2d3148;margin-bottom:24px;">

    {roles_html}

    <!-- Footer -->
    <div style="text-align:center;padding:20px 0;color:#334155;font-size:12px;">
      Morning Pulse AI © {datetime.now().year} · Powered by Google Gemini<br>
      Sources: Google News · Reddit · LinkedIn · The Guardian · NewsData.io
    </div>
  </div>
</body>
</html>"""


def send_report_email(
    all_reports: dict,
    pdf_attachments: dict = None,
    recipient: str = None,
):
    """
    Send the Morning Pulse report email.
    all_reports: {role: data_dict}
    pdf_attachments: {role: pdf_bytes} — optional
    recipient: override email — defaults to RECIPIENT constant
    """
    to_addr  = recipient or RECIPIENT
    date_str = datetime.now().strftime("%B %d, %Y  ·  %I:%M %p IST")
    subject  = f"🌅 Morning Pulse AI — Daily Intelligence · {datetime.now().strftime('%b %d, %Y')}"

    msg = MIMEMultipart("mixed")
    msg["From"]    = SENDER_EMAIL
    msg["To"]      = to_addr
    msg["Subject"] = subject

    html_body = build_html(all_reports, date_str)
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    if pdf_attachments:
        for role, pdf_bytes in pdf_attachments.items():
            safe = role.replace("/", "-").replace(" ", "_")
            part = MIMEApplication(pdf_bytes, _subtype="pdf")
            part.add_header(
                "Content-Disposition", "attachment",
                filename=f"MorningPulse_{safe}_{datetime.now().strftime('%Y%m%d')}.pdf",
            )
            msg.attach(part)

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(SENDER_EMAIL, SENDER_PASS)
        server.sendmail(SENDER_EMAIL, to_addr, msg.as_string())

    print(f"[mailer] ✓ Email sent to {to_addr}")
