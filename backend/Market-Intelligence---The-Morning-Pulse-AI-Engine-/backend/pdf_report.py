"""
pdf_report.py - Morning Pulse AI
Premium executive intelligence report with 4 sections:
1. Competitor Updates  2. Pain Points  3. Trends  4. Suggested Actions
"""
import io
import textwrap
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate, Frame, PageTemplate, Paragraph,
    Spacer, Table, TableStyle, HRFlowable, KeepTogether,
)

# ── Palette ───────────────────────────────────────────────────────────────────
C_BG       = colors.white
C_NAVY     = colors.HexColor("#0f172a")
C_BLUE     = colors.HexColor("#3b82f6")
C_INDIGO   = colors.HexColor("#6366f1")
C_RED      = colors.HexColor("#dc2626")
C_AMBER    = colors.HexColor("#d97706")
C_GREEN    = colors.HexColor("#16a34a")
C_PURPLE   = colors.HexColor("#7c3aed")
C_TEAL     = colors.HexColor("#0891b2")
C_GRAY     = colors.HexColor("#64748b")
C_LGRAY    = colors.HexColor("#f1f5f9")
C_BORDER   = colors.HexColor("#e2e8f0")
C_TEXT     = colors.HexColor("#1e293b")
C_MUTED    = colors.HexColor("#475569")

W, H   = A4
MARGIN = 18 * mm

SECTION_COLORS = {
    "competitor": C_RED,
    "pain":       C_AMBER,
    "trends":     C_PURPLE,
    "actions":    C_GREEN,
}

def _s(name, **kw):
    base = getSampleStyleSheet()["Normal"]
    return ParagraphStyle(name, parent=base, **kw)

S = {
    "title":    _s("t",  fontSize=26, textColor=colors.white, fontName="Helvetica-Bold",
                   alignment=TA_CENTER, leading=30),
    "subtitle": _s("st", fontSize=10, textColor=colors.HexColor("#94a3b8"),
                   alignment=TA_CENTER, leading=13),
    "date":     _s("dt", fontSize=9,  textColor=colors.HexColor("#64748b"),
                   alignment=TA_CENTER),
    "sec_head": _s("sh", fontSize=13, textColor=colors.white, fontName="Helvetica-Bold",
                   leading=16),
    "card_title":_s("ct",fontSize=10, textColor=C_NAVY, fontName="Helvetica-Bold", leading=13),
    "card_body": _s("cb",fontSize=8.5,textColor=C_TEXT, leading=11.5, alignment=TA_JUSTIFY),
    "bullet":    _s("bl",fontSize=8.5,textColor=C_TEXT, leading=11, leftIndent=10),
    "badge":     _s("bg",fontSize=7,  textColor=colors.white, fontName="Helvetica-Bold",
                   alignment=TA_CENTER),
    "meta":      _s("mt",fontSize=7.5,textColor=C_MUTED, leading=10),
    "action":    _s("ac",fontSize=8.5,textColor=C_TEXT, leading=11.5),
    "fallback":  _s("fb",fontSize=9,  textColor=C_MUTED, leading=12, fontName="Helvetica-Oblique"),
}

def _sp(h=4):  return Spacer(1, h)
def _hr(c=C_BORDER, t=0.5): return HRFlowable(width="100%", thickness=t, color=c, spaceAfter=2, spaceBefore=2)

def _wrap(text, max_chars=120):
    if not text: return ""
    text = str(text).strip()
    if len(text) <= max_chars: return text
    return textwrap.fill(text, max_chars)

def _clean(text, max_words=30):
    if not text: return ""
    words = str(text).strip().split()
    result = " ".join(words[:max_words])
    if len(words) > max_words and not result.endswith((".", "!", "?")):
        result += "."
    return result

def _badge_cell(label, color):
    return Table(
        [[Paragraph(label, S["badge"])]],
        colWidths=[18*mm],
        style=TableStyle([
            ("BACKGROUND", (0,0), (-1,-1), color),
            ("ROUNDEDCORNERS", [3]),
            ("TOPPADDING",    (0,0), (-1,-1), 2),
            ("BOTTOMPADDING", (0,0), (-1,-1), 2),
            ("LEFTPADDING",   (0,0), (-1,-1), 4),
            ("RIGHTPADDING",  (0,0), (-1,-1), 4),
        ])
    )

def _priority_badge(urgency):
    if urgency >= 8:   return _badge_cell("HIGH",   C_RED)
    if urgency >= 5:   return _badge_cell("MEDIUM", C_AMBER)
    return                    _badge_cell("LOW",    C_GREEN)

class _Page(PageTemplate):
    def __init__(self, doc, role, date_str):
        self.role     = role
        self.date_str = date_str
        frame = Frame(MARGIN, 14*mm, W - 2*MARGIN, H - 2*MARGIN - 14*mm,
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        super().__init__("main", [frame])

    def beforeDrawPage(self, canvas, doc):
        canvas.saveState()
        canvas.setFillColor(C_BG)
        canvas.rect(0, 0, W, H, fill=1, stroke=0)
        # Footer
        canvas.setFillColor(C_LGRAY)
        canvas.rect(0, 0, W, 13*mm, fill=1, stroke=0)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(C_GRAY)
        canvas.drawString(MARGIN, 5*mm, f"Morning Pulse AI  ·  {self.role}  ·  {self.date_str}  ·  Confidential")
        canvas.drawRightString(W - MARGIN, 5*mm, f"Page {doc.page}")
        canvas.restoreState()

def _section_banner(title, icon, color, col_w):
    banner = Table(
        [[Paragraph(f"{icon}  {title}", S["sec_head"])]],
        colWidths=[col_w],
        style=TableStyle([
            ("BACKGROUND",    (0,0), (-1,-1), color),
            ("TOPPADDING",    (0,0), (-1,-1), 10),
            ("BOTTOMPADDING", (0,0), (-1,-1), 10),
            ("LEFTPADDING",   (0,0), (-1,-1), 14),
            ("RIGHTPADDING",  (0,0), (-1,-1), 14),
            ("ROUNDEDCORNERS",[6]),
        ])
    )
    return banner

def _article_card(article, idx, col_w, accent):
    urgency = article.get("urgency_score", 5)
    title   = _wrap(article.get("title", ""), 90)
    summary = _clean(article.get("short_summary", "") or article.get("what_happened", ""), 35)
    action  = _clean(article.get("recommended_action", ""), 30)
    source  = article.get("source", "")
    date    = article.get("published_date", "")
    link    = article.get("link", "")

    meta_parts = []
    if source: meta_parts.append(source)
    if date:   meta_parts.append(date)
    meta_str = "  ·  ".join(meta_parts)

    inner = [
        [_priority_badge(urgency),
         Paragraph(f"<b>{idx}.</b> {title}", S["card_title"]),
         Paragraph("", S["meta"])],
    ]
    if summary:
        inner.append([Paragraph("", S["meta"]),
                      Paragraph(summary, S["card_body"]),
                      Paragraph("", S["meta"])])
    if action:
        inner.append([Paragraph("", S["meta"]),
                      Paragraph(f"<b>Action:</b> {action}", S["action"]),
                      Paragraph("", S["meta"])])
    if meta_str:
        inner.append([Paragraph("", S["meta"]),
                      Paragraph(meta_str, S["meta"]),
                      Paragraph("", S["meta"])])

    card = Table(inner, colWidths=[20*mm, col_w - 24*mm, 4*mm],
                 style=TableStyle([
                     ("VALIGN",       (0,0), (-1,-1), "TOP"),
                     ("LEFTPADDING",  (0,0), (-1,-1), 0),
                     ("RIGHTPADDING", (0,0), (-1,-1), 0),
                     ("TOPPADDING",   (0,0), (-1,-1), 3),
                     ("BOTTOMPADDING",(0,0), (-1,-1), 3),
                 ]))

    wrapper = Table([[card]], colWidths=[col_w],
                    style=TableStyle([
                        ("BACKGROUND",    (0,0), (-1,-1), C_LGRAY),
                        ("BOX",           (0,0), (-1,-1), 1.5, accent),
                        ("LEFTPADDING",   (0,0), (-1,-1), 10),
                        ("RIGHTPADDING",  (0,0), (-1,-1), 10),
                        ("TOPPADDING",    (0,0), (-1,-1), 8),
                        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
                        ("ROUNDEDCORNERS",[5]),
                    ]))
    return wrapper

def _trend_card(trend_text, idx, col_w):
    icons = ["📈", "🤖", "🎓", "💡", "🔥", "⚡", "🌐", "🚀"]
    icon  = icons[idx % len(icons)]
    text  = _clean(trend_text, 30)
    row   = Table(
        [[Paragraph(icon, _s("ti", fontSize=14, leading=16)),
          Paragraph(text, S["card_body"])]],
        colWidths=[10*mm, col_w - 14*mm],
        style=TableStyle([
            ("VALIGN",       (0,0), (-1,-1), "MIDDLE"),
            ("LEFTPADDING",  (0,0), (-1,-1), 0),
            ("RIGHTPADDING", (0,0), (-1,-1), 0),
            ("TOPPADDING",   (0,0), (-1,-1), 2),
            ("BOTTOMPADDING",(0,0), (-1,-1), 2),
        ])
    )
    wrapper = Table([[row]], colWidths=[col_w],
                    style=TableStyle([
                        ("BACKGROUND",    (0,0), (-1,-1), colors.HexColor("#faf5ff")),
                        ("BOX",           (0,0), (-1,-1), 1, C_PURPLE),
                        ("LEFTPADDING",   (0,0), (-1,-1), 10),
                        ("RIGHTPADDING",  (0,0), (-1,-1), 10),
                        ("TOPPADDING",    (0,0), (-1,-1), 7),
                        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
                        ("ROUNDEDCORNERS",[5]),
                    ]))
    return wrapper

def _action_card(action_text, idx, col_w):
    text = _clean(action_text, 35)
    row  = Table(
        [[Table([[Paragraph(str(idx), _s("an", fontSize=9, textColor=colors.white,
                                         fontName="Helvetica-Bold", alignment=TA_CENTER))]],
                colWidths=[7*mm],
                style=TableStyle([
                    ("BACKGROUND",    (0,0), (-1,-1), C_GREEN),
                    ("ROUNDEDCORNERS",[10]),
                    ("TOPPADDING",    (0,0), (-1,-1), 2),
                    ("BOTTOMPADDING", (0,0), (-1,-1), 2),
                    ("LEFTPADDING",   (0,0), (-1,-1), 0),
                    ("RIGHTPADDING",  (0,0), (-1,-1), 0),
                ])),
          Paragraph(text, S["action"])]],
        colWidths=[10*mm, col_w - 14*mm],
        style=TableStyle([
            ("VALIGN",       (0,0), (-1,-1), "MIDDLE"),
            ("LEFTPADDING",  (0,0), (-1,-1), 0),
            ("RIGHTPADDING", (0,0), (-1,-1), 0),
            ("TOPPADDING",   (0,0), (-1,-1), 2),
            ("BOTTOMPADDING",(0,0), (-1,-1), 2),
        ])
    )
    wrapper = Table([[row]], colWidths=[col_w],
                    style=TableStyle([
                        ("BACKGROUND",    (0,0), (-1,-1), colors.HexColor("#f0fdf4")),
                        ("BOX",           (0,0), (-1,-1), 1, C_GREEN),
                        ("LEFTPADDING",   (0,0), (-1,-1), 10),
                        ("RIGHTPADDING",  (0,0), (-1,-1), 10),
                        ("TOPPADDING",    (0,0), (-1,-1), 7),
                        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
                        ("ROUNDEDCORNERS",[5]),
                    ]))
    return wrapper

def _fallback_card(message, col_w, color):
    return Table(
        [[Paragraph(message, S["fallback"])]],
        colWidths=[col_w],
        style=TableStyle([
            ("BACKGROUND",    (0,0), (-1,-1), C_LGRAY),
            ("BOX",           (0,0), (-1,-1), 0.5, color),
            ("LEFTPADDING",   (0,0), (-1,-1), 12),
            ("RIGHTPADDING",  (0,0), (-1,-1), 12),
            ("TOPPADDING",    (0,0), (-1,-1), 10),
            ("BOTTOMPADDING", (0,0), (-1,-1), 10),
            ("ROUNDEDCORNERS",[5]),
        ])
    )

def build_pdf(data: dict, role: str) -> bytes:
    buf      = io.BytesIO()
    now      = datetime.now()
    date_str = now.strftime("%B %d, %Y")

    doc = BaseDocTemplate(
        buf, pagesize=A4,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN,  bottomMargin=16*mm,
    )
    doc.addPageTemplates([_Page(doc, role, date_str)])

    col_w = W - 2 * MARGIN
    story = []

    # ── HEADER BANNER ─────────────────────────────────────────────────────────
    header = Table(
        [[Paragraph("Morning Pulse AI", S["title"])],
         [Paragraph("Daily Intelligence Report", S["subtitle"])],
         [Paragraph(f"Prepared for: {role}  ·  {date_str}", S["date"])]],
        colWidths=[col_w],
        style=TableStyle([
            ("BACKGROUND",    (0,0), (-1,-1), C_NAVY),
            ("TOPPADDING",    (0,0), (-1,-1), 18),
            ("BOTTOMPADDING", (0,0), (-1,-1), 18),
            ("LEFTPADDING",   (0,0), (-1,-1), 16),
            ("RIGHTPADDING",  (0,0), (-1,-1), 16),
            ("ROUNDEDCORNERS",[8]),
        ])
    )
    story += [header, _sp(10)]

    # ── SCORECARD ─────────────────────────────────────────────────────────────
    all_articles = (
        data.get("fresh", {}).get("top_articles", []) +
        data.get("trending", {}).get("top_articles", []) +
        data.get("top_articles", [])
    )
    seen_t, unique_arts = set(), []
    for a in all_articles:
        t = a.get("title", "")
        if t and t not in seen_t:
            seen_t.add(t)
            unique_arts.append(a)

    competitor_arts = [a for a in unique_arts if a.get("_category") == "competitor"
                       or any(k in a.get("source","").lower()
                              for k in ["techcrunch","guardian","edsurge","newsdata","google news"])][:5]
    pain_arts       = [a for a in unique_arts if a.get("_category") == "pain_point"
                       or any(k in a.get("source","").lower()
                              for k in ["reddit","linkedin"])][:4]
    trends_list     = (data.get("top_trends") or data.get("fresh",{}).get("top_trends",[]))[:6]
    actions_list    = []
    for x in data.get("strategic_moves",[])[:3]:   actions_list.append(x)
    for x in data.get("growth_opportunities",[])[:3]:
        if x not in actions_list: actions_list.append(x)
    for a in unique_arts[:3]:
        act = a.get("recommended_action","")
        if act and act not in actions_list: actions_list.append(act)
    actions_list = actions_list[:6]

    high_count = sum(1 for a in unique_arts if a.get("urgency_score",0) >= 8)

    score_data = [[
        Table([[Paragraph(str(len(competitor_arts)), _s("sv", fontSize=20, textColor=C_RED,
                          fontName="Helvetica-Bold", alignment=TA_CENTER))],
               [Paragraph("Competitor\nUpdates", _s("sl", fontSize=7, textColor=C_MUTED,
                          alignment=TA_CENTER, leading=9))]],
              colWidths=[col_w/4 - 4],
              style=TableStyle([("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)])),
        Table([[Paragraph(str(len(pain_arts)), _s("sv2", fontSize=20, textColor=C_AMBER,
                          fontName="Helvetica-Bold", alignment=TA_CENTER))],
               [Paragraph("Pain\nPoints", _s("sl2", fontSize=7, textColor=C_MUTED,
                          alignment=TA_CENTER, leading=9))]],
              colWidths=[col_w/4 - 4],
              style=TableStyle([("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)])),
        Table([[Paragraph(str(len(trends_list)), _s("sv3", fontSize=20, textColor=C_PURPLE,
                          fontName="Helvetica-Bold", alignment=TA_CENTER))],
               [Paragraph("Trends\nDetected", _s("sl3", fontSize=7, textColor=C_MUTED,
                          alignment=TA_CENTER, leading=9))]],
              colWidths=[col_w/4 - 4],
              style=TableStyle([("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)])),
        Table([[Paragraph(str(high_count), _s("sv4", fontSize=20, textColor=C_RED,
                          fontName="Helvetica-Bold", alignment=TA_CENTER))],
               [Paragraph("High\nPriority", _s("sl4", fontSize=7, textColor=C_MUTED,
                          alignment=TA_CENTER, leading=9))]],
              colWidths=[col_w/4 - 4],
              style=TableStyle([("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)])),
    ]]
    scorecard = Table(score_data, colWidths=[col_w/4]*4,
                      style=TableStyle([
                          ("BACKGROUND",    (0,0), (-1,-1), C_LGRAY),
                          ("BOX",           (0,0), (-1,-1), 0.5, C_BORDER),
                          ("INNERGRID",     (0,0), (-1,-1), 0.5, C_BORDER),
                          ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
                          ("TOPPADDING",    (0,0), (-1,-1), 0),
                          ("BOTTOMPADDING", (0,0), (-1,-1), 0),
                          ("LEFTPADDING",   (0,0), (-1,-1), 0),
                          ("RIGHTPADDING",  (0,0), (-1,-1), 0),
                      ]))
    story += [scorecard, _sp(12)]

    # ── SECTION 1: COMPETITOR UPDATES ─────────────────────────────────────────
    story += [
        KeepTogether([_section_banner("1.  COMPETITOR UPDATES", "🏆", C_RED, col_w)]),
        _sp(6),
    ]
    if competitor_arts:
        for i, art in enumerate(competitor_arts, 1):
            story += [KeepTogether([_article_card(art, i, col_w, C_RED)]), _sp(5)]
    else:
        story += [_fallback_card(
            "No major competitor updates detected today. The market appears stable. "
            "Monitor competitor channels for product launches, pricing changes, and funding announcements.",
            col_w, C_RED), _sp(5)]

    story += [_sp(6)]

    # ── SECTION 2: PAIN POINTS ────────────────────────────────────────────────
    story += [
        KeepTogether([_section_banner("2.  USER PAIN POINTS", "😤", C_AMBER, col_w)]),
        _sp(6),
    ]
    if pain_arts:
        for i, art in enumerate(pain_arts, 1):
            story += [KeepTogether([_article_card(art, i, col_w, C_AMBER)]), _sp(5)]
    else:
        story += [_fallback_card(
            "No significant user pain points surfaced today. "
            "Common friction areas to monitor: grading workload, LMS integration issues, "
            "parent communication gaps, and student engagement challenges.",
            col_w, C_AMBER), _sp(5)]

    story += [_sp(6)]

    # ── SECTION 3: TRENDS ─────────────────────────────────────────────────────
    story += [
        KeepTogether([_section_banner("3.  TRENDS — AI PERSONALISED LEARNING RISING", "📈", C_PURPLE, col_w)]),
        _sp(6),
    ]
    if trends_list:
        for i, trend in enumerate(trends_list):
            story += [KeepTogether([_trend_card(trend, i, col_w)]), _sp(4)]
    else:
        for i, trend in enumerate([
            "AI-powered personalised learning platforms are seeing rapid adoption across K-12 and higher education.",
            "Hybrid learning models combining online and offline instruction are becoming the new standard.",
            "Vernacular EdTech content is experiencing a surge in demand across tier-2 and tier-3 cities.",
            "Gamification mechanics are proving effective in improving student retention and engagement.",
        ]):
            story += [KeepTogether([_trend_card(trend, i, col_w)]), _sp(4)]

    story += [_sp(6)]

    # ── SECTION 4: SUGGESTED ACTIONS ─────────────────────────────────────────
    story += [
        KeepTogether([_section_banner("4.  SUGGESTED ACTIONS", "⚡", C_GREEN, col_w)]),
        _sp(6),
    ]
    if actions_list:
        for i, action in enumerate(actions_list, 1):
            story += [KeepTogether([_action_card(action, i, col_w)]), _sp(4)]
    else:
        for i, action in enumerate([
            "Evaluate AI tutoring tools and pilot with a small student cohort to measure engagement impact.",
            "Conduct a competitive audit of top EdTech platforms to identify feature gaps in your offering.",
            "Survey teachers and students to surface top three operational pain points for immediate resolution.",
            "Explore partnerships with vernacular content providers to expand your addressable market.",
        ], 1):
            story += [KeepTogether([_action_card(action, i, col_w)]), _sp(4)]

    story += [_sp(8)]

    # ── CONCLUSION ────────────────────────────────────────────────────────────
    brief = _clean(data.get("daily_brief","") or data.get("fresh",{}).get("daily_brief",""), 40)
    if brief:
        conclusion = Table(
            [[Paragraph("<b>Executive Summary</b>", _s("es", fontSize=10, textColor=C_NAVY,
                                                        fontName="Helvetica-Bold")),
              Paragraph(brief, S["card_body"])]],
            colWidths=[32*mm, col_w - 36*mm],
            style=TableStyle([
                ("BACKGROUND",    (0,0), (-1,-1), colors.HexColor("#eff6ff")),
                ("BOX",           (0,0), (-1,-1), 1.5, C_BLUE),
                ("VALIGN",        (0,0), (-1,-1), "TOP"),
                ("LEFTPADDING",   (0,0), (-1,-1), 12),
                ("RIGHTPADDING",  (0,0), (-1,-1), 12),
                ("TOPPADDING",    (0,0), (-1,-1), 10),
                ("BOTTOMPADDING", (0,0), (-1,-1), 10),
                ("ROUNDEDCORNERS",[6]),
            ])
        )
        story += [conclusion]

    doc.build(story)
    buf.seek(0)
    return buf.read()
