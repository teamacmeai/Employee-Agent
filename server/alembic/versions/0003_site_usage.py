"""site_usage table

Revision ID: 0003_site_usage
Revises: 0002_roles_employees
Create Date: 2026-12-14
"""

from alembic import op

revision = "0003_site_usage"
down_revision = "0002_roles_employees"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE site_usage (
            employee_id BIGINT NOT NULL REFERENCES employees(id),
            install_id TEXT NOT NULL,
            day DATE NOT NULL,
            host TEXT NOT NULL,
            seconds INTEGER NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (employee_id, install_id, day, host)
        );

        CREATE INDEX idx_site_usage_day ON site_usage (day);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS site_usage;
        """
    )
