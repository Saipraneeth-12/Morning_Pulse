"""
pdf_report.py — Morning Pulse AI
Poster-style 1-page report with simple language for non-technical readers.
"""
import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate, Frame, HRFlowable, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)

# ── Poster color palette ──────────────────────────────────────────────────────
C_BG        = colors.white
C_HEADER    = colors.HexColor("#1e3a8a")  # Deep blue
C_ACCENT    = colors.HexColor("#3b82f6")  # Bright blue
C_TEXT      = colors.HexColor("#1f2937")  # Dark gray
C_MUTED     = colors.HexColor("#6b7280")  # Medium gray
C_BORDER    = colors.HexColor("#e5e7eb")  # Light gray
C_RED       = colors.HexColor("#dc2626")  # Alert red
C_GREEN     = colors.HexColor("#059669")  # Success green
C_AMBER     = colors.HexColor("#f59e0b")  # Warning amber
C_HIGHLIGHT = colors.HexColor("#eff6ff")  # Light blue background

W, H = A4
MARGIN = 8 * mm  # Minimal margins for full-page coverage


def _style(name, **kw):
    base = getSampleStyleSheet()["Normal"]
    return ParagraphStyle(name, parent=base, **kw)


# Larger, more readable fonts
S_POSTER_TITLE = _style("poster_title", fontSize=28, textColor=colors.white, leading=32, 
                        alignment=TA_CENTER, fontName="Helvetica-Bold")
S_SUBTITLE     = _style("subtitle", fontSize=12, textColor=colors.white, leading=14, 
                        alignment=TA_CENTER)
S_SECTION      = _style("section", fontSize=13, textColor=C_HEADER, leading=16, 
                        fontName="Helvetica-Bold", spaceBefore=3, spaceAfter=2)
S_BODY         = _style("body", fontSize=10, textColor=C_TEXT, leading=13, 
                        alignment=TA_JUSTIFY)
S_BULLET       = _style("bullet", fontSize=10, textColor=C_TEXT, leading=12.5, 
                        leftIndent=10, bulletIndent=0)
S_HIGHLIGHT    = _style("highlight", fontSize=11, textColor=C_HEADER, leading=14, 
                        fontName="Helvetica-Bold")


def _hr(color=C_BORDER, thickness=1):
    return HRFlowable(width="100%", thickness=thickness, color=color, 
                      spaceAfter=2, spaceBefore=2)


def _sp(h=3):
    return Spacer(1, h)


class _PosterPage(PageTemplate):
    def __init__(self, doc):
        # Full page coverage with minimal margins
        frame = Frame(MARGIN, MARGIN, W - 2*MARGIN, H - 2*MARGIN,
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        super().__init__("poster", [frame])

    def beforeDrawPage(self, canvas, doc):
        canvas.saveState()
        # White background
        canvas.setFillColor(C_BG)
        canvas.rect(0, 0, W, H, fill=1, stroke=0)
        
        # Large top banner covering more space
        canvas.setFillColor(C_HEADER)
        canvas.rect(0, H - 35*mm, W, 35*mm, fill=1, stroke=0)
        
        # Footer bar
        canvas.setFillColor(C_HEADER)
        canvas.rect(0, 0, W, 10*mm, fill=1, stroke=0)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.white)
        canvas.drawString(MARGIN, 4*mm, "Morning Pulse AI  ·  Daily Intelligence Report")
        canvas.drawRightString(W - MARGIN, 4*mm, 
                              datetime.now().strftime('%B %d, %Y'))
        canvas.restoreState()


def _simplify_text(text, max_words=20):
    """
    Simplify and shorten text for non-technical readers.
    Remove jargon, keep it simple.
    """
    if not text:
        return ""
    
    # Remove common technical jargon
    replacements = {
        "leverage": "use",
        "utilize": "use",
        "implement": "start",
        "optimize": "improve",
        "synergy": "teamwork",
        "paradigm": "approach",
        "disruptive": "new",
        "innovative": "new",
        "cutting-edge": "latest",
        "state-of-the-art": "best",
        "scalable": "flexible",
        "robust": "strong",
        "seamless": "smooth",
        "holistic": "complete",
    }
    
    text_lower = text.lower()
    for old, new in replacements.items():
        text_lower = text_lower.replace(old, new)
    
    # Capitalize first letter
    text = text_lower[0].upper() + text_lower[1:] if text_lower else ""
    
    # Limit words
    words = text.split()
    if len(words) > max_words:
        return " ".join(words[:max_words]) + "..."
    return text


def _create_priority_box(number, title, action, urgency):
    """Create a visual priority box with clear title."""
    # Color based on urgency
    if urgency >= 8:
        bg_color = colors.HexColor("#fee2e2")  # Light red
        border_color = C_RED
        urgency_text = "🔴 HIGH PRIORITY"
    elif urgency >= 5:
        bg_color = colors.HexColor("#fef3c7")  # Light amber
        border_color = C_AMBER
        urgency_text = "🟡 MEDIUM PRIORITY"
    else:
        bg_color = colors.HexColor("#dbeafe")  # Light blue
        border_color = C_ACCENT
        urgency_text = "🟢 LOW PRIORITY"
    
    # Simplify text
    simple_title = _simplify_text(title, 18)
    simple_action = _simplify_text(action, 22)
    
    content = [
        Paragraph(f"<b>#{number}</b>", 
                 _style("pnum", fontSize=16, textColor=border_color, 
                       fontName="Helvetica-Bold")),
        _sp(2),
        Paragraph(f"<b>What Happened:</b>", 
                 _style("plabel", fontSize=9, textColor=C_MUTED, 
                       fontName="Helvetica-Bold")),
        Paragraph(simple_title, 
                 _style("ptitle", fontSize=11, textColor=C_HEADER, 
                       fontName="Helvetica-Bold", leading=14)),
        _sp(3),
        Paragraph(f"<b>What You Should Do:</b>", 
                 _style("plabel2", fontSize=9, textColor=C_MUTED, 
                       fontName="Helvetica-Bold")),
        Paragraph(simple_action, 
                 _style("paction", fontSize=10, textColor=C_TEXT, leading=13)),
        _sp(3),
        Paragraph(urgency_text, 
                 _style("purg", fontSize=9, textColor=border_color, 
                       fontName="Helvetica-Bold")),
    ]
    
    return Table([[content]], colWidths=[W - 2*MARGIN - 10],
                style=TableStyle([
                    ("BACKGROUND", (0,0), (-1,-1), bg_color),
                    ("BOX", (0,0), (-1,-1), 3, border_color),
                    ("LEFTPADDING", (0,0), (-1,-1), 12),
                    ("RIGHTPADDING", (0,0), (-1,-1), 12),
                    ("TOPPADDING", (0,0), (-1,-1), 10),
                    ("BOTTOMPADDING", (0,0), (-1,-1), 10),
                    ("VALIGN", (0,0), (-1,-1), "TOP"),
                ]))


def build_pdf(data: dict, role: str) -> bytes:
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4,
                          leftMargin=MARGIN, rightMargin=MARGIN,
                          topMargin=35*mm, bottomMargin=12*mm)
    doc.addPageTemplates([_PosterPage(doc)])

    story = []
    col_w = W - 2 * MARGIN
    now = datetime.now()
    date_str = now.strftime("%B %d, %Y")

    # Extract data
    fresh_articles = data.get("fresh", {}).get("top_articles", [])[:6]
    
    # Sort by urgency and get top 3 priorities
    all_articles = sorted(fresh_articles, 
                         key=lambda x: x.get("urgency_score", 0), 
                         reverse=True)[:3]
    
    trends = data.get("top_trends", [])[:4]
    opps = data.get("growth_opportunities", [])[:3]
    threats = data.get("threats", [])[:3]
    brief = data.get("daily_brief", "")

    # ── POSTER HEADER ─────────────────────────────────────────────────────────
    story += [
        _sp(1),
        Paragraph("📰 TODAY'S NEWS REPORT", S_POSTER_TITLE),
        _sp(2),
        Paragraph(f"Prepared for: {role}  •  {date_str}", S_SUBTITLE),
        _sp(6),
    ]

    # ── OVERVIEW BOX ──────────────────────────────────────────────────────────
    # Convert brief into bullet points
    def _brief_to_bullets(text, max_bullets=3):
        """Convert paragraph into simple bullet points."""
        if not text:
            return [
                "No major news today",
                "Check back tomorrow for updates",
                "All systems running normally"
            ]
        
        # Better sentence splitting using regex-like approach
        import re
        # Split on period, question mark, or exclamation followed by space
        sentences = re.split(r'[.!?]\s+', text)
        bullets = []
        
        for sentence in sentences[:max_bullets]:
            sentence = sentence.strip().rstrip('.!?')
            if sentence and len(sentence) > 10:  # Skip very short fragments
                # Simplify and shorten to 12 words for readability
                words = sentence.split()
                if len(words) > 12:
                    simple = ' '.join(words[:12]) + '...'
                else:
                    simple = sentence
                # Apply text simplification
                simple = _simplify_text(simple, 12)
                bullets.append(simple)
        
        # Ensure we have at least 2 bullets
        if len(bullets) == 0:
            bullets.append("Review the priority news below")
        if len(bullets) == 1:
            bullets.append("Check detailed sections for more information")
        
        return bullets[:max_bullets]
    
    brief_bullets = _brief_to_bullets(brief, 3)
    
    overview_content = [
        Paragraph("📋 WHAT HAPPENED TODAY - QUICK SUMMARY", S_SECTION),
        _sp(3),
    ]
    
    # Add bullet points with better styling
    for bullet in brief_bullets:
        overview_content.append(Paragraph(f"• {bullet}", 
                                         _style("brief_bullet", fontSize=10, 
                                               textColor=C_TEXT, leading=13, 
                                               leftIndent=10, bulletIndent=0)))
        overview_content.append(_sp(2))
        overview_content.append(_sp(2))
    
    overview_table = Table([[overview_content]], colWidths=[col_w])
    overview_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), C_HIGHLIGHT),
        ("BOX", (0,0), (-1,-1), 2, C_ACCENT),
        ("LEFTPADDING", (0,0), (-1,-1), 15),
        ("RIGHTPADDING", (0,0), (-1,-1), 15),
        ("TOPPADDING", (0,0), (-1,-1), 12),
        ("BOTTOMPADDING", (0,0), (-1,-1), 12),
    ]))
    story.append(overview_table)
    story.append(_sp(6))

    # ── QUICK STATS ───────────────────────────────────────────────────────────
    stats_data = [[
        Paragraph(f"<b>{len(fresh_articles)}</b><br/><font size=9>New Stories<br/>Today</font>", 
                 _style("stat", fontSize=18, textColor=C_GREEN, 
                       alignment=TA_CENTER, leading=20, fontName="Helvetica-Bold")),
        Paragraph(f"<b>{len([a for a in fresh_articles if a.get('urgency_score', 0) >= 8])}</b><br/><font size=9>Urgent<br/>Items</font>", 
                 _style("stat", fontSize=18, textColor=C_RED, 
                       alignment=TA_CENTER, leading=20, fontName="Helvetica-Bold")),
        Paragraph(f"<b>{len(opps)}</b><br/><font size=9>New<br/>Opportunities</font>", 
                 _style("stat", fontSize=18, textColor=C_ACCENT, 
                       alignment=TA_CENTER, leading=20, fontName="Helvetica-Bold")),
    ]]
    
    stats_table = Table(stats_data, colWidths=[col_w/3]*3)
    stats_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), colors.HexColor("#f9fafb")),
        ("BOX", (0,0), (-1,-1), 1, C_BORDER),
        ("INNERGRID", (0,0), (-1,-1), 1, C_BORDER),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
    ]))
    story.append(stats_table)
    story.append(_sp(6))

    # ── TOP 3 PRIORITIES ──────────────────────────────────────────────────────
    story.append(Paragraph("🎯 TOP 3 MOST IMPORTANT NEWS", S_SECTION))
    story.append(_sp(4))
    
    for i, article in enumerate(all_articles, 1):
        story.append(_create_priority_box(
            number=i,
            title=article.get('title', 'No title'),
            action=article.get('recommended_action', 'Review this news'),
            urgency=article.get('urgency_score', 5)
        ))
        story.append(_sp(4))

    # ── KEY INSIGHTS ──────────────────────────────────────────────────────────
    if trends:
        story.append(Paragraph("💡 KEY THINGS TO REMEMBER", S_SECTION))
        story.append(_sp(3))
        for trend in trends[:3]:
            simple_trend = _simplify_text(trend, 20)
            story.append(Paragraph(f"• {simple_trend}", S_BULLET))
            story.append(_sp(2))
        story.append(_sp(5))

    # ── OPPORTUNITIES & RISKS ─────────────────────────────────────────────────
    left_col = []
    right_col = []
    
    # Opportunities
    if opps:
        left_col.append(Paragraph("✅ GOOD NEWS - NEW OPPORTUNITIES", 
                                 _style("opp_title", fontSize=12, 
                                       textColor=C_GREEN, 
                                       fontName="Helvetica-Bold")))
        left_col.append(_sp(3))
        for opp in opps[:3]:
            simple_opp = _simplify_text(opp, 18)
            left_col.append(Paragraph(f"• {simple_opp}", 
                                     _style("opp", fontSize=10, textColor=C_TEXT, 
                                           leading=13, leftIndent=10)))
            left_col.append(_sp(2))
    
    # Threats/Risks
    if threats:
        right_col.append(Paragraph("⚠️ WATCH OUT - POTENTIAL RISKS", 
                                  _style("risk_title", fontSize=12, 
                                        textColor=C_RED, 
                                        fontName="Helvetica-Bold")))
        right_col.append(_sp(3))
        for threat in threats[:3]:
            simple_threat = _simplify_text(threat, 18)
            right_col.append(Paragraph(f"• {simple_threat}", 
                                      _style("risk", fontSize=10, textColor=C_TEXT, 
                                            leading=13, leftIndent=10)))
            right_col.append(_sp(2))
    
    # Create two-column layout
    if left_col or right_col:
        two_col_data = [[left_col, right_col]]
        two_col_table = Table(two_col_data, colWidths=[col_w/2 - 8, col_w/2 - 8])
        two_col_table.setStyle(TableStyle([
            ("VALIGN", (0,0), (-1,-1), "TOP"),
            ("LEFTPADDING", (0,0), (0,0), 0),
            ("RIGHTPADDING", (1,0), (1,0), 0),
        ]))
        story.append(two_col_table)
        story.append(_sp(5))

    # ── BOTTOM LINE ───────────────────────────────────────────────────────────
    story.append(_hr(C_ACCENT, 2))
    story.append(_sp(3))
    
    # Simple conclusion
    urgent_count = len([a for a in fresh_articles if a.get('urgency_score', 0) >= 8])
    if urgent_count > 0:
        conclusion = f"Action needed: {urgent_count} urgent items require immediate attention today."
    elif len(opps) > len(threats):
        conclusion = f"Good news: {len(opps)} new opportunities identified. Time to take action."
    else:
        conclusion = f"Stay informed: {len(fresh_articles)} new updates to review today."

    story.append(Paragraph(
        f"<b>BOTTOM LINE:</b> {conclusion}",
        _style("conclusion", fontSize=9, textColor=C_HEADER, leading=11, 
              fontName="Helvetica-Bold")
    ))

    # ── BUILD ─────────────────────────────────────────────────────────────────
    doc.build(story)
    buf.seek(0)
    return buf.read()
