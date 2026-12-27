"""add_missing_performance_indexes

Revision ID: 9a4f8b2c1d0e
Revises: 429fa263363c
Create Date: 2026-11-28 21:30:00.000000

"""
from typing import Sequence, Union
from alembic import op


revision: str = "9a4f8b2c1d0e"
down_revision: Union[str, Sequence[str], None] = "429fa263363c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create missing production query indexes idempotently."""
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_instrument_listings_symbol ON instrument_listings (symbol);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_instrument_listings_upper_symbol ON instrument_listings (upper(symbol));"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_verification_codes_lookup "
        "ON user_verification_codes (recipient, code_type, is_used);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_market_prices_listing_date_desc "
        "ON market_prices (listing_id, price_date DESC);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_revoked_tokens_expires "
        "ON revoked_tokens (expires_at);"
    )


def downgrade() -> None:
    """Drop the five performance indexes added for listings, verification codes, prices, and revoked tokens."""
    op.execute("DROP INDEX IF EXISTS ix_revoked_tokens_expires;")
    op.execute("DROP INDEX IF EXISTS ix_market_prices_listing_date_desc;")
    op.execute("DROP INDEX IF EXISTS ix_verification_codes_lookup;")
    op.execute("DROP INDEX IF EXISTS ix_instrument_listings_upper_symbol;")
    op.execute("DROP INDEX IF EXISTS ix_instrument_listings_symbol;")
