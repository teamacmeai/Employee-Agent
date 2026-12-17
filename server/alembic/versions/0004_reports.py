"""reports and job_runs tables

Revision ID: 0004_reports
Revises: 0003_site_usage
Create Date: 2026-12-17
"""

from alembic import op

revision = "0004_reports"
down_revision = "0003_site_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE reports (
            id BIGSERIAL PRIMARY KEY,
            employee_id BIGINT NOT NULL REFERENCES employees(id),
            kind TEXT NOT NULL CHECK (kind IN ('daily', 'monthly', 'range')),
            period_start DATE NOT NULL,
            period_end DATE NOT NULL,
            facts JSONB NOT NULL,
            narrative TEXT NULL,
            narrative_status TEXT NOT NULL CHECK (
                narrative_status IN ('ok', 'skipped_invalid', 'unavailable', 'disabled')
            ),
            model TEXT NOT NULL,
            generated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (employee_id, kind, period_start, period_end)
        );

        CREATE INDEX idx_reports_period ON reports (period_start, period_end);

        CREATE TABLE job_runs (
            name TEXT NOT NULL,
            run_date DATE NOT NULL,
            finished_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (name, run_date)
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS job_runs;
        DROP TABLE IF EXISTS reports;
        """
    )
