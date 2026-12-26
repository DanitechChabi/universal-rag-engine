# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Tickets d'entrée : connexion en un geste au compte de démonstration créé par le site (ADR-0082).

Revision ID: 0030
Revises: 0029
"""

from pathlib import Path

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = Path(__file__).resolve().parents[1] / "sql" / "0030_tickets_entree.sql"
    op.execute(sql.read_text(encoding="utf-8"))


def downgrade() -> None:
    raise NotImplementedError("restaurer une sauvegarde")
