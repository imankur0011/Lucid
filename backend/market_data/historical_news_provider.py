"""
Provider-Independent Point-in-Time Historical News Archive Interface.

Enforces strict temporal safety for Mode B Historical Strategy Replay:
- Filters articles strictly by `published_at <= signal_date 15:30 IST`.
- Optionally enforces `retrieved_at <= cutoff_dt` when strict ingestion-time replay is requested.
- Never fabricates historical headlines or synthetic sentiment scores.
- Honestly reports `BLOCKED_NO_MULTIYEAR_ARCHIVE` when database/provider articles do not
  span the requested historical backtest window.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, time as dt_time, timedelta
from typing import Any, Dict, Iterable, List, Optional
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.orm import Session

try:
    from backend.models import DataSource, MarketNewsArticle, NewsArticleSecurity
except ImportError:
    from models import DataSource, MarketNewsArticle, NewsArticleSecurity

IST_TZ = ZoneInfo("Asia/Kolkata")


@dataclass
class HistoricalNewsItem:
    """Single point-in-time news record eligible on or before a decision timestamp."""

    news_article_id: str
    headline: str
    summary: Optional[str]
    source_name: str
    article_url: Optional[str]
    published_at: datetime
    retrieved_at: Optional[datetime]
    sentiment_score: Optional[float]
    sentiment_label: Optional[str]
    relevance_score: Optional[float]
    security_ids: List[str] = field(default_factory=list)


@dataclass
class HistoricalNewsSnapshot:
    """Result returned by a HistoricalNewsProvider strictly as of one decision date."""

    as_of_date: date
    cutoff_timestamp: datetime
    status: str
    articles: List[HistoricalNewsItem] = field(default_factory=list)
    provider_name: str = "none"
    note: str = ""

    @property
    def average_sentiment(self) -> Optional[float]:
        """Mean sentiment across returned articles that carry numeric sentiment scores."""
        scores = [a.sentiment_score for a in self.articles if a.sentiment_score is not None]
        if not scores:
            return None
        return round(sum(scores) / len(scores), 4)


class HistoricalNewsProvider(ABC):
    """Abstract interface allowing licensed archival news providers to plug into Mode B."""

    @abstractmethod
    def check_coverage(self, start_date: date, end_date: date) -> Dict[str, Any]:
        """Report honest temporal article coverage across `[start_date, end_date]`."""

    @abstractmethod
    def get_news_as_of(
        self,
        as_of_date: date,
        security_ids: Optional[Iterable[uuid.UUID]] = None,
        lookback_days: int = 30,
        enforce_retrieved_at_cutoff: bool = False,
    ) -> HistoricalNewsSnapshot:
        """Fetch only articles publicly available on or before `as_of_date 15:30 IST`."""


class NullLicensedNewsArchiveProvider(HistoricalNewsProvider):
    """Explicit exclusion provider used when no licensed multi-year news archive is configured."""

    def __init__(self, reason: Optional[str] = None) -> None:
        """Store an optional disclosure reason explaining why historical news is excluded."""
        self.reason = reason or (
            "No licensed multi-year point-in-time Indian equity news archive is configured. "
            "Free RSS feeds retain only recent weeks, and LLM reasoning over old headlines risks "
            "post-training memorization look-ahead bias."
        )

    def check_coverage(self, start_date: date, end_date: date) -> Dict[str, Any]:
        """Always report unavailable archive status honestly without fabricating coverage."""
        return {
            "provider": "null_excluded",
            "covered": False,
            "status": "EXCLUDED_NO_ARCHIVE",
            "article_count": 0,
            "window_article_count": 0,
            "earliest_published_at": None,
            "latest_published_at": None,
            "requested_start": start_date.isoformat(),
            "requested_end": end_date.isoformat(),
            "note": self.reason,
        }

    def get_news_as_of(
        self,
        as_of_date: date,
        security_ids: Optional[Iterable[uuid.UUID]] = None,
        lookback_days: int = 30,
        enforce_retrieved_at_cutoff: bool = False,
    ) -> HistoricalNewsSnapshot:
        """Return an empty explicitly marked snapshot without inventing news or sentiment."""
        cutoff = datetime.combine(as_of_date, dt_time(15, 30, 0), tzinfo=IST_TZ)
        return HistoricalNewsSnapshot(
            as_of_date=as_of_date,
            cutoff_timestamp=cutoff,
            status="EXCLUDED_NO_ARCHIVE",
            articles=[],
            provider_name="null_excluded",
            note=self.reason,
        )


class PostgresHistoricalNewsProvider(HistoricalNewsProvider):
    """Reads `market_news_articles` strictly by `published_at <= as_of_date 15:30 IST`."""

    def __init__(self, db: Session, min_articles_per_quarter: int = 10) -> None:
        """Bind a SQLAlchemy session and minimum density threshold for coverage evaluation."""
        self.db = db
        self.min_articles_per_quarter = max(1, int(min_articles_per_quarter))

    def check_coverage(self, start_date: date, end_date: date) -> Dict[str, Any]:
        """Inspect actual database article timestamps across `[start_date, end_date]`."""
        start_dt = datetime.combine(start_date, dt_time(0, 0, 0), tzinfo=IST_TZ)
        end_dt = datetime.combine(end_date, dt_time(23, 59, 59), tzinfo=IST_TZ)

        total_rows = (
            self.db.query(
                func.count(MarketNewsArticle.news_article_id),
                func.min(MarketNewsArticle.published_at),
                func.max(MarketNewsArticle.published_at),
            )
            .filter(MarketNewsArticle.published_at.isnot(None))
            .one()
        )
        total_count = int(total_rows[0] or 0)
        earliest_all: Optional[datetime] = total_rows[1]
        latest_all: Optional[datetime] = total_rows[2]

        win_rows = (
            self.db.query(
                func.count(MarketNewsArticle.news_article_id),
                func.min(MarketNewsArticle.published_at),
                func.max(MarketNewsArticle.published_at),
            )
            .filter(
                MarketNewsArticle.published_at.isnot(None),
                MarketNewsArticle.published_at >= start_dt,
                MarketNewsArticle.published_at <= end_dt,
            )
            .one()
        )
        win_count = int(win_rows[0] or 0)
        earliest_win: Optional[datetime] = win_rows[1]
        latest_win: Optional[datetime] = win_rows[2]

        span_days = max(1, (end_date - start_date).days)
        quarters = max(1, round(span_days / 91.25))
        min_required = quarters * self.min_articles_per_quarter

        # Require both density and early-window start coverage (within 45 days of start_date)
        covers_start = bool(
            earliest_win is not None
            and (
                (earliest_win.astimezone(IST_TZ).date() if earliest_win.tzinfo else earliest_win.date())
                <= start_date + timedelta(days=45)
            )
        )
        covered = win_count >= min_required and covers_start

        if win_count == 0:
            status = "BLOCKED_NO_MULTIYEAR_ARCHIVE"
            note = (
                f"Zero news articles exist in PostgreSQL between {start_date.isoformat()} and "
                f"{end_date.isoformat()}. Free RSS feeds retain only recent headlines."
            )
        elif not covered:
            status = "BLOCKED_NO_MULTIYEAR_ARCHIVE"
            note = (
                f"Only {win_count} archived article(s) found inside {start_date.isoformat()}..{end_date.isoformat()} "
                f"(earliest: {earliest_win.date().isoformat() if earliest_win else 'none'}; requires >= {min_required} "
                "starting within 45 days of start_date). News sentiment is excluded from Mode B to avoid look-ahead bias."
            )
        else:
            status = "AVAILABLE_ARCHIVED"
            note = f"Verified {win_count} timestamped news articles covering {start_date.isoformat()}..{end_date.isoformat()}."

        return {
            "provider": "postgresql_market_news_articles",
            "covered": covered,
            "status": status,
            "article_count": total_count,
            "window_article_count": win_count,
            "min_required_for_window": min_required,
            "covers_start_date": covers_start,
            "earliest_published_at": earliest_all.isoformat() if earliest_all else None,
            "latest_published_at": latest_all.isoformat() if latest_all else None,
            "window_earliest_published_at": earliest_win.isoformat() if earliest_win else None,
            "window_latest_published_at": latest_win.isoformat() if latest_win else None,
            "requested_start": start_date.isoformat(),
            "requested_end": end_date.isoformat(),
            "note": note,
        }

    def get_news_as_of(
        self,
        as_of_date: date,
        security_ids: Optional[Iterable[uuid.UUID]] = None,
        lookback_days: int = 30,
        enforce_retrieved_at_cutoff: bool = False,
    ) -> HistoricalNewsSnapshot:
        """
        Return strictly point-in-time articles published in
        `[as_of_date - lookback_days, as_of_date 15:30 IST]`.
        """
        cutoff_dt = datetime.combine(as_of_date, dt_time(15, 30, 0), tzinfo=IST_TZ)
        window_start_dt = cutoff_dt - timedelta(days=max(1, int(lookback_days)))

        q = (
            self.db.query(MarketNewsArticle, DataSource.display_name)
            .join(DataSource, MarketNewsArticle.data_source_id == DataSource.data_source_id)
            .filter(
                MarketNewsArticle.published_at.isnot(None),
                MarketNewsArticle.published_at >= window_start_dt,
                MarketNewsArticle.published_at <= cutoff_dt,
            )
        )
        if enforce_retrieved_at_cutoff:
            q = q.filter(MarketNewsArticle.retrieved_at <= cutoff_dt)

        sec_uuid_set = {
            s if isinstance(s, uuid.UUID) else uuid.UUID(str(s))
            for s in (security_ids or [])
            if s is not None
        }
        if sec_uuid_set:
            linked_ids_sub = (
                self.db.query(NewsArticleSecurity.news_article_id)
                .filter(NewsArticleSecurity.security_id.in_(list(sec_uuid_set)))
                .distinct()
                .subquery()
            )
            q = q.filter(MarketNewsArticle.news_article_id.in_(self.db.query(linked_ids_sub.c.news_article_id)))

        rows = q.order_by(MarketNewsArticle.published_at.desc()).all()
        if not rows:
            return HistoricalNewsSnapshot(
                as_of_date=as_of_date,
                cutoff_timestamp=cutoff_dt,
                status="NO_ELIGIBLE_NEWS_IN_WINDOW",
                articles=[],
                provider_name="postgresql_market_news_articles",
                note="No timestamped articles published inside the requested lookback window on or before cutoff.",
            )

        art_ids = [art.news_article_id for art, _ in rows]
        links = (
            self.db.query(
                NewsArticleSecurity.news_article_id,
                NewsArticleSecurity.security_id,
                NewsArticleSecurity.relevance_score,
            )
            .filter(NewsArticleSecurity.news_article_id.in_(art_ids))
            .all()
        )
        sec_map: Dict[uuid.UUID, List[str]] = {}
        rel_map: Dict[uuid.UUID, Optional[float]] = {}
        for aid, sid, rel in links:
            sec_map.setdefault(aid, []).append(str(sid))
            if rel is not None:
                rel_val = float(rel)
                prev = rel_map.get(aid)
                rel_map[aid] = max(prev, rel_val) if prev is not None else rel_val

        items: List[HistoricalNewsItem] = []
        for art, src_name in rows:
            items.append(
                HistoricalNewsItem(
                    news_article_id=str(art.news_article_id),
                    headline=art.headline,
                    summary=art.summary,
                    source_name=src_name or "unknown",
                    article_url=art.article_url,
                    published_at=art.published_at,
                    retrieved_at=art.retrieved_at,
                    sentiment_score=float(art.sentiment_score) if art.sentiment_score is not None else None,
                    sentiment_label=art.sentiment_label,
                    relevance_score=rel_map.get(art.news_article_id),
                    security_ids=sec_map.get(art.news_article_id, []),
                )
            )

        return HistoricalNewsSnapshot(
            as_of_date=as_of_date,
            cutoff_timestamp=cutoff_dt,
            status="AVAILABLE_ARCHIVED",
            articles=items,
            provider_name="postgresql_market_news_articles",
            note=f"Loaded {len(items)} article(s) published on or before {cutoff_dt.isoformat()}.",
        )
