"""
scraper.py — Morning Pulse AI
Scrapes last 48h high-value articles for role-based intelligence.
Sources: LinkedIn (via Google News), Google News RSS, Guardian API, NewsData.io,
         Hacker News, Reddit JSON API, Priority EdTech RSS feeds
"""
import feedparser
import requests
import email.utils
import re
import time
from datetime import datetime, timezone, timedelta
from urllib.parse import quote_plus
from concurrent.futures import ThreadPoolExecutor, as_completed
import json

# ── API Keys ──────────────────────────────────────────────────────────────────
GUARDIAN_KEY = "03dd05e6-f19d-4e4f-b2c4-fe5aad59a2c0"
NEWSDATA_KEY = "pub_4c3e2fad522f4c6bac43b1cdb1ec12ee"

FRESH_WINDOW_HRS  = 48
TREND_WINDOW_DAYS = 14

# Shared headers — prevents 403/429 from sites that block default agents
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
    "DNT": "1",
    "Connection": "keep-alive",
}

# ── Query sets ────────────────────────────────────────────────────────────────
COMPETITOR_QUERIES = [
    "edtech product launch 2026",
    "LMS new feature release",
    "edtech funding round 2026",
    "edtech acquisition 2026",
    "school management software launch",
    "classroom platform update",
    "edtech startup funding India",
    "online learning platform expansion",
    "Byju's Unacademy Coursera upGrad news",
    "Google Classroom Canvas Blackboard update",
    "Khan Academy Duolingo Chegg launch",
    "PhysicsWallah Vedantu news",
    "edtech LinkedIn posts",
    "education technology LinkedIn",
    "learning platform LinkedIn announcement",
]

PAIN_POINT_QUERIES = [
    "teachers grading workload problem",
    "classroom management software issues",
    "school attendance tracking problems",
    "parent communication school app",
    "student engagement online learning",
    "school data privacy breach",
    "LMS integration problems teachers",
    "teacher burnout technology",
    "school admin inefficiency software",
    "edtech usability complaints",
    "teacher LinkedIn challenges",
    "school admin LinkedIn problems",
]

TECH_TREND_QUERIES = [
    "AI tutor education 2026",
    "AI grading automation school",
    "AI lesson planning teachers",
    "personalized learning platform AI",
    "school analytics dashboard",
    "generative AI classroom",
    "adaptive testing edtech",
    "AI proctoring online exam",
    "edtech AI innovation 2026",
    "machine learning student outcomes",
    "AI education LinkedIn",
    "edtech innovation LinkedIn posts",
]

# ── Reddit subreddits — JSON API (no auth needed for public subs) ─────────────
REDDIT_SUBREDDITS = [
    ("edtech",      "competitor",  ["launch", "funding", "AI", "platform", "tool", "new", "update", "feature"]),
    ("Teachers",    "pain_point",  ["grading", "workload", "classroom", "management", "burnout", "software", "app", "tool"]),
    ("education",   "pain_point",  ["problem", "issue", "frustration", "help", "need", "broken", "bad"]),
    ("k12",         "tech_trend",  ["AI", "technology", "digital", "learning", "tool", "platform"]),
    ("teachertech", "tech_trend",  ["app", "tool", "AI", "software", "classroom", "digital"]),
]

# Hacker News queries
HN_QUERIES = [
    "edtech", "education technology", "AI tutor",
    "learning management system", "school software",
]

# Priority EdTech RSS feeds
PRIORITY_RSS = [
    ("https://techcrunch.com/tag/education/feed/",         "TechCrunch"),
    ("https://venturebeat.com/category/ai/feed/",          "VentureBeat"),
    ("https://www.edsurge.com/news.rss",                   "EdSurge"),
    ("https://thejournal.com/rss-feeds/all-articles.aspx", "THE Journal"),
    ("https://www.eschoolnews.com/feed/",                  "eSchool News"),
    ("https://www.edweek.org/rss/news.xml",                "Education Week"),
]

# LinkedIn queries via Google News
LINKEDIN_GNEWS_QUERIES = [
    "linkedin edtech hiring announcement 2026",
    "linkedin education technology CEO post",
    "linkedin edtech startup funding announcement",
    "linkedin school management software launch",
    "linkedin AI education product update",
    "linkedin edtech partnership deal",
    "linkedin online learning platform growth",
    "linkedin teacher tools announcement",
    "linkedin LMS platform new feature",
    "linkedin edtech thought leadership 2026",
]

# ── Date helpers ──────────────────────────────────────────────────────────────
def _parse_rss_date(entry) -> "datetime | None":
    for field in ("published", "updated"):
        raw = entry.get(field, "")
        if not raw:
            continue
        try:
            return email.utils.parsedate_to_datetime(raw).astimezone(timezone.utc)
        except Exception:
            pass
    return None


def _parse_iso_date(raw: str) -> "datetime | None":
    if not raw:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw[:len(fmt)], fmt)
            return dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
    try:
        return datetime.strptime(raw[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _parse_unix(ts) -> "datetime | None":
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc)
    except Exception:
        return None


def _fmt(dt: "datetime | None") -> str:
    return dt.strftime("%b %d, %Y") if dt else ""


def _age_hrs(dt: "datetime | None") -> float:
    if dt is None:
        return 999.0
    return max((datetime.now(timezone.utc) - dt).total_seconds() / 3600, 0)


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text).strip()


def _clean_google_link(url: str) -> str:
    """Extract real URL from Google News redirect."""
    try:
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        if "url" in qs:
            return qs["url"][0]
    except Exception:
        pass
    return url


def _make_item(title, link, source, description, dt, category="general") -> dict:
    clean_link = _clean_google_link(link) if "google.com/url" in link else link
    return {
        "title":          title.strip(),
        "link":           clean_link,
        "source":         source,
        "description":    _strip_html((description or ""))[:600],
        "published_date": _fmt(dt),
        "_dt":            dt,
        "_age_hrs":       _age_hrs(dt),
        "_category":      category,
    }


# ── Noise filter ──────────────────────────────────────────────────────────────
NOISE_PATTERNS = [
    "horoscope", "celebrity gossip", "sports score", "weather forecast",
    "stock price", "crypto price", "recipe", "fashion week",
    "box office", " nfl ", " nba ", " fifa ", "cricket score",
    "movie review", "tv show", "album review",
]

def _is_noise(title: str) -> bool:
    t = title.lower()
    return any(p in t for p in NOISE_PATTERNS)


# ── Source fetchers ───────────────────────────────────────────────────────────

def _fetch_google_news(queries: list, category: str, per_query: int = 5) -> list:
    items, seen = [], set()
    for q in queries:
        url = (
            f"https://news.google.com/rss/search"
            f"?q={quote_plus(q)}&hl=en-US&gl=US&ceid=US:en"
        )
        try:
            feed = feedparser.parse(url, request_headers={"User-Agent": HEADERS["User-Agent"]})
            for e in feed.entries[:per_query]:
                title = e.get("title", "").strip()
                if not title or title in seen:
                    continue
                seen.add(title)
                dt   = _parse_rss_date(e)
                link = e.get("link", "")
                items.append(_make_item(title, link, "Google News", "", dt, category))
        except Exception as ex:
            print(f"[google_news] {q}: {ex}")
    return items


def _fetch_reddit_json(per_sub: int = 10) -> list:
    """
    Use Reddit's public JSON API — no OAuth needed for public subreddits.
    Much more reliable than RSS which gets blocked.
    """
    items, seen = [], set()

    for sub, category, keywords in REDDIT_SUBREDDITS:
        for sort in ("new", "hot"):
            url = f"https://www.reddit.com/r/{sub}/{sort}.json?limit={per_sub}"
            try:
                r = requests.get(url, headers=HEADERS, timeout=15)
                if r.status_code == 429:
                    print(f"[reddit] r/{sub} rate limited, waiting 2s...")
                    time.sleep(2)
                    continue
                if r.status_code != 200:
                    print(f"[reddit] r/{sub} HTTP {r.status_code}")
                    continue

                data  = r.json()
                posts = data.get("data", {}).get("children", [])
                if not posts:
                    print(f"[reddit] r/{sub}/{sort} returned no posts")
                    continue

                added = 0
                for post in posts:
                    d     = post.get("data", {})
                    title = (d.get("title") or "").strip()
                    if not title or title in seen:
                        continue

                    # Keyword relevance filter
                    selftext = (d.get("selftext") or "")[:400]
                    combined = f"{title.lower()} {selftext.lower()}"
                    if not any(kw.lower() in combined for kw in keywords):
                        continue

                    seen.add(title)
                    dt        = _parse_unix(d.get("created_utc", 0))
                    permalink = d.get("permalink", "")
                    link      = f"https://www.reddit.com{permalink}" if permalink else d.get("url", "")
                    desc      = selftext if selftext and selftext != "[removed]" else ""
                    if not desc and d.get("url", "").startswith("http"):
                        desc = f"Link post: {d.get('url', '')}"

                    item = _make_item(title, link, f"Reddit r/{sub}", desc, dt, category)
                    item["_reddit_score"]    = d.get("score", 0)
                    item["_reddit_comments"] = d.get("num_comments", 0)
                    items.append(item)
                    added += 1

                print(f"[reddit] r/{sub}/{sort}: +{added} posts")
                break  # success — move to next subreddit

            except requests.exceptions.Timeout:
                print(f"[reddit] r/{sub} timeout, skipping")
                continue
            except Exception as ex:
                print(f"[reddit] r/{sub}/{sort}: {ex}")
                continue

    print(f"[reddit] Total fetched: {len(items)} posts")
    return items


def _fetch_reddit_search(query: str, subreddit: str, category: str, limit: int = 5) -> list:
    """Search Reddit for specific queries."""
    items, seen = [], set()
    url = f"https://www.reddit.com/r/{subreddit}/search.json"
    try:
        r = requests.get(
            url,
            params={"q": query, "sort": "new", "limit": limit,
                    "restrict_sr": "true", "t": "month"},
            headers=HEADERS,
            timeout=10,
        )
        if r.status_code != 200:
            return items
        posts = r.json().get("data", {}).get("children", [])
        for post in posts:
            d     = post.get("data", {})
            title = (d.get("title") or "").strip()
            if not title or title in seen:
                continue
            seen.add(title)
            dt        = _parse_unix(d.get("created_utc", 0))
            permalink = d.get("permalink", "")
            link      = f"https://www.reddit.com{permalink}" if permalink else ""
            desc      = (d.get("selftext") or "")[:400]
            items.append(_make_item(title, link, f"Reddit r/{subreddit}", desc, dt, category))
    except Exception as ex:
        print(f"[reddit_search] {subreddit}/{query}: {ex}")
    return items


def _fetch_hacker_news(per_query: int = 5) -> list:
    items, seen = [], set()
    cutoff    = datetime.now(timezone.utc) - timedelta(days=TREND_WINDOW_DAYS)
    cutoff_ts = int(cutoff.timestamp())
    for q in HN_QUERIES:
        try:
            r = requests.get(
                "https://hn.algolia.com/api/v1/search_by_date",
                params={
                    "query": q,
                    "tags": "story",
                    "numericFilters": f"created_at_i>{cutoff_ts}",
                    "hitsPerPage": per_query,
                },
                headers=HEADERS,
                timeout=10,
            )
            if r.status_code != 200:
                continue
            for hit in r.json().get("hits", []):
                title = (hit.get("title") or "").strip()
                if not title or title in seen:
                    continue
                seen.add(title)
                dt   = _parse_unix(hit.get("created_at_i", 0))
                link = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}"
                items.append(_make_item(title, link, "Hacker News", "", dt, "tech_trend"))
        except Exception as ex:
            print(f"[hn] {q}: {ex}")
    return items


def _fetch_priority_rss(per_feed: int = 8) -> list:
    items, seen = [], set()
    for url, source_name in PRIORITY_RSS:
        try:
            feed = feedparser.parse(url, request_headers={"User-Agent": HEADERS["User-Agent"]})
            for e in feed.entries[:per_feed]:
                title = e.get("title", "").strip()
                if not title or title in seen:
                    continue
                seen.add(title)
                dt   = _parse_rss_date(e)
                desc = _strip_html(e.get("summary", "") or e.get("description", ""))[:400]
                link = e.get("link", "")
                items.append(_make_item(title, link, source_name, desc, dt, "tech_trend"))
        except Exception as ex:
            print(f"[priority_rss] {source_name}: {ex}")
    return items


def _fetch_guardian(queries: list, category: str, per_query: int = 4) -> list:
    items, seen = [], set()
    from_date = (datetime.now(timezone.utc) - timedelta(days=TREND_WINDOW_DAYS)).strftime("%Y-%m-%d")
    for q in queries[:8]:
        try:
            r = requests.get(
                "https://content.guardianapis.com/search",
                params={
                    "q": q,
                    "api-key": GUARDIAN_KEY,
                    "page-size": per_query,
                    "show-fields": "headline,trailText,bodyText",
                    "order-by": "newest",
                    "from-date": from_date,
                },
                timeout=10,
            )
            if r.status_code != 200:
                continue
            for art in r.json().get("response", {}).get("results", []):
                title = art.get("webTitle", "").strip()
                if not title or title in seen:
                    continue
                seen.add(title)
                dt     = _parse_iso_date(art.get("webPublicationDate", ""))
                fields = art.get("fields", {})
                desc   = fields.get("trailText") or fields.get("bodyText", "")[:400] or ""
                items.append(_make_item(title, art.get("webUrl", ""), "The Guardian", desc, dt, category))
        except Exception as ex:
            print(f"[guardian] {q}: {ex}")
    return items


def _fetch_newsdata(queries: list, category: str, per_query: int = 4) -> list:
    items, seen = [], set()
    for q in queries[:5]:
        try:
            r = requests.get(
                "https://newsdata.io/api/1/news",
                params={"apikey": NEWSDATA_KEY, "q": q, "language": "en", "size": per_query},
                timeout=8,
            )
            if r.status_code != 200:
                continue
            for art in r.json().get("results", []):
                title = (art.get("title") or "").strip()
                if not title or title in seen:
                    continue
                seen.add(title)
                dt   = _parse_iso_date(art.get("pubDate", ""))
                desc = (art.get("description") or "")[:500]
                items.append(_make_item(
                    title, art.get("link", ""),
                    art.get("source_name", "NewsData"),
                    desc, dt, category
                ))
        except Exception as ex:
            print(f"[newsdata] {q}: {ex}")
    return items


def _resolve_google_news_url(gnews_url: str, timeout: int = 5) -> str:
    """Follow Google News redirect to get the real article URL."""
    try:
        resp = requests.get(
            gnews_url, timeout=timeout, allow_redirects=True,
            headers={"User-Agent": HEADERS["User-Agent"]},
        )
        final_url = resp.url
        if "google.com" in final_url:
            match = re.search(r'href="(https?://(?!.*google\.com)[^"]+)"', resp.text)
            if match:
                return match.group(1)
        return final_url
    except Exception:
        return gnews_url


def _fetch_linkedin_via_google(per_query: int = 4) -> list:
    """
    Fetch LinkedIn posts indexed by Google News.
    Resolves Google redirect URLs to get actual linkedin.com links.
    Guarantees at least 1 direct LinkedIn link via fallback.
    """
    items, seen = [], set()

    for q in LINKEDIN_GNEWS_QUERIES:
        url = (
            f"https://news.google.com/rss/search"
            f"?q={quote_plus(q)}&hl=en-US&gl=US&ceid=US:en"
        )
        try:
            feed = feedparser.parse(url, request_headers={"User-Agent": HEADERS["User-Agent"]})
            for e in feed.entries[:per_query]:
                title    = e.get("title", "").strip()
                raw_link = e.get("link", "")
                if not title or title in seen:
                    continue
                seen.add(title)
                dt   = _parse_rss_date(e)
                desc = e.get("summary", "")[:300]

                # Resolve Google redirect → real URL
                real_link = _resolve_google_news_url(raw_link)
                source    = "LinkedIn" if "linkedin.com" in real_link else "Google News (LinkedIn)"
                category  = "competitor" if any(
                    k in q for k in ["launch", "funding", "CEO", "partnership", "deal", "announcement"]
                ) else "tech_trend"

                items.append(_make_item(title, real_link, source, desc, dt, category))
        except Exception as ex:
            print(f"[linkedin_gnews] {q}: {ex}")

    # Guaranteed fallback — always at least 1 direct LinkedIn link
    has_direct = any("linkedin.com" in i.get("link", "") for i in items)
    if not has_direct:
        items.insert(0, _make_item(
            title="EdTech Professionals on LinkedIn — Latest Announcements & Insights",
            link="https://www.linkedin.com/search/results/content/?keywords=edtech%20education%20technology%20launch&sortBy=date_posted",
            source="LinkedIn",
            description="Latest EdTech posts, product launches, and hiring announcements from education technology professionals on LinkedIn.",
            dt=datetime.now(timezone.utc),
            category="tech_trend",
        ))
        print("[linkedin] No direct links resolved — injected fallback search URL")

    linkedin_direct = sum(1 for i in items if "linkedin.com" in i.get("link", ""))
    print(f"[linkedin] Fetched {len(items)} items | {linkedin_direct} direct LinkedIn links")
    return items


# ── Main entry point ──────────────────────────────────────────────────────────

def scrape_news(role: str = "Institute Owner") -> list:
    print(f"\n[scraper] ═══ Starting parallel scrape for: {role} ═══")

    # Define all tasks with priority labels
    tasks = {
        # PRIORITY 1 — Google News (main source)
        "gnews_competitor": lambda: _fetch_google_news(COMPETITOR_QUERIES[:10], "competitor", per_query=6),
        "gnews_pain":       lambda: _fetch_google_news(PAIN_POINT_QUERIES[:8],  "pain_point", per_query=5),
        "gnews_tech":       lambda: _fetch_google_news(TECH_TREND_QUERIES[:10], "tech_trend", per_query=6),

        # PRIORITY 2 — Guardian (high-quality journalism)
        "guardian_comp":    lambda: _fetch_guardian(COMPETITOR_QUERIES[:6], "competitor", per_query=4),
        "guardian_tech":    lambda: _fetch_guardian(TECH_TREND_QUERIES[:6], "tech_trend", per_query=4),

        # PRIORITY 3 — NewsData.io
        "newsdata_comp":    lambda: _fetch_newsdata(COMPETITOR_QUERIES[:5], "competitor", per_query=4),
        "newsdata_tech":    lambda: _fetch_newsdata(TECH_TREND_QUERIES[:5], "tech_trend", per_query=4),

        # COMMUNITY — Reddit JSON API (real user signals)
        "reddit_json":      lambda: _fetch_reddit_json(per_sub=12),
        "reddit_grading":   lambda: _fetch_reddit_search("grading software problem", "Teachers", "pain_point", 5),
        "reddit_lms":       lambda: _fetch_reddit_search("LMS issues", "Teachers", "pain_point", 5),
        "reddit_ai":        lambda: _fetch_reddit_search("AI tools classroom", "edtech", "tech_trend", 5),
        "reddit_edtech":    lambda: _fetch_reddit_search("new edtech tool", "edtech", "competitor", 5),

        # PROFESSIONAL — LinkedIn via Google News
        "linkedin":         lambda: _fetch_linkedin_via_google(per_query=4),

        # TECH COMMUNITY — Hacker News
        "hacker_news":      lambda: _fetch_hacker_news(per_query=5),

        # EDITORIAL — Priority RSS feeds
        "priority_rss":     lambda: _fetch_priority_rss(per_feed=6),
    }

    all_items = []
    source_counts = {}

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fn): name for name, fn in tasks.items()}
        for future in as_completed(futures):
            name = futures[future]
            try:
                result = future.result()
                all_items.extend(result)
                source_counts[name] = len(result)
                print(f"[scraper] ✓ {name}: {len(result)} items")
            except Exception as e:
                print(f"[scraper] ✗ {name} failed: {e}")

    # ── Global dedup ──────────────────────────────────────────────────────────
    seen, final = set(), []
    for item in all_items:
        if not item.get("title"):
            continue
        if _is_noise(item["title"]):
            continue
        key = re.sub(r"[^a-z0-9]", "", item["title"].lower())[:70]
        if key not in seen:
            seen.add(key)
            final.append(item)

    # ── Tier tagging ──────────────────────────────────────────────────────────
    for a in final:
        age = a["_age_hrs"]
        a["_tier"] = (
            "fresh"    if age <= FRESH_WINDOW_HRS else
            "trending" if age <= TREND_WINDOW_DAYS * 24 else
            "unknown"
        )

    fresh    = [a for a in final if a["_tier"] == "fresh"]
    trending = [a for a in final if a["_tier"] == "trending"]
    unknown  = [a for a in final if a["_tier"] == "unknown"]

    # ── Source breakdown ──────────────────────────────────────────────────────
    reddit_count   = sum(1 for a in final if "Reddit"   in a.get("source", ""))
    linkedin_count = sum(1 for a in final if "LinkedIn" in a.get("source", ""))
    hn_count       = sum(1 for a in final if "Hacker"   in a.get("source", ""))
    cat_counts     = {c: sum(1 for a in final if a["_category"] == c)
                      for c in ("competitor", "pain_point", "tech_trend")}

    print(f"\n[scraper] ═══ Scrape complete ═══")
    print(f"[scraper] Total={len(final)} | Fresh={len(fresh)} | Trending={len(trending)} | Unknown={len(unknown)}")
    print(f"[scraper] Sources → Reddit:{reddit_count} | LinkedIn:{linkedin_count} | HN:{hn_count}")
    print(f"[scraper] Categories: {cat_counts}\n")

    # ── Backfill if fresh is thin ─────────────────────────────────────────────
    if len(fresh) < 8:
        result = fresh + trending[:25] + unknown[:5]
        print(f"[scraper] Fresh thin ({len(fresh)}) — backfilled. Total: {len(result)}")
    else:
        result = fresh + trending[:20]

    # ── ALWAYS inject exactly 1 Reddit + 1 LinkedIn (unconditional) ──────────
    # Fetch Reddit independently — always from r/edtech hot
    reddit_item = None
    for attempt in range(3):  # 3 attempts
        try:
            r = requests.get(
                "https://www.reddit.com/r/edtech/hot.json?limit=15",
                headers=HEADERS,
                timeout=12,
            )
            if r.status_code == 200:
                posts = r.json().get("data", {}).get("children", [])
                for post in posts:
                    d     = post.get("data", {})
                    title = (d.get("title") or "").strip()
                    if not title:
                        continue
                    dt        = _parse_unix(d.get("created_utc", 0))
                    permalink = d.get("permalink", "")
                    link      = f"https://www.reddit.com{permalink}" if permalink else "https://www.reddit.com/r/edtech"
                    desc      = (d.get("selftext") or "")[:400]
                    reddit_item = _make_item(title, link, "Reddit r/edtech", desc, dt, "tech_trend")
                    reddit_item["_tier"] = "fresh" if _age_hrs(dt) <= FRESH_WINDOW_HRS else "trending"
                    print(f"[scraper] ✓ Reddit (attempt {attempt+1}): {title[:70]}")
                    break
            if reddit_item:
                break
            time.sleep(1)
        except Exception as e:
            print(f"[scraper] Reddit attempt {attempt+1} failed: {e}")
            time.sleep(1)

    if not reddit_item:
        reddit_item = _make_item(
            title="r/edtech — Latest EdTech Discussions, Tools & Launches",
            link="https://www.reddit.com/r/edtech/new/",
            source="Reddit r/edtech",
            description="Browse the latest posts from the EdTech community on Reddit — new tools, launches, and educator discussions.",
            dt=datetime.now(timezone.utc),
            category="tech_trend",
        )
        reddit_item["_tier"] = "fresh"
        print("[scraper] ✓ Reddit hard fallback injected")

    # Fetch LinkedIn independently — always from NewsData.io with linkedin.com domain
    linkedin_item = None
    for attempt in range(3):  # 3 attempts
        try:
            r = requests.get(
                "https://newsdata.io/api/1/news",
                params={
                    "apikey": NEWSDATA_KEY,
                    "q": "edtech education technology",
                    "language": "en",
                    "size": 5,
                    "domainurl": "linkedin.com",
                },
                timeout=10,
            )
            if r.status_code == 200:
                for art in r.json().get("results", []):
                    title = (art.get("title") or "").strip()
                    link  = art.get("link", "")
                    if title and "linkedin.com" in link:
                        dt   = _parse_iso_date(art.get("pubDate", ""))
                        desc = (art.get("description") or "")[:400]
                        linkedin_item = _make_item(title, link, "LinkedIn", desc, dt, "tech_trend")
                        linkedin_item["_tier"] = "fresh" if _age_hrs(dt) <= FRESH_WINDOW_HRS else "trending"
                        print(f"[scraper] ✓ LinkedIn (attempt {attempt+1}): {title[:70]}")
                        break
            if linkedin_item:
                break
            time.sleep(1)
        except Exception as e:
            print(f"[scraper] LinkedIn attempt {attempt+1} failed: {e}")
            time.sleep(1)

    if not linkedin_item:
        linkedin_item = _make_item(
            title="EdTech on LinkedIn — Latest Posts, Launches & Announcements",
            link="https://www.linkedin.com/search/results/content/?keywords=edtech%20education%20technology&sortBy=date_posted",
            source="LinkedIn",
            description="Explore the latest EdTech posts, product launches, and professional announcements from education technology leaders on LinkedIn.",
            dt=datetime.now(timezone.utc),
            category="tech_trend",
        )
        linkedin_item["_tier"] = "fresh"
        print("[scraper] ✓ LinkedIn hard fallback injected (direct linkedin.com search URL)")

    # Strip any existing Reddit/LinkedIn from result to avoid duplicates
    result = [
        a for a in result
        if "reddit"      not in a.get("source", "").lower()
        and "linkedin"   not in a.get("source", "").lower()
        and "linkedin.com" not in a.get("link", "").lower()
    ]

    # Always prepend BOTH — position 0 = Reddit, position 1 = LinkedIn
    result = [reddit_item, linkedin_item] + result

    print(f"[scraper] ✓ FINAL: {len(result)} articles")
    print(f"[scraper] ✓ Reddit  → {reddit_item['link'][:80]}")
    print(f"[scraper] ✓ LinkedIn → {linkedin_item['link'][:80]}")
    return result
