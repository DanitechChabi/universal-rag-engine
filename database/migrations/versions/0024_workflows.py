# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Workflows : tâches, validation humaine, circuits (ADR-0062).

Revision ID: 0024
Revises: 0023
"""

from pathlib import Path

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = Path(__file__).resolve().parents[1] / "sql" / "0024_workflows.sql"
    op.execute(sql.read_text(encoding="utf-8"))


def downgrade() -> None:
    raise NotImplementedError("restaurer une sauvegarde")
