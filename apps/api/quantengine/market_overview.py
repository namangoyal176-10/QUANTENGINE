"""Acquire quote and event snapshots for the owner's market overview."""

from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx

from engines import live_market, upstox
from engines.news_intelligence import clean, evidence, unique_articles


def collect_quotes(items, cached):
    keys = {row["instrument_key"]: symbol for symbol, row in items.items()}
    quotes = {}
    failures = 0
    batch = sorted(keys)
    for index in range(0, len(batch), 100):
        try:
            quotes.update({keys[key]: row for key, row in upstox.full_quotes(batch[index : index + 100]).items()})
        except (LookupError, TypeError):
            failures += 1
    result = {symbol: row for symbol, row in cached.items() if symbol in items}
    for symbol, row in quotes.items():
        previous = result.get(symbol, {})
        spark = previous.get("sparkline") or []
        day = datetime.fromisoformat(row["as_of"]).astimezone(upstox.EXCHANGE_TZ).date().isoformat()
        if symbol in live_market.MAJOR_INDICES:
            try:
                spark = upstox.sparkline(items[symbol]["instrument_key"], day)
            except (LookupError, KeyError, TypeError, ValueError, OSError):
                if not spark or spark[0]["as_of"][:10] != day:
                    spark = []
        if not previous or row["as_of"] >= previous["as_of"]:
            result[symbol] = {**row, "sparkline": spark}
    return {"quotes": result, "successful": bool(quotes), "failed_batches": failures}


def collect_news(items, research_symbols):
    by_key = {
        items[symbol]["instrument_key"]: symbol
        for symbol in research_symbols
        if symbol in items and items[symbol]["kind"] == "equity"
    }
    batch = list(by_key)[:30]
    if not batch:
        return []
    articles = []
    for key, stories in upstox.news_batch(batch).items():
        symbol = by_key[key]
        sector = items[symbol]["sector"]
        for story in stories:
            articles.append(
                {
                    **story,
                    **evidence(story["title"], story["summary"], company=True),
                    "companies": [symbol],
                    "sectors": [sector] if sector != "Unclassified" else [],
                }
            )
    try:
        # Keep space for the official policy feed even when company coverage is busy.
        rbi = rbi_releases()
    except (httpx.HTTPError, ElementTree.ParseError, ValueError):
        rbi = []
    return unique_articles([*rbi, *unique_articles(articles)[:65]])[:80]


def upcoming_events(items, research_symbols, today):
    end = today + timedelta(days=45)
    events = []
    for holiday in upstox.market_holidays():
        if str(today) <= holiday["date"] <= str(end):
            events.append(
                {
                    "date": holiday["date"],
                    "name": holiday["description"],
                    "kind": "Exchange calendar",
                    "source": "Upstox exchange calendar",
                    "symbol": None,
                }
            )
    for symbol in research_symbols[:12]:
        if items[symbol]["kind"] != "equity":
            continue
        try:
            entries = upstox.corporate_actions(items[symbol]["instrument_key"])
        except (LookupError, TypeError):
            continue
        for event in entries:
            for pattern in ("%d %b %Y", "%Y-%m-%d"):
                try:
                    date = datetime.strptime(event["date"], pattern).date()
                    break
                except ValueError:
                    date = None
            if date is not None and today <= date <= end:
                events.append(
                    {
                        "date": str(date),
                        "name": event["name"],
                        "kind": "Corporate action",
                        "source": "Upstox corporate actions",
                        "symbol": symbol,
                    }
                )
    return sorted(events, key=lambda item: item["date"])[:40]


RBI_RSS = "https://www.rbi.org.in/pressreleases_rss.xml"


def parse_rbi_releases(content, now):
    if len(content) > 250_000 or b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
        raise ValueError("Invalid RBI RSS document")
    root = ElementTree.fromstring(content)
    articles = []
    for item in root.findall("./channel/item"):
        try:
            title = clean(item.findtext("title"), 300)
            url = item.findtext("link", "")
            parts = urlsplit(url)
            published = parsedate_to_datetime(item.findtext("pubDate", ""))
            # The RBI feed publishes local India times without a zone in some records.
            if published.tzinfo is None:
                published = published.replace(tzinfo=upstox.EXCHANGE_TZ)
            if (
                not title
                or parts.scheme not in ("https", "http")
                or parts.netloc.lower() not in {"rbi.org.in", "www.rbi.org.in"}
            ):
                continue
            url = parts._replace(scheme="https").geturl()
            if not now - timedelta(days=7) <= published <= now:
                continue
            article = {
                "title": title,
                "url": url,
                "as_of": published.astimezone(UTC).isoformat(),
                "publisher": "Reserve Bank of India",
                "source": "RBI press releases",
                "companies": [],
                "sectors": [],
                "summary": "",
            }
            articles.append(
                {
                    **article,
                    **evidence(title, ""),
                    "category": "RBI",
                    "relevance": "Check the official notice for the effective date and institutions covered.",
                }
            )
        except (ValueError, TypeError, OverflowError):
            continue
    return articles


def rbi_releases():
    with httpx.stream("GET", RBI_RSS, timeout=6.0) as reply:
        reply.raise_for_status()
        content = bytearray()
        for part in reply.iter_bytes():
            content.extend(part)
            if len(content) > 250_000:
                raise ValueError("RBI RSS feed exceeds the download limit")
    return parse_rbi_releases(bytes(content), datetime.now(UTC))
