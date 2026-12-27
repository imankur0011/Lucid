"""
Dynamic Corporate Scandal, Regulatory Enforcement & News Risk Monitor (FR-D08).
Scans PostgreSQL MarketNewsArticle disclosures and live Indian financial RSS feeds
for adverse corporate risk events (SEBI bans, fraud/forensic audits, defaults/NCLT,
auditor exits, severe downgrades), exposes structured risk flags for agent exclusion,
and triggers in-app portfolio alerts via NotificationService.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import time
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

try:
    from backend.models import (
        DataSource,
        InstrumentListing,
        MarketNewsArticle,
        NewsArticleSecurity,
        InvestorPortfolio,
        PortfolioVersion,
        PortfolioSecurityDecision,
        Security,
    )
    from backend.services.notification_service import NotificationService
except ImportError:
    from models import (
        DataSource,
        InstrumentListing,
        MarketNewsArticle,
        NewsArticleSecurity,
        InvestorPortfolio,
        PortfolioVersion,
        PortfolioSecurityDecision,
        Security,
    )
    from services.notification_service import NotificationService


LIVE_RSS_FEEDS: List[Tuple[str, str]] = [
    ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Economic Times Stocks", "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"),
    ("Moneycontrol Business", "https://www.moneycontrol.com/rss/business.xml"),
    ("Moneycontrol Market Reports", "https://www.moneycontrol.com/rss/marketreports.xml"),
    ("LiveMint Companies", "https://www.livemint.com/rss/companies"),
]

RISK_TAXONOMY: List[Tuple[str, str, float, Tuple[str, ...]]] = [
    (
        "SEBI_ENFORCEMENT",
        "CRITICAL",
        -0.85,
        ("sebi ban", "sebi order", "regulatory penalty", "insider trading", "front running", "show cause notice", "debarred"),
    ),
    (
        "FINANCIAL_FRAUD",
        "CRITICAL",
        -0.90,
        ("fraud", "forensic audit", "accounting irregularity", "misstatement", "sfio", "siphoning", "ed raid", "scandal"),
    ),
    (
        "CREDIT_DEFAULT",
        "CRITICAL",
        -0.80,
        ("loan default", "debt default", "nclt", "insolvency", "bankruptcy", "credit rating downgrade", "junk status"),
    ),
    (
        "GOVERNANCE_SHOCK",
        "HIGH",
        -0.65,
        ("auditor resign", "whistleblower", "promoter pledge", "ceo resign", "cfo resign", "qualified opinion", "regulatory probe"),
    ),
    (
        "EARNINGS_DISTRESS",
        "ELEVATED",
        -0.45,
        ("widens loss", "net loss surges", "plant shutdown", "guidance cut", "margin collapse"),
    ),
]


def classify_article_risk(headline: str, summary: str = "", sentiment_score: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """
    Classifies a news item for corporate scandal or regulatory risk.
    Returns structured risk classification if triggered, else None.
    """
    text = f"{headline} {summary}".lower()
    matched_kw = None
    matched_cat = None
    severity = None
    severity_score = sentiment_score if sentiment_score is not None else 0.0

    for category, sev, base_score, keywords in RISK_TAXONOMY:
        for kw in keywords:
            if kw in text:
                matched_cat = category
                severity = sev
                matched_kw = kw
                severity_score = min(float(severity_score), base_score)
                break
        if matched_cat:
            break

    # Also treat deeply negative stored articles (< -0.55) as governance/earnings risk flags
    if not matched_cat and sentiment_score is not None and float(sentiment_score) <= -0.55:
        matched_cat = "ADVERSE_DISCLOSURE"
        severity = "HIGH" if float(sentiment_score) <= -0.70 else "ELEVATED"
        matched_kw = "negative_sentiment_threshold"

    if not matched_cat:
        return None

    return {
        "risk_category": matched_cat,
        "severity": severity,
        "matched_signal": matched_kw,
        "sentiment_score": round(float(severity_score), 3),
        "auto_exclude_recommended": severity in ("CRITICAL", "HIGH"),
        "recommended_action": (
            "Exclude from new allocations & review existing position"
            if severity in ("CRITICAL", "HIGH")
            else "Monitor closely ahead of next quarterly filing"
        ),
    }


def _parse_entry_published_at(entry: Any) -> datetime:
    """Parses RSS entry publication time into timezone-aware UTC datetime."""
    for attr in ("published", "updated"):
        raw = getattr(entry, attr, None)
        if raw:
            try:
                dt = parsedate_to_datetime(str(raw))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc)
            except Exception:
                pass
    for attr in ("published_parsed", "updated_parsed"):
        st = getattr(entry, attr, None)
        if st:
            try:
                return datetime(*st[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    return datetime.now(timezone.utc)


def _normalize_company_phrase(name: str) -> str:
    """Lowercase a company name and strip common corporate suffixes so news text matches cleanly."""
    cleaned = re.sub(
        r"\b(limited|ltd\.?|industries|ind\.?|india|corp\.?|corporation|enterprises?|services?|company|co\.?|the)\b",
        " ",
        (name or "").lower(),
    )
    return re.sub(r"\s+", " ", cleaned).strip()


def _build_symbol_matcher(
    listings: List[InstrumentListing],
) -> Tuple[Dict[str, InstrumentListing], Dict[str, InstrumentListing]]:
    """Build uppercase ticker and normalized company-name lookup maps (names >= 6 chars) for article matching."""
    symbol_map: Dict[str, InstrumentListing] = {}
    name_map: Dict[str, InstrumentListing] = {}
    for l in listings:
        if not l.symbol:
            continue
        sym_u = l.symbol.upper()
        symbol_map[sym_u] = l
        sec_name = l.security.security_name if getattr(l, "security", None) else None
        if sec_name:
            phrase = _normalize_company_phrase(sec_name)
            if len(phrase) >= 6:
                name_map[phrase] = l
    return symbol_map, name_map


def _match_symbols_in_text(
    text: str,
    symbol_map: Dict[str, InstrumentListing],
    name_map: Optional[Dict[str, InstrumentListing]] = None,
) -> List[InstrumentListing]:
    """Matches known NSE/BSE ticker symbols and company names referenced in an article."""
    upper_text = (text or "").upper()
    lower_text = re.sub(r"\s+", " ", (text or "").lower())
    tokens = set(re.findall(r"\b[A-Z0-9&-]{2,15}\b", upper_text))
    matches: List[InstrumentListing] = []
    seen_secs = set()

    for sym, listing in symbol_map.items():
        if sym in tokens and listing.security_id not in seen_secs:
            matches.append(listing)
            seen_secs.add(listing.security_id)
            if len(matches) >= 5:
                return matches

    if name_map:
        for phrase, listing in name_map.items():
            if phrase in lower_text and listing.security_id not in seen_secs:
                matches.append(listing)
                seen_secs.add(listing.security_id)
                if len(matches) >= 5:
                    break
    return matches


def _fetch_and_ingest_live_rss_risks(
    db: Session,
    timeout_sec: float = 3.5,
) -> Tuple[int, List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Live RSS news fetcher and classifier for Indian equity risk headlines.
    Returns (ingested_count, feed_statuses, live_headlines_sample).
    """
    try:
        import feedparser
        import requests
    except ImportError:
        return 0, [{"feed_name": "RSS Client", "status": "ERROR", "error": "feedparser/requests unavailable"}], []

    data_source = db.query(DataSource).filter(DataSource.source_code == "indian_financial_rss").first()
    if not data_source:
        data_source = DataSource(
            data_source_id=uuid.uuid4(),
            source_code="indian_financial_rss",
            display_name="Indian Financial & Exchange RSS Feeds",
            source_type="news",
            is_active=True,
        )
        db.add(data_source)
        db.flush()

    from sqlalchemy.orm import joinedload

    listings = (
        db.query(InstrumentListing)
        .options(joinedload(InstrumentListing.security))
        .filter(InstrumentListing.trading_status == "active")
        .all()
    )
    symbol_map, name_map = _build_symbol_matcher(listings)

    ingested = 0
    feed_statuses: List[Dict[str, Any]] = []
    live_headlines_sample: List[Dict[str, Any]] = []
    seen_sample_headlines: set[str] = set()

    for feed_name, url in LIVE_RSS_FEEDS:
        t0 = time.monotonic()
        try:
            resp = requests.get(
                url,
                timeout=timeout_sec,
                headers={"User-Agent": "Mozilla/5.0 (compatible; LucidFiduciaryMonitor/1.0)"},
            )
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            if resp.status_code != 200 or not resp.text:
                feed_statuses.append({
                    "feed_name": feed_name,
                    "url": url,
                    "status": "ERROR",
                    "http_status": resp.status_code,
                    "articles_fetched": 0,
                    "flagged_count": 0,
                    "latency_ms": elapsed_ms,
                    "error": f"HTTP {resp.status_code}",
                })
                continue

            parsed = feedparser.parse(resp.text)
            entries = parsed.entries or []
            feed_flagged = 0
            feed_ingested = 0
            for entry in entries[:30]:
                headline = (getattr(entry, "title", "") or "").strip()
                summary = re.sub(r"<[^>]+>", " ", (getattr(entry, "summary", "") or "")).strip()
                link = (getattr(entry, "link", "") or "").strip() or None
                if not headline:
                    continue

                pub_dt = _parse_entry_published_at(entry)
                matched = _match_symbols_in_text(f"{headline} {summary}", symbol_map, name_map)
                matched_syms = [l.symbol.upper() for l in matched if l.symbol]
                risk_info = classify_article_risk(headline, summary)

                hl_key = headline.lower()
                if hl_key not in seen_sample_headlines and len(live_headlines_sample) < 10:
                    seen_sample_headlines.add(hl_key)
                    live_headlines_sample.append({
                        "feed_name": feed_name,
                        "headline": headline[:220],
                        "article_url": link,
                        "published_at": pub_dt.isoformat(),
                        "matched_symbols": matched_syms,
                        "risk_flagged": risk_info is not None,
                        "severity": risk_info["severity"] if risk_info else None,
                        "risk_category": risk_info["risk_category"] if risk_info else None,
                    })

                if not risk_info:
                    continue
                feed_flagged += 1

                prov_id = hashlib.sha256(f"{feed_name}:{headline}".encode("utf-8")).hexdigest()[:64]
                from sqlalchemy import or_

                dup_clauses = [MarketNewsArticle.provider_article_id == prov_id]
                if link:
                    dup_clauses.append(MarketNewsArticle.article_url == link)
                exists = (
                    db.query(MarketNewsArticle)
                    .filter(
                        MarketNewsArticle.data_source_id == data_source.data_source_id,
                        or_(*dup_clauses),
                    )
                    .first()
                )
                if exists:
                    continue

                try:
                    with db.begin_nested():
                        article = MarketNewsArticle(
                            news_article_id=uuid.uuid4(),
                            data_source_id=data_source.data_source_id,
                            provider_article_id=prov_id,
                            article_url=link,
                            headline=headline[:500],
                            summary=summary[:1200] if summary else headline,
                            language_code="en",
                            published_at=pub_dt,
                            sentiment_score=risk_info["sentiment_score"],
                            sentiment_label="negative",
                            licensing_notes=f"Live RSS Monitor ({feed_name})",
                        )
                        db.add(article)
                        db.flush()

                        for l in matched:
                            db.add(
                                NewsArticleSecurity(
                                    news_article_id=article.news_article_id,
                                    security_id=l.security_id,
                                    relevance_score=0.90,
                                )
                            )
                        db.flush()
                    ingested += 1
                    feed_ingested += 1
                except Exception:
                    continue

            if feed_ingested > 0:
                db.commit()

            feed_statuses.append({
                "feed_name": feed_name,
                "url": url,
                "status": "OK",
                "http_status": resp.status_code,
                "articles_fetched": min(len(entries), 30),
                "flagged_count": feed_flagged,
                "latency_ms": elapsed_ms,
                "error": None,
            })
        except Exception as exc:
            db.rollback()
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            feed_statuses.append({
                "feed_name": feed_name,
                "url": url,
                "status": "ERROR",
                "http_status": None,
                "articles_fetched": 0,
                "flagged_count": 0,
                "latency_ms": elapsed_ms,
                "error": str(exc)[:140],
            })
            continue

    if ingested > 0:
        db.commit()
    return ingested, feed_statuses, live_headlines_sample


def scan_corporate_news_risks(
    db: Session,
    symbols: Optional[List[str]] = None,
    lookback_days: int = 45,
    scan_live_rss: bool = False,
    notify_user_id: Optional[uuid.UUID] = None,
) -> Dict[str, Any]:
    """
    Audits recent news and exchange disclosures for corporate scandals, SEBI actions,
    defaults, and adverse governance flags across the universe or specific tickers.
    """
    live_ingested = 0
    feed_statuses: List[Dict[str, Any]] = []
    live_headlines_sample: List[Dict[str, Any]] = []
    if scan_live_rss:
        live_ingested, feed_statuses, live_headlines_sample = _fetch_and_ingest_live_rss_risks(db)

    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    articles = (
        db.query(MarketNewsArticle)
        .filter(MarketNewsArticle.published_at >= cutoff)
        .order_by(MarketNewsArticle.published_at.desc())
        .limit(120)
        .all()
    )
    if not articles:
        articles = (
            db.query(MarketNewsArticle)
            .order_by(MarketNewsArticle.published_at.desc())
            .limit(60)
            .all()
        )

    target_sym_set = {s.strip().upper() for s in (symbols or []) if s.strip()}
    alerts: List[Dict[str, Any]] = []
    market_wide_alerts: List[Dict[str, Any]] = []
    flagged_symbols: set[str] = set()

    for art in articles:
        risk = classify_article_risk(art.headline or "", art.summary or "", art.sentiment_score)
        if not risk:
            continue

        linked_syms: List[str] = []
        linked_names: List[str] = []
        for link in (art.security_links or []):
            sec = link.security
            if sec and sec.listings:
                sym = sec.listings[0].symbol.upper()
                linked_syms.append(sym)
                linked_names.append(sec.security_name)

        matched_targets: List[str] = []
        if target_sym_set:
            if not (set(linked_syms) & target_sym_set):
                headline_up = (art.headline or "").upper()
                matched_targets = [s for s in target_sym_set if re.search(rf"\b{re.escape(s)}\b", headline_up)]
                if matched_targets:
                    linked_syms.extend(matched_targets)

        affects_holding = bool(target_sym_set and (set(linked_syms) & target_sym_set))
        alert_obj = {
            "news_article_id": str(art.news_article_id),
            "symbols": linked_syms or ["MARKET_WIDE"],
            "company_names": linked_names,
            "headline": art.headline,
            "summary": art.summary,
            "article_url": art.article_url,
            "published_at": art.published_at.isoformat() if art.published_at else None,
            "source_label": art.licensing_notes or "Verified News Feed",
            "affects_portfolio": affects_holding,
            "scope": "DIRECT_HOLDING" if affects_holding else ("MARKET_WIDE" if not linked_syms else "OTHER_EQUITY"),
            **risk,
        }

        if target_sym_set and not affects_holding:
            market_wide_alerts.append(alert_obj)
            continue

        for sym in linked_syms:
            flagged_symbols.add(sym)
        alerts.append(alert_obj)

    # Dispatch user notifications when CRITICAL/HIGH risks touch user's held securities
    notifications_created = 0
    if notify_user_id and flagged_symbols:
        held_syms: set[str] = set()
        user_ports = (
            db.query(InvestorPortfolio)
            .filter(InvestorPortfolio.user_id == notify_user_id, InvestorPortfolio.portfolio_status == "active")
            .all()
        )
        for p in user_ports:
            lv = (
                db.query(PortfolioVersion)
                .filter(PortfolioVersion.portfolio_id == p.portfolio_id)
                .order_by(PortfolioVersion.version_number.desc())
                .first()
            )
            if not lv:
                continue
            for d in (
                db.query(PortfolioSecurityDecision)
                .filter(
                    PortfolioSecurityDecision.portfolio_version_id == lv.portfolio_version_id,
                    PortfolioSecurityDecision.decision_status == "selected",
                )
                .all()
            ):
                if d.listing and d.listing.symbol:
                    held_syms.add(d.listing.symbol.upper())

        for al in alerts:
            if al["severity"] in ("CRITICAL", "HIGH") and (set(al["symbols"]) & held_syms):
                hit_sym = next(s for s in al["symbols"] if s in held_syms)
                notif = NotificationService.create_notification(
                    db=db,
                    user_id=notify_user_id,
                    notification_type="corporate_risk_alert",
                    title=f"Governance & News Risk Alert: {hit_sym}",
                    message=f"[{al['risk_category']}] {al['headline']} — {al['recommended_action']}.",
                    metadata={"symbol": hit_sym, "severity": al["severity"], "risk_category": al["risk_category"]},
                    cooldown_minutes=240,
                )
                if notif:
                    notifications_created += 1

    online_feeds = sum(1 for fs in feed_statuses if fs.get("status") == "OK")
    live_articles_scanned = sum(int(fs.get("articles_fetched") or 0) for fs in feed_statuses)

    return {
        "scan_timestamp": datetime.now(timezone.utc).isoformat(),
        "scanned_articles_count": len(articles),
        "live_rss_scanned": bool(scan_live_rss),
        "live_rss_ingested_count": live_ingested,
        "live_rss_online_feeds": online_feeds,
        "live_rss_total_feeds": len(feed_statuses) if scan_live_rss else len(LIVE_RSS_FEEDS),
        "live_articles_scanned": live_articles_scanned,
        "feed_statuses": feed_statuses,
        "live_headlines_sample": live_headlines_sample,
        "alerts_count": len(alerts),
        "market_wide_alerts_count": len(market_wide_alerts),
        "flagged_symbols": sorted(flagged_symbols),
        "notifications_dispatched": notifications_created,
        "alerts": alerts,
        "market_wide_alerts": market_wide_alerts,
    }
