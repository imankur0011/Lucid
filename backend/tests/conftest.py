"""
Authoritative Pytest Test Database Isolation & Fail-Closed Guardrail.

Guarantees that:
1. Automated tests NEVER connect to production, staging, remote, or live 'portfolio_dev' databases.
2. Local test runs automatically provision and tear down a clean disposable PostgreSQL database
   ('portfolio_test_isolated'), leaving 'portfolio_dev' and developer user state untouched.
3. Explicit CI test databases (e.g., 'portfolio_test' in GitHub Actions) are validated before running.
4. No test overwrites or deletes the canonical 'developer@lucid.local' account.
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from typing import Tuple
from urllib.parse import urlsplit, urlunsplit

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

ISOLATED_TEST_DB_NAME = "portfolio_test_isolated"
_ALLOWED_LOCAL_TEST_HOSTS = {"127.0.0.1", "localhost", "::1", "postgres", "db"}


def _read_dotenv(dotenv_path: Path) -> dict[str, str]:
    """Parses key-value pairs from a local .env file while ignoring comments and blank lines."""
    values: dict[str, str] = {}
    if not dotenv_path.is_file():
        return values
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip()
        if (v.startswith('"') and v.endswith('"') and len(v) >= 2) or (
            v.startswith("'") and v.endswith("'") and len(v) >= 2
        ):
            v = v[1:-1]
        values[k] = v
    return values


def validate_safe_test_database_url(raw_url: str, app_env: str = "development") -> Tuple[str, str]:
    """
    Validates that a target database URL and environment are strictly isolated test targets.
    Fails closed for production, staging, remote hosts, or non-test database names like 'portfolio_dev'.
    """
    env_norm = (app_env or "development").strip().lower()
    if env_norm in ("production", "prod", "staging", "stage"):
        raise RuntimeError(
            f"SAFETY BLOCK: Automated tests cannot execute with APP_ENV='{app_env}'."
        )

    parsed = urlsplit(raw_url)
    host = (parsed.hostname or "").lower()
    db_name = parsed.path.lstrip("/")
    if not db_name:
        raise RuntimeError("SAFETY BLOCK: Test database URL must specify a database name.")
    if host and host not in _ALLOWED_LOCAL_TEST_HOSTS:
        raise RuntimeError(
            f"SAFETY BLOCK: Refusing test execution against non-local database host '{host}'."
        )
    if "test" not in db_name.lower() or db_name.lower() in ("portfolio_dev", "postgres", "template0", "template1"):
        raise RuntimeError(
            f"SAFETY BLOCK: Refusing test execution against non-test database '{db_name}'."
        )
    return db_name, host or "127.0.0.1"


def _configure_isolated_test_environment() -> tuple[str, bool]:
    """Points environment variables at a validated isolated test database and flags whether pytest manages it."""
    dotenv = _read_dotenv(ROOT_DIR / ".env")
    app_env = os.environ.get("APP_ENV") or dotenv.get("APP_ENV") or "development"
    explicit_url = os.environ.get("DATABASE_URL")

    if explicit_url:
        db_name, _ = validate_safe_test_database_url(explicit_url, app_env=app_env)
        os.environ["POSTGRES_DB"] = db_name
        return db_name, False

    pg_host = os.environ.get("POSTGRES_HOST") or dotenv.get("POSTGRES_HOST") or "127.0.0.1"
    pg_port = os.environ.get("POSTGRES_PORT") or dotenv.get("POSTGRES_PORT") or "5432"
    pg_user = os.environ.get("POSTGRES_USER") or dotenv.get("POSTGRES_USER") or "postgres"
    pg_pass = os.environ.get("POSTGRES_PASSWORD") if "POSTGRES_PASSWORD" in os.environ else dotenv.get("POSTGRES_PASSWORD", "")

    if (app_env or "").strip().lower() in ("production", "prod", "staging", "stage"):
        raise RuntimeError(f"SAFETY BLOCK: Automated tests cannot execute with APP_ENV='{app_env}'.")
    if pg_host.lower() not in _ALLOWED_LOCAL_TEST_HOSTS:
        raise RuntimeError(f"SAFETY BLOCK: Refusing local isolated test DB on remote host '{pg_host}'.")

    auth = f"{pg_user}:{pg_pass}@" if pg_pass else f"{pg_user}@"
    isolated_url = f"postgresql+psycopg2://{auth}{pg_host}:{pg_port}/{ISOLATED_TEST_DB_NAME}"
    validate_safe_test_database_url(isolated_url, app_env=app_env)

    os.environ["POSTGRES_HOST"] = pg_host
    os.environ["POSTGRES_PORT"] = str(pg_port)
    os.environ["POSTGRES_USER"] = pg_user
    os.environ["POSTGRES_PASSWORD"] = pg_pass
    os.environ["POSTGRES_DB"] = ISOLATED_TEST_DB_NAME
    os.environ["DATABASE_URL"] = isolated_url
    return ISOLATED_TEST_DB_NAME, True


_TARGET_TEST_DB, _MANAGED_ISOLATED_DB = _configure_isolated_test_environment()

from backend.config import settings
from backend.database import session as db_session_mod
from backend.models import AppUser, RiskQuestion, Security

# Enforce post-import SQLAlchemy engine safety invariant
validate_safe_test_database_url(str(db_session_mod.engine.url), app_env=settings.app_env)


def _create_fresh_database(db_name: str) -> None:
    """Terminates active connections and recreates a clean PostgreSQL database for isolated testing."""
    conn = psycopg2.connect(
        dbname="postgres",
        user=settings.postgres_user,
        password=settings.postgres_password,
        host=settings.postgres_host,
        port=settings.postgres_port,
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cur = conn.cursor()
    cur.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid();",
        (db_name,),
    )
    cur.execute(f'DROP DATABASE IF EXISTS "{db_name}";')
    cur.execute(f'CREATE DATABASE "{db_name}";')
    cur.close()
    conn.close()


def _drop_database(db_name: str) -> None:
    """Drops the managed disposable test database after closing any remaining connections."""
    if db_name != ISOLATED_TEST_DB_NAME:
        return
    conn = psycopg2.connect(
        dbname="postgres",
        user=settings.postgres_user,
        password=settings.postgres_password,
        host=settings.postgres_host,
        port=settings.postgres_port,
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cur = conn.cursor()
    cur.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid();",
        (db_name,),
    )
    cur.execute(f'DROP DATABASE IF EXISTS "{db_name}";')
    cur.close()
    conn.close()


def _migrate_and_seed_isolated_db() -> None:
    """Runs Alembic migrations and seeds reference, demo user, macro, and market universe data into the test DB."""
    from alembic import command
    from alembic.config import Config
    from database.seed_reference_data import seed_development_user
    from backend.market_data.exchange_universe_sync import (
        ensure_bse_exchange_and_listings,
        sync_full_exchange_universe,
    )
    from backend.market_data.regime import seed_macro_and_news_data
    from backend.seed.seed_market_universe import seed_market_universe
    from backend.seed.seed_questionnaire import seed_risk_questions

    alembic_cfg = Config(str(ROOT_DIR / "alembic.ini"))
    command.upgrade(alembic_cfg, "head")

    db = db_session_mod.SessionLocal()
    try:
        if db.query(RiskQuestion).count() == 0:
            seed_risk_questions(db)
        seed_development_user(db)
        seed_macro_and_news_data(db)
        if db.query(Security).count() < 2000:
            try:
                sync_full_exchange_universe(db, populate_benchmark_prices=True)
            except Exception as sync_exc:
                # Reset failed transaction before deterministic offline fallback when NSE CSV archive fails
                import logging
                logging.getLogger(__name__).warning("sync_full_exchange_universe fallback triggered: %s", sync_exc)
                db.rollback()
                seed_market_universe(db)
                ensure_bse_exchange_and_listings(db)
    finally:
        db.close()


def pytest_sessionstart(session: pytest.Session) -> None:
    """Provisions a clean disposable PostgreSQL test DB and asserts safety invariants."""
    validate_safe_test_database_url(str(db_session_mod.engine.url), app_env=settings.app_env)
    if _MANAGED_ISOLATED_DB:
        db_session_mod.engine.dispose()
        _create_fresh_database(_TARGET_TEST_DB)
        _migrate_and_seed_isolated_db()


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Verifies developer seed integrity and tears down managed disposable test database."""
    try:
        db = db_session_mod.SessionLocal()
        try:
            demo = db.query(AppUser).filter(AppUser.user_id == uuid.UUID("10000000-0000-4000-8000-000000000001")).first()
            assert demo is not None, "Test suite deleted canonical developer demo user!"
            assert demo.email == "developer@lucid.local", (
                f"Test suite mutated canonical demo email to '{demo.email}'!"
            )
            assert demo.account_status == "active"
        finally:
            db.close()
    finally:
        db_session_mod.engine.dispose()
        if _MANAGED_ISOLATED_DB and os.environ.get("LUCID_KEEP_TEST_DB") != "1":
            try:
                _drop_database(_TARGET_TEST_DB)
            except Exception:
                pass
