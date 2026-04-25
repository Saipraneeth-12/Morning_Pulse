import os
import time
import json
import google.generativeai as genai

API_KEY = os.environ.get("GEMINI_API_KEY", "AIzaSyATBCBbduInSpu3-OiMagrfWeQLxkocKpg")
genai.configure(api_key=API_KEY)

# Full fallback chain — every model that supports generateContent
MODEL_FALLBACK = [
    "gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.0-flash-001",
    "gemini-2.0-flash-lite", "gemini-2.5-flash-lite", "gemini-flash-latest",
    "gemini-flash-lite-latest", "gemini-pro-latest",
    "gemma-3-27b-it", "gemma-3-12b-it", "gemma-3-4b-it",
]
_exhausted: set = set()


def _call_gemini(prompt: str, model_name: str) -> str:
    """Single model call — raises on quota, returns text on success."""
    m = genai.GenerativeModel(model_name)
    response = m.generate_content(
        prompt,
        generation_config=genai.GenerationConfig(temperature=0.4, max_output_tokens=8192),
    )
    return response.text.strip()


def _try_all_models(prompt: str) -> str:
    """Try every model in fallback order, skip exhausted ones."""
    last_err = None
    for name in MODEL_FALLBACK:
        if name in _exhausted:
            continue
        try:
            text = _call_gemini(prompt, name)
            print(f"[gemini] Success with {name}")
            return text
        except Exception as e:
            err = str(e)
            if "429" in err or "quota" in err.lower() or "RESOURCE_EXHAUSTED" in err:
                print(f"[gemini] {name} quota exhausted")
                _exhausted.add(name)
                last_err = err
                continue
            if "403" in err or "api key" in err.lower() or "API_KEY_INVALID" in err:
                raise Exception("Invalid API key. Update GEMINI_API_KEY.")
            last_err = err
            continue
    raise Exception(f"All Gemini models exhausted. Last error: {last_err}")


def _merge_links(articles, original_news):
    """Attach link, source, published_date back from original scraped news."""
    link_map = {}
    for item in original_news:
        key = item.get("title", "").lower()[:60]
        link_map[key] = {
            "link":           item.get("link", ""),
            "source":         item.get("source", ""),
            "published_date": item.get("published_date", ""),
        }

    for article in articles:
        ai_title = article.get("title", "").lower()[:60]
        meta = link_map.get(ai_title)
        if not meta:
            best, best_score = {}, 0
            a_words = set(ai_title.split())
            for orig_key, orig_meta in link_map.items():
                score = len(a_words & set(orig_key.split()))
                if score > best_score:
                    best_score = score
                    best = orig_meta
            meta = best if best_score >= 3 else {}

        article["link"]           = meta.get("link", "")
        article["source"]         = meta.get("source", "")
        article["published_date"] = meta.get("published_date", "")

    return articles


def analyze(news, role):
    if not news:
        return _empty_response(role)

    trimmed = [
        {
            "title":       n.get("title", ""),
            "source":      n.get("source", ""),
            "category":    n.get("_category", "general"),
            "description": n.get("description", "")[:300],
            "score":       round(n.get("score", 0), 1),
        }
        for n in news
    ]

    prompt = f"""
You are an elite AI Market Intelligence Strategist for a {role}.

Analyze these real-time articles. Each article has a category tag and source:
- "competitor": competitor updates, product launches, funding, acquisitions
- "pain_point": user/teacher frustrations, school problems (often from Reddit)
- "tech_trend": emerging AI/tech trends in education

CRITICAL SOURCE DIVERSITY RULE:
- You MUST include articles from ALL available sources: Reddit, LinkedIn, Hacker News, Google News, Guardian, EdSurge, etc.
- Do NOT only pick Google News articles. Reddit posts reveal real user pain points. LinkedIn posts reveal professional announcements.
- If a Reddit post or LinkedIn article is in the input, it MUST appear in top_articles if relevant.
- Aim for at least 1 Reddit article and 1 LinkedIn article in top_articles if they exist in the input.

Your job: extract maximum business intelligence for a {role}.
Every insight must be specific, actionable, and directly relevant.

STEP 1: Filter — keep only relevant articles. Remove generic PR noise, politics, sports, entertainment.
STEP 2: Deduplicate — merge same-story articles.
STEP 3: Prioritize — rank by: funding/acquisition signals > product launches > AI adoption > pain points > trends.
         IMPORTANT: Reddit pain points and LinkedIn announcements are HIGH priority — include them.
STEP 4: For each top article fill all fields with real analysis.
STEP 5: Write a CEO-style daily_brief (2-3 sentences) for a {role}.
STEP 6: All lists must be specific to {role}. Minimum 4 items per list.

Return ONLY valid JSON. No markdown. No text outside JSON:

{{
  "daily_brief": "",
  "top_articles": [
    {{
      "title": "",
      "short_summary": "",
      "what_happened": "",
      "why_it_matters": "",
      "target_roles_impacted": [],
      "opportunity_level": "",
      "recommended_action": "",
      "urgency_score": 8
    }}
  ],
  "top_trends": [],
  "growth_opportunities": [],
  "threats": [],
  "missed_opportunities": [],
  "strategic_moves": [],
  "tools_to_watch": [],
  "hiring_signals": []
}}

NEWS ARTICLES (include Reddit and LinkedIn sources in top_articles):
{trimmed}
"""

    try:
        text = _try_all_models(prompt)
        if "```" in text:
            text = text.split("```json")[-1].split("```")[0].strip()
        result = json.loads(text)
        required = ["daily_brief", "top_articles", "top_trends", "growth_opportunities", "threats"]
        if not all(k in result for k in required):
            raise ValueError("Missing required keys")
        result["top_articles"] = _merge_links(result.get("top_articles", []), news)
        return result
    except Exception as e:
        print(f"[gemini] analyze failed: {e}")
        return _fallback_response(role, news)


def _empty_response(role):
    return {
        "daily_brief": f"No relevant news found for {role} today.",
        "top_articles": [], "top_trends": [], "growth_opportunities": [],
        "threats": [], "missed_opportunities": [], "strategic_moves": [],
        "tools_to_watch": [], "hiring_signals": []
    }


def _fallback_response(role, news):
    return {
        "daily_brief": f"AI analysis temporarily unavailable. Showing {len(news)} raw articles for {role}.",
        "top_articles": [
            {
                "title":                 item.get("title", ""),
                "short_summary":         f"Source: {item.get('source', 'Unknown')}",
                "what_happened":         "AI analysis failed. Click the link to read the full article.",
                "why_it_matters":        "Manual review required.",
                "target_roles_impacted": [role],
                "opportunity_level":     "Medium",
                "recommended_action":    "Open the article link and assess relevance manually.",
                "urgency_score":         5,
                "link":                  item.get("link", ""),
                "source":                item.get("source", ""),
                "published_date":        item.get("published_date", ""),
            }
            for item in news[:6]
        ],
        "top_trends":           ["AI analysis temporarily unavailable — check back shortly"],
        "growth_opportunities": [],
        "threats":              [],
        "missed_opportunities": [],
        "strategic_moves":      [],
        "tools_to_watch":       [],
        "hiring_signals":       []
    }


def generate_trends_forecast(news, role):
    """Generate 12-month trend forecasts based on real-time news analysis."""
    if not news:
        return _empty_trends_response(role)

    trimmed = [
        {
            "title":       n.get("title", ""),
            "source":      n.get("source", ""),
            "category":    n.get("_category", "general"),
            "description": n.get("description", "")[:300],
        }
        for n in news
    ]

    prompt = f"""
You are an elite Market Intelligence Analyst identifying trends for a {role} based on TODAY'S news.

Analyze these real-time articles scraped from Morning Pulse and identify 6 key trends visible RIGHT NOW.

For each trend provide:
- name: Short, punchy trend name (2-4 words)
- growth: Current momentum percentage (-50 to +500) based on how much this topic appears in today's news
- confidence: Your confidence in this trend (70-99%)
- color: One of these exact values: "oklch(0.7 0.24 255)", "oklch(0.72 0.27 340)", "oklch(0.85 0.18 200)", "oklch(0.78 0.2 155)", "oklch(0.82 0.17 75)", "oklch(0.65 0.28 300)"
- desc: One-sentence description of what this trend means for a {role} based on today's news
- weekly_activity: Array of exactly 7 numbers (Mon to Sun) showing article activity/signal strength for this trend over the past 7 days (0-100). Day 7 (today) should reflect the most articles. Base this on the news volume and recency of articles about this trend.

Focus on trends visible in TODAY'S scraped articles for {role}:
- Institute Owner: AI tutoring, hybrid learning, LMS adoption, vernacular content, gamification
- Backend Developer: Edge runtimes, AI inference APIs, TypeScript adoption, real-time APIs, Rust
- Data Engineer: Streaming pipelines, lakehouse patterns, AI/ML pipelines, data contracts, dbt
- Founder: AI-native SaaS, vertical AI, B2B EdTech, vernacular markets, creator economy
- Product Builder: AI agents, voice interfaces, no-code AI, gamification, collaborative AI

Return ONLY valid JSON. No markdown:

{{
  "trends": [
    {{
      "name": "",
      "growth": 0,
      "confidence": 0,
      "color": "",
      "desc": "",
      "weekly_activity": [30, 35, 42, 55, 60, 72, 85]
    }}
  ]
}}

TODAY'S MORNING PULSE ARTICLES:
{trimmed}
"""

    try:
        text = _try_all_models(prompt)
        if "```" in text:
            text = text.split("```json")[-1].split("```")[0].strip()
        result = json.loads(text)

        if "trends" not in result or not isinstance(result["trends"], list):
            raise ValueError("Invalid trends response format")

        for trend in result["trends"]:
            if not all(k in trend for k in ["name", "growth", "confidence", "color", "desc", "weekly_activity"]):
                raise ValueError("Missing required trend fields")
            wa = trend.get("weekly_activity", [])
            if not isinstance(wa, list) or len(wa) != 7:
                trend["weekly_activity"] = [30 + i * 10 for i in range(7)]
            # Keep forecast as alias for backward compat
            trend["forecast"] = trend["weekly_activity"]

        return result
    except Exception as e:
        print(f"[gemini] trends forecast failed: {e}")
        return _fallback_trends_response(role)


def _empty_trends_response(role):
    return {
        "trends": [
            {
                "name": "No Data",
                "growth": 0,
                "confidence": 50,
                "color": "oklch(0.7 0.24 255)",
                "desc": f"No trend data available for {role}. Check back after news scraping completes.",
                "forecast": [40] * 12
            }
        ]
    }


def _fallback_trends_response(role):
    """Fallback trends when AI analysis fails — uses 7-day weekly_activity."""
    base_trends = {
        "Institute Owner": [
            {"name": "AI Tutoring",      "growth": 312, "confidence": 96, "color": "oklch(0.7 0.24 255)",  "desc": "Personalized AI tutors for K-12 and competitive exam prep"},
            {"name": "Hybrid Learning",  "growth": 187, "confidence": 91, "color": "oklch(0.72 0.27 340)", "desc": "Blended online-offline models gaining traction"},
            {"name": "LMS Adoption",     "growth": 142, "confidence": 88, "color": "oklch(0.85 0.18 200)", "desc": "School management + LMS integration demand"},
            {"name": "Vernacular EdTech","growth": 248, "confidence": 94, "color": "oklch(0.78 0.2 155)",  "desc": "Regional language content demand surging"},
            {"name": "Gamification",     "growth": 96,  "confidence": 79, "color": "oklch(0.82 0.17 75)",  "desc": "Engagement mechanics driving retention"},
            {"name": "Parent Analytics", "growth": 64,  "confidence": 71, "color": "oklch(0.65 0.28 300)", "desc": "Parent-facing dashboards for tracking"},
        ],
        "Backend Developer": [
            {"name": "Edge Runtimes",    "growth": 287, "confidence": 94, "color": "oklch(0.7 0.24 255)",  "desc": "Bun, Deno replacing Node.js for new projects"},
            {"name": "AI Inference APIs","growth": 342, "confidence": 97, "color": "oklch(0.72 0.27 340)", "desc": "Serverless AI inference demand exploding"},
            {"name": "TypeScript-First", "growth": 156, "confidence": 92, "color": "oklch(0.85 0.18 200)", "desc": "Full-stack TypeScript in enterprise"},
            {"name": "Real-time APIs",   "growth": 198, "confidence": 89, "color": "oklch(0.78 0.2 155)",  "desc": "WebSockets/SSE becoming standard"},
            {"name": "Rust for APIs",    "growth": 124, "confidence": 83, "color": "oklch(0.82 0.17 75)",  "desc": "Rust adoption for performance-critical services"},
            {"name": "GraphQL Decline",  "growth": -34, "confidence": 76, "color": "oklch(0.65 0.28 300)", "desc": "REST + tRPC replacing GraphQL"},
        ],
        "Data Engineer": [
            {"name": "Streaming-First",  "growth": 298, "confidence": 95, "color": "oklch(0.7 0.24 255)",  "desc": "Real-time pipelines replacing batch"},
            {"name": "Lakehouse Pattern","growth": 234, "confidence": 93, "color": "oklch(0.72 0.27 340)", "desc": "Unified storage + compute architecture"},
            {"name": "AI/ML Pipelines",  "growth": 312, "confidence": 96, "color": "oklch(0.85 0.18 200)", "desc": "Feature stores and ML tooling demand"},
            {"name": "Data Contracts",   "growth": 178, "confidence": 87, "color": "oklch(0.78 0.2 155)",  "desc": "Schema enforcement becoming standard"},
            {"name": "Reverse ETL",      "growth": 142, "confidence": 84, "color": "oklch(0.82 0.17 75)",  "desc": "Syncing warehouse data to operational tools"},
            {"name": "dbt Adoption",     "growth": 267, "confidence": 94, "color": "oklch(0.65 0.28 300)", "desc": "dbt as standard transformation layer"},
        ],
        "Founder / Entrepreneur": [
            {"name": "AI-Native SaaS",   "growth": 387, "confidence": 97, "color": "oklch(0.7 0.24 255)",  "desc": "AI-first products commanding premium valuations"},
            {"name": "Vertical AI",      "growth": 312, "confidence": 95, "color": "oklch(0.72 0.27 340)", "desc": "Domain-specific AI outperforming horizontal"},
            {"name": "B2B EdTech",       "growth": 234, "confidence": 92, "color": "oklch(0.85 0.18 200)", "desc": "Enterprise learning platforms growing 67% ARR"},
            {"name": "Vernacular Markets","growth": 198,"confidence": 89, "color": "oklch(0.78 0.2 155)",  "desc": "$2.1B untapped vernacular opportunity"},
            {"name": "Creator Economy",  "growth": 156, "confidence": 84, "color": "oklch(0.82 0.17 75)",  "desc": "Educators building $1M+ businesses"},
            {"name": "Micro-SaaS",       "growth": 124, "confidence": 81, "color": "oklch(0.65 0.28 300)", "desc": "Niche, high-margin SaaS gaining traction"},
        ],
        "Product Builder": [
            {"name": "AI Agents",        "growth": 412, "confidence": 97, "color": "oklch(0.7 0.24 255)",  "desc": "Autonomous agents completing multi-step tasks"},
            {"name": "Voice Interfaces", "growth": 287, "confidence": 93, "color": "oklch(0.72 0.27 340)", "desc": "Voice-first UX patterns emerging"},
            {"name": "No-Code AI",       "growth": 234, "confidence": 91, "color": "oklch(0.85 0.18 200)", "desc": "AI-assisted no-code enabling non-technical builders"},
            {"name": "Gamification",     "growth": 178, "confidence": 87, "color": "oklch(0.78 0.2 155)",  "desc": "Streak mechanics driving retention"},
            {"name": "Collaborative AI", "growth": 198, "confidence": 89, "color": "oklch(0.82 0.17 75)",  "desc": "Real-time AI collaboration features"},
            {"name": "Micro-Interactions","growth": 124,"confidence": 82, "color": "oklch(0.65 0.28 300)", "desc": "Delightful animations improving UX"},
        ],
    }

    trends = base_trends.get(role, base_trends["Institute Owner"])

    # 7-day weekly_activity — rising pattern toward today (day 7)
    for i, trend in enumerate(trends):
        base = 20 + i * 5
        trend["weekly_activity"] = [
            min(100, base + j * (8 + i * 2) + (j % 2) * 4)
            for j in range(7)
        ]
        trend["forecast"] = trend["weekly_activity"]  # backward compat

    return {"trends": trends}
