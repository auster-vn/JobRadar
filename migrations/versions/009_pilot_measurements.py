"""First-party pilot measurements without account or candidate identifiers."""

from alembic import op

revision = "009_pilot_measurements"
down_revision = "008_salary_market_sources"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS jobradar_private")
    op.execute("""
        CREATE TABLE jobradar_private.pilot_teams (
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(), invite_hash bytea UNIQUE NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE jobradar_private.pilot_events (
          team_id uuid NOT NULL REFERENCES jobradar_private.pilot_teams(id),
          event_id uuid NOT NULL, day date NOT NULL, event text NOT NULL, version text NOT NULL,
          title text NOT NULL, location text NOT NULL, level text NOT NULL,
          enough_samples boolean NOT NULL,
          PRIMARY KEY(team_id,event_id)
        )
    """)
    op.execute("""
        CREATE TABLE jobradar_private.web_vitals (
          day date NOT NULL, metric_id text NOT NULL, name text NOT NULL,
          path text NOT NULL, device text NOT NULL, value double precision NOT NULL,
          PRIMARY KEY(day,metric_id,name)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE jobradar_private.web_vitals")
    op.execute("DROP TABLE jobradar_private.pilot_events")
    op.execute("DROP TABLE jobradar_private.pilot_teams")
