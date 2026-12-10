"""Explainable headline and summary classification for authorized news."""

import re
from html import unescape
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

POSITIVE = {
    "beats expectations",
    "raises guidance",
    "record profit",
    "profit rises",
    "profit jumps",
    "wins order",
    "order win",
    "credit upgrade",
    "revenue growth",
    "beats estimates",
}
NEGATIVE = {
    "misses expectations",
    "cuts guidance",
    "profit falls",
    "profit drops",
    "net loss",
    "credit downgrade",
    "regulatory fine",
    "fraud investigation",
    "misses estimates",
    "profit declines",
}
CATEGORIES = {
    "RBI": ("reserve bank of india", "rbi", "repo rate", "monetary policy committee"),
    "Earnings": (
        "quarterly results",
        "earnings",
        "net profit",
        "q1 results",
        "q2 results",
        "q3 results",
        "q4 results",
    ),
    "Corporate actions": ("buyback", "stock split", "dividend", "bonus issue", "rights issue"),
    "Exchange announcements": (
        "exchange filing",
        "exchange announcement",
        "stock exchange filing",
        "board meeting",
    ),
    "Economy": ("inflation", "gdp", "economic growth", "fiscal deficit", "manufacturing pmi"),
    "Global markets": ("wall street", "global markets", "nasdaq", "us fed", "federal reserve", "asian markets"),
}
RELEVANCE = {
    "RBI": "Policy rates and liquidity can affect financing costs and rate-sensitive sectors.",
    "Earnings": "Reported results can change expectations for margins, cash flow and valuation.",
    "Corporate actions": "Check effective dates and price adjustments before comparing historical returns.",
    "Exchange announcements": "Check the original filing for timing, scope and conditions.",
    "Economy": "Macro releases can affect demand, financing costs and market volatility.",
    "Global markets": "External moves can affect risk appetite, currencies and overnight gaps.",
    "Company news": "Check how the reported event affects the named company and its sector.",
}


def clean(value, limit):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", str(value or ""))).split())[:limit]


def evidence(headline, summary, *, company=False):
    text = clean(f"{headline} {summary}", 3000).casefold()

    def found(terms):
        return sorted(term for term in terms if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text))

    positive, negative = found(POSITIVE), found(NEGATIVE)
    topic = next(
        (category for category, terms in CATEGORIES.items() if found(terms)),
        "Company news" if company else "Market news",
    )
    sentiment = (
        "Mixed"
        if positive and negative
        else "Positive"
        if positive
        else "Negative"
        if negative
        else "Neutral"
        if summary and topic != "Market news"
        else "Insufficient evidence"
    )
    return {
        "category": topic,
        "sentiment": sentiment,
        "evidence": [*positive, *negative],
        "relevance": RELEVANCE.get(
            topic, "Check the original report and compare it with observed prices and volumes."
        ),
    }


def unique_articles(articles):
    groups = {}
    identities = {}
    for item in sorted(articles, key=lambda article: article["as_of"], reverse=True):
        url = urlsplit(item["url"])
        query = urlencode(
            sorted(
                (key, value)
                for key, value in parse_qsl(url.query)
                if not key.casefold().startswith("utm_") and key not in {"fbclid", "gclid"}
            )
        )
        canonical = urlunsplit(("https", url.hostname, url.path.rstrip("/"), query, ""))
        folded = re.sub(r"[^\w]+", " ", item["title"].casefold()).strip()
        key = identities.get(canonical) or identities.get(folded) or canonical
        identities[canonical] = identities[folded] = key
        if key not in groups:
            groups[key] = {**item, "companies": set(item["companies"]), "sectors": set(item["sectors"])}
        else:
            groups[key]["companies"].update(item["companies"])
            groups[key]["sectors"].update(item["sectors"])
    return [
        {**item, "companies": sorted(item["companies"]), "sectors": sorted(item["sectors"])}
        for item in groups.values()
    ]
