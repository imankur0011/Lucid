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
    )
    from services.notification_service import NotificationService


LIVE_RSS_FEEDS: List[Tuple[str, str]] = [
    ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Moneycontrol Business", "https://www.moneycontrol.com/rss/business.xml"),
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


def _match_symbols_in_text(text: str, symbol_map: Dict[str, InstrumentListing]) -> List[InstrumentListing]:
    """Matches known NSE ticker symbols or company names referenced in an article."""
    upper_text = (text or "").upper()
    tokens = set(re.findall(r"\b[A-Z0-9&-]{2,15}\b", upper_text))
    matches: List[InstrumentListing] = []
    seen_secs = set()

    for sym, listing in symbol_map.items():
        if sym in tokens and listing.security_id not in seen_secs:
            matches.append(listing)
            seen_secs.add(listing.security_id)
            if len(matches) >= 5:
                break
    return matches


def _fetch_and_ingest_live_rss_risks(db: Session, timeout_sec: float = 2.5) -> int:
    """
    Best-effort live RSS news ingestion using feedparser for Indian equity risk headlines.
    Silently degrades to DB-only scanning if network is unreachable or feedparser raises.
    """
    try:
        import feedparser
        import requests
    except ImportError:
        return 0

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

    listings = (
        db.query(InstrumentListing)
        .filter(InstrumentListing.trading_status == "active")
        .all()
    )
    symbol_map = {l.symbol.upper(): l for l in listings if l.symbol}

    ingested = 0
    for feed_name, url in LIVE_RSS_FEEDS:
        try:
            resp = requests.get(url, timeout=timeout_sec, headers={"User-Agent": "LucidFiduciaryMonitor/1.0"})
            if resp.status_code != 200 or not resp.text:
                continue
            parsed = feedparser.parse(resp.text)
            for entry in (parsed.entries or [])[:25]:
                headline = (getattr(entry, "title", "") or "").strip()
                summary = re.sub(r"<[^>]+>", " ", (getattr(entry, "summary", "") or "")).strip()
                link = (getattr(entry, "link", "") or "").strip() or None
                if not headline:
                    continue

                risk_info = classify_article_risk(headline, summary)
                if not risk_info:
                    continue

                prov_id = hashlib.sha256(f"{feed_name}:{headline}".encode("utf-8")).hexdigest()[:64]
                exists = (
                    db.query(MarketNewsArticle)
                    .filter(
                        MarketNewsArticle.data_source_id == data_source.data_source_id,
                        MarketNewsArticle.provider_article_id == prov_id,
                    )
                    .first()
                )
                if exists:
                    continue

                article = MarketNewsArticle(
                    news_article_id=uuid.uuid4(),
                    data_source_id=data_source.data_source_id,
                    provider_article_id=prov_id,
                    article_url=link,
                    headline=headline[:500],
                    summary=summary[:1200] if summary else headline,
                    language_code="en",
                    published_at=datetime.now(timezone.utc),
                    sentiment_score=risk_info["sentiment_score"],
                    sentiment_label="negative",
                    licensing_notes=f"Live RSS Monitor ({feed_name})",
                )
                db.add(article)
                db.flush()

                matched = _match_symbols_in_text(f"{headline} {summary}", symbol_map)
                for l in matched:
                    db.add(
                        NewsArticleSecurity(
                            news_article_id=article.news_article_id,
                            security_id=l.security_id,
                            relevance_score=0.90,
                        )
                    )
                ingested += 1
        except Exception:
            continue

    if ingested > 0:
        db.commit()
    return ingested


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
    if scan_live_rss:
        live_ingested = _fetch_and_ingest_live_rss_risks(db)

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

        if target_sym_set and not (set(linked_syms) & target_sym_set):
            # Also allow headline ticker match
            headline_up = (art.headline or "").upper()
            matched_targets = [s for s in target_sym_set if re.search(rf"\b{re.escape(s)}\b", headline_up)]
            if not matched_targets:
                continue
            linked_syms.extend(matched_targets)

        for sym in linked_syms:
            flagged_symbols.add(sym)

        alerts.append({
            "news_article_id": str(art.news_article_id),
            "symbols": linked_syms or ["MARKET_WIDE"],
            "company_names": linked_names,
            "headline": art.headline,
            "summary": art.summary,
            "article_url": art.article_url,
            "published_at": art.published_at.isoformat() if art.published_at else None,
            **risk,
        })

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

    return {
        "scan_timestamp": datetime.now(timezone.utc).isoformat(),
        "scanned_articles_count": len(articles),
        "live_rss_ingested_count": live_ingested,
        "alerts_count": len(alerts),
        "flagged_symbols": sorted(flagged_symbols),
        "notifications_dispatched": notifications_created,
        "alerts": alerts,
    }
