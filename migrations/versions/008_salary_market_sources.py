"""Exclude demo fixtures from published salary benchmarks."""

from importlib import import_module

from alembic import op

revision = "008_salary_market_sources"
down_revision = "007_dedupe_salary_sources"
branch_labels = None
depends_on = None

# Reuse the frozen SELECT from the preceding revision for an exact downgrade.
previous_select = import_module("migrations.versions.007_dedupe_salary_sources").DEDUPLICATED_VIEW
market_select = f"SELECT market.* FROM ({previous_select}) AS market WHERE market.source <> 'demo'"  # noqa: S608 -- frozen migration SQL


def upgrade() -> None:
    op.execute(
        "CREATE OR REPLACE VIEW salary_market_data WITH (security_invoker=true) AS " + market_select
    )


def downgrade() -> None:
    op.execute("CREATE OR REPLACE VIEW salary_market_data AS " + previous_select)
    op.execute("ALTER VIEW salary_market_data RESET (security_invoker)")
