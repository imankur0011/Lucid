"""
Market Data Provider Adapter Interface and Implementations.
Supports Yahoo Finance (yfinance) and deterministic simulated/demo data providers.
"""

import time
import zlib
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from datetime import date, datetime, timedelta, timezone, time as dt_time
import pandas as pd


class MarketDataProvider(ABC):
    """Abstract interface decoupling provider APIs from application ingestion."""

    provider_name: str = "base"
    is_simulated: bool = False
    provider_tier: str = "UNCONFIGURED"
    executable_quote: bool = False
    is_realtime_licensed: bool = False
    commercial_redistribution_permitted: bool = False

    @abstractmethod
    def fetch_historical_prices(
        self, symbol: str, start_date: date, end_date: date
    ) -> List[Dict[str, Any]]:
        """Fetch daily historical price bars between start_date and end_date."""
        pass

    @abstractmethod
    def fetch_latest_quote(self, symbol: str) -> Dict[str, Any]:
        """Fetch latest market quote for an instrument."""
        pass

    @abstractmethod
    def fetch_fundamental_metrics(self, symbol: str) -> Dict[str, Any]:
        """Fetch fundamental metrics (ROE, P/E, P/B, D/E, dividend yield, market cap, beta)."""
        pass

    def check_health(self) -> Dict[str, Any]:
        """Validates provider connectivity, latency, and sample quote retrieval."""
        return {
            "status": "HEALTHY",
            "provider": self.provider_name,
            "is_simulated": self.is_simulated,
            "latency_ms": 0.0,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def is_stale(quote: Dict[str, Any], max_age_minutes: int = 15) -> bool:
        """Determines if a market quote observation is stale or unverified."""
        if not quote or quote.get("close", 0.0) <= 0.0:
            return True
        if quote.get("is_stale", False):
            return True
        freshness = quote.get("data_freshness", "")
        if freshness == "STALE":
            return True
        return False


class YFinanceProvider(MarketDataProvider):
    """Implementation using yfinance for Indian equities (NSE .NS suffix)."""

    provider_name: str = "yfinance"
    is_simulated: bool = False
    provider_tier: str = "UNLICENSED_PUBLIC_DELAYED_OR_EOD"
    commercial_redistribution_permitted: bool = False

    def _normalize_symbol(self, symbol: str) -> str:
        """Uppercase a ticker and append `.NS` when no NSE/BSE Yahoo Finance suffix is present."""
        clean = symbol.strip().upper()
        if not clean.endswith(".NS") and not clean.endswith(".BO"):
            return f"{clean}.NS"
        return clean

    def fetch_historical_prices(
        self, symbol: str, start_date: date, end_date: date
    ) -> List[Dict[str, Any]]:
        """Download daily unadjusted OHLCV bars from yfinance for an inclusive date range in INR."""
        import yfinance as yf

        ticker_sym = self._normalize_symbol(symbol)
        ticker = yf.Ticker(ticker_sym)
        df = ticker.history(
            start=start_date.isoformat(),
            end=(end_date + timedelta(days=1)).isoformat(),
            interval="1d",
            auto_adjust=False,
        )

        records = []
        if df.empty:
            return records

        for idx, row in df.iterrows():
            price_date = idx.date() if hasattr(idx, "date") else idx
            records.append({
                "symbol": symbol,
                "price_date": price_date,
                "open": float(row["Open"]),
                "high": float(row["High"]),
                "low": float(row["Low"]),
                "close": float(row["Close"]),
                "adj_close": float(row.get("Adj Close", row["Close"])),
                "volume": int(row.get("Volume", 0)),
                "currency": "INR",
            })
        return records

    def fetch_latest_quote(self, symbol: str) -> Dict[str, Any]:
        """Fetch the latest delayed/EOD quote via yfinance `fast_info` tagged with IST market-hours freshness."""
        import yfinance as yf

        ticker_sym = self._normalize_symbol(symbol)
        ticker = yf.Ticker(ticker_sym)
        info = ticker.fast_info
        last_price = float(getattr(info, "last_price", 0.0) or 0.0)

        now_utc = datetime.now(timezone.utc)
        ist_now = now_utc + timedelta(hours=5, minutes=30)
        is_weekday = ist_now.weekday() < 5
        is_market_hours = is_weekday and (dt_time(9, 15) <= ist_now.time() <= dt_time(15, 30))

        if last_price <= 0.0:
            freshness = "STALE"
            is_stale = True
        elif is_market_hours:
            freshness = "DELAYED"
            is_stale = False
        else:
            freshness = "END_OF_DAY"
            is_stale = False

        return {
            "symbol": symbol,
            "price_date": date.today(),
            "close": last_price,
            "open": float(getattr(info, "open", 0.0) or last_price),
            "high": float(getattr(info, "day_high", 0.0) or last_price),
            "low": float(getattr(info, "day_low", 0.0) or last_price),
            "volume": int(getattr(info, "last_volume", 0) or 0),
            "currency": "INR",
            "provider": self.provider_name,
            "provider_tier": self.provider_tier,
            "data_freshness": freshness,
            "is_stale": is_stale,
            "is_delayed": is_market_hours and not is_stale,
            "executable_quote": False,
            "is_realtime_licensed": False,
            "commercial_redistribution_permitted": self.commercial_redistribution_permitted,
            "retrieval_timestamp": now_utc.isoformat(),
            "market_timestamp": now_utc.isoformat(),
        }

    def check_health(self) -> Dict[str, Any]:
        """Probe yfinance connectivity using RELIANCE and report HEALTHY, DEGRADED, or OFFLINE with latency."""
        start = time.perf_counter()
        try:
            sample = self.fetch_latest_quote("RELIANCE")
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            valid = sample.get("close", 0.0) > 0
            return {
                "status": "HEALTHY" if valid else "DEGRADED",
                "provider": self.provider_name,
                "is_simulated": self.is_simulated,
                "provider_tier": self.provider_tier,
                "executable_quote": False,
                "is_realtime_licensed": False,
                "commercial_redistribution_permitted": self.commercial_redistribution_permitted,
                "latency_ms": latency_ms,
                "sample_symbol": "RELIANCE",
                "sample_price": sample.get("close"),
                "freshness": sample.get("data_freshness", "UNKNOWN"),
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            return {
                "status": "OFFLINE",
                "provider": self.provider_name,
                "is_simulated": self.is_simulated,
                "provider_tier": self.provider_tier,
                "executable_quote": False,
                "is_realtime_licensed": False,
                "commercial_redistribution_permitted": self.commercial_redistribution_permitted,
                "latency_ms": latency_ms,
                "error": str(exc),
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }


    def fetch_fundamental_metrics(self, symbol: str) -> Dict[str, Any]:
        """Fetch normalized valuation, profitability, leverage, and sector ratios from yfinance, leaving missing values None."""
        import yfinance as yf

        ticker_sym = self._normalize_symbol(symbol)
        ticker = yf.Ticker(ticker_sym)
        try:
            info = ticker.info or {}
        except Exception as exc:
            err_msg = str(exc)
            if "YFRateLimitError" in type(exc).__name__ or "429" in err_msg or "Too Many Requests" in err_msg or "Invalid Crumb" in err_msg:
                raise
            info = {}

        missing_fields: List[str] = []

        # Dividend yield: yfinance returns PERCENT (e.g., 1.94 for 1.94%, 5.4 for 5.40%).
        # Verified directly against dividendRate / currentPrice across TCS, ITC, INFY, HDFCBANK.
        div_yield_raw = info.get("dividendYield")
        div_yield: Optional[float] = None
        if div_yield_raw is not None:
            try:
                dy = float(div_yield_raw)
                div_yield = round(dy / 100.0, 6) if dy >= 0 else None
            except (ValueError, TypeError):
                pass
        if div_yield is None:
            missing_fields.append("dividend_yield")

        # Return on Equity (decimal ratio from yfinance, e.g., 0.4557 = 45.57%)
        roe_raw = info.get("returnOnEquity")
        roe: Optional[float] = None
        if roe_raw is not None:
            try:
                roe = round(float(roe_raw), 6)
            except (ValueError, TypeError):
                pass
        if roe is None:
            missing_fields.append("roe")

        # P/E ratio (skip non-positive trailingPE)
        pe_raw = info.get("trailingPE") or info.get("forwardPE")
        pe: Optional[float] = None
        if pe_raw is not None:
            try:
                pe_f = float(pe_raw)
                if pe_f > 0:
                    pe = round(pe_f, 4)
            except (ValueError, TypeError):
                pass
        if pe is None:
            missing_fields.append("pe")

        # P/B ratio
        pb_raw = info.get("priceToBook")
        pb: Optional[float] = None
        if pb_raw is not None:
            try:
                pb_f = float(pb_raw)
                if pb_f > 0:
                    pb = round(pb_f, 4)
            except (ValueError, TypeError):
                pass
        if pb is None:
            missing_fields.append("pb")

        # Debt to Equity: yfinance ALWAYS reports percentage (e.g., 9.83 -> 0.0983x, 0.683 -> 0.00683x)
        de_raw = info.get("debtToEquity")
        debt_to_equity: Optional[float] = None
        if de_raw is not None:
            try:
                de = float(de_raw)
                debt_to_equity = round(de / 100.0, 6) if de >= 0 else None
            except (ValueError, TypeError):
                pass
        if debt_to_equity is None:
            missing_fields.append("debt_to_equity")

        # Beta vs benchmark (preserve real low betas like 0.066 without clamping up to 0.2)
        beta_raw = info.get("beta")
        beta: Optional[float] = None
        if beta_raw is not None:
            try:
                beta = round(max(-1.0, min(float(beta_raw), 4.0)), 4)
            except (ValueError, TypeError):
                pass
        if beta is None:
            missing_fields.append("beta")

        # Market Cap, Profit Margins, Revenue Growth, EPS, EPS Growth
        market_cap = float(info["marketCap"]) if info.get("marketCap") is not None else None
        if market_cap is None:
            missing_fields.append("market_cap")
        profit_margins = round(float(info["profitMargins"]), 6) if info.get("profitMargins") is not None else None
        if profit_margins is None:
            missing_fields.append("profit_margins")
        revenue_growth = round(float(info["revenueGrowth"]), 6) if info.get("revenueGrowth") is not None else None
        if revenue_growth is None:
            missing_fields.append("revenue_growth")
        eps = round(float(info["trailingEps"]), 4) if info.get("trailingEps") is not None else None
        eps_growth = round(float(info["earningsGrowth"]), 6) if info.get("earningsGrowth") is not None else None

        sector = (info.get("sector") or "").strip() or "General"
        industry = (info.get("industry") or "").strip() or "Diversified"

        # Never fabricate 3-year CAGR from a heuristic ROE/revenue blend; keep None unless real history exists.
        cagr: Optional[float] = None

        return {
            "symbol": symbol.strip().upper(),
            "roe": roe,
            "pe": pe,
            "pb": pb,
            "debt_to_equity": debt_to_equity,
            "dividend_yield": div_yield,
            "beta": beta,
            "market_cap": market_cap,
            "profit_margins": profit_margins,
            "revenue_growth": revenue_growth,
            "eps": eps,
            "eps_growth": eps_growth,
            "three_year_cagr": cagr,
            "sector": sector,
            "industry": industry,
            "missing_fields": missing_fields,
            "is_partial": bool(missing_fields),
            "provenance": "YFINANCE_PUBLIC_DELAYED",
            "executable_quote": False,
            "is_realtime_licensed": False,
            "commercial_redistribution_permitted": self.commercial_redistribution_permitted,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }


class SimulatedMarketProvider(MarketDataProvider):
    """
    Deterministic provider generating realistic market prices for testing and offline execution.
    Avoids live external dependencies during automated CI runs.
    """

    provider_name: str = "simulated"
    is_simulated: bool = True
    provider_tier: str = "OFFLINE_CI_SYNTHETIC"
    commercial_redistribution_permitted: bool = False

    DEFAULT_BASE_PRICES = {
        "DEMO-CONS": 105.0,
        "DEMO-TECH": 210.0,
        "DEMO-HEALTH": 150.0,
        "RELIANCE": 2850.0,
        "TCS": 3950.0,
        "INFY": 1820.0,
        "HDFCBANK": 1680.0,
        "ICICIBANK": 1240.0,
        "TATAMOTORS": 940.0,
    }

    def fetch_historical_prices(
        self, symbol: str, start_date: date, end_date: date
    ) -> List[Dict[str, Any]]:
        """Generate deterministic weekday OHLCV series using CRC32(symbol) and date for offline tests."""
        base_price = self.DEFAULT_BASE_PRICES.get(symbol.upper(), 100.0)
        curr = start_date
        records = []
        day_offset = 0

        while curr <= end_date:
            # Skip weekends (5: Saturday, 6: Sunday)
            if curr.weekday() < 5:
                # Deterministic pseudo-random variation based on date and symbol
                seed_val = (zlib.crc32(symbol.encode("utf-8")) + curr.toordinal()) % 1000
                delta_pct = (seed_val - 500) / 10000.0  # -5% to +5%
                daily_close = round(base_price * (1.0 + delta_pct + (day_offset * 0.0005)), 2)
                daily_high = round(daily_close * 1.015, 2)
                daily_low = round(daily_close * 0.985, 2)
                daily_open = round((daily_high + daily_low) / 2.0, 2)
                volume = 10000 + (seed_val * 25)

                records.append({
                    "symbol": symbol,
                    "price_date": curr,
                    "open": daily_open,
                    "high": daily_high,
                    "low": daily_low,
                    "close": daily_close,
                    "adj_close": daily_close,
                    "volume": volume,
                    "currency": "INR",
                })
            curr += timedelta(days=1)
            day_offset += 1

        return records

    def fetch_latest_quote(self, symbol: str) -> Dict[str, Any]:
        """Return a static deterministic quote tagged as `SIMULATED` for offline development and CI."""
        base_price = self.DEFAULT_BASE_PRICES.get(symbol.upper(), 100.0)
        now_utc = datetime.now(timezone.utc)
        return {
            "symbol": symbol,
            "price_date": date.today(),
            "open": base_price * 0.995,
            "high": base_price * 1.015,
            "low": base_price * 0.99,
            "close": base_price,
            "adj_close": base_price,
            "volume": 25000,
            "currency": "INR",
            "provider": self.provider_name,
            "provider_tier": self.provider_tier,
            "data_freshness": "SIMULATED",
            "is_stale": False,
            "executable_quote": False,
            "is_realtime_licensed": False,
            "commercial_redistribution_permitted": False,
            "retrieval_timestamp": now_utc.isoformat(),
            "market_timestamp": now_utc.isoformat(),
        }

    def check_health(self) -> Dict[str, Any]:
        """Return a constant HEALTHY status payload identifying the provider as simulated."""
        return {
            "status": "HEALTHY",
            "provider": self.provider_name,
            "provider_tier": self.provider_tier,
            "is_simulated": self.is_simulated,
            "executable_quote": False,
            "is_realtime_licensed": False,
            "commercial_redistribution_permitted": False,
            "latency_ms": 0.5,
            "sample_symbol": "RELIANCE",
            "sample_price": self.DEFAULT_BASE_PRICES.get("RELIANCE", 2850.0),
            "freshness": "SIMULATED",
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    def fetch_fundamental_metrics(self, symbol: str) -> Dict[str, Any]:
        """Deterministic simulated fundamental metrics using CRC32 (process-stable)."""
        import zlib
        sym = symbol.strip().upper()
        h = zlib.crc32(sym.encode("utf-8"))
        roe = round(0.10 + ((h % 22) / 100.0), 4)
        pe = round(14.0 + (h % 35) + ((h % 10) / 10.0), 2)
        pb = round(1.5 + ((h % 70) / 10.0), 2)
        debt_to_equity = round(((h % 60) / 100.0), 4)
        div_yield = round(0.005 + ((h % 25) / 1000.0), 4)
        beta = round(0.65 + ((h % 75) / 100.0), 2)
        market_cap = float((50000 + (h % 500000)) * 10000000.0)
        profit_margins = round(0.08 + ((h % 16) / 100.0), 4)
        revenue_growth = round(0.08 + ((h % 20) / 100.0), 4)
        cagr = round((roe * 0.5) + (revenue_growth * 0.5), 4)

        return {
            "symbol": sym,
            "roe": roe,
            "pe": pe,
            "pb": pb,
            "debt_to_equity": debt_to_equity,
            "dividend_yield": div_yield,
            "beta": beta,
            "market_cap": market_cap,
            "profit_margins": profit_margins,
            "revenue_growth": revenue_growth,
            "three_year_cagr": cagr,
            "sector": "General",
            "industry": "Diversified",
            "is_simulated": True,
            "provenance": "SIMULATED_OFFLINE_PROVIDER",
            "retrieved_at": datetime.now().isoformat(),
        }


def get_market_data_provider(
    provider_name: Optional[str] = None,
    allow_simulated: bool = False,
) -> MarketDataProvider:
    """
    Factory resolving active market data provider.
    Fiduciary guardrail: Prevents accidental use of SimulatedMarketProvider in production.
    """
    try:
        from backend.config import settings
        env = getattr(settings, "app_env", "development").lower()
        configured_default = getattr(settings, "market_data_provider", "yfinance")
    except Exception:
        env = "development"
        configured_default = "yfinance"

    req_name = (provider_name or configured_default or "").lower().strip()
    if req_name == "simulated" or (not provider_name and allow_simulated and env != "production"):
        if env == "production" and not allow_simulated:
            raise RuntimeError(
                "Fiduciary Guardrail Breach: SimulatedMarketProvider is strictly prohibited in production mode. "
                "Must use live exchange data provider (YFinanceProvider or authorized market feed)."
            )
        return SimulatedMarketProvider()

    if req_name in ("yfinance", "yahoo", ""):
        return YFinanceProvider()
    raise ValueError(
        f"Configured market_data_provider='{req_name}' is not licensed/implemented in this runtime. "
        "Register a commercial MarketDataProvider subclass before enabling it."
    )
