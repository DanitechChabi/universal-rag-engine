# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Pages partagées par un lien (ADR-0101).

Revision ID: 0037
Revises: 0036
"""

from pathlib import Path

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = Path(__file__).resolve().parents[1] / "sql" / "0037_pages_partagees.sql"
    op.execute(sql.read_text(encoding="utf-8"))


def downgrade() -> None:
    raise NotImplementedError("restaurer une sauvegarde")
