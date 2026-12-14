"""roles, work_sites, and employees tables

Revision ID: 0002_roles_employees
Revises: 0001_admins_sessions
Create Date: 2026-12-14
"""

from alembic import op

revision = "0002_roles_employees"
down_revision = "0001_admins_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE roles (
            id BIGSERIAL PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE work_sites (
            id BIGSERIAL PRIMARY KEY,
            role_id BIGINT REFERENCES roles(id) ON DELETE CASCADE,
            domain TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (role_id, domain)
        );

        CREATE UNIQUE INDEX uq_work_sites_all_roles
            ON work_sites (domain)
            WHERE role_id IS NULL;

        CREATE TABLE employees (
            id BIGSERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            role_id BIGINT NOT NULL REFERENCES roles(id),
            code CHAR(6) NOT NULL,
            revoked_at TIMESTAMPTZ NULL,
            left_at TIMESTAMPTZ NULL,
            last_upload_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE UNIQUE INDEX uq_employees_active_code
            ON employees (code)
            WHERE revoked_at IS NULL AND left_at IS NULL;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS employees;
        DROP TABLE IF EXISTS work_sites;
        DROP TABLE IF EXISTS roles;
        """
    )
