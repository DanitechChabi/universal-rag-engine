"""Connecteur M-Files (ADR-0085).

Revision ID: 0033
Revises: 0031

Numéro 0033 : la branche de l'API publique utilise 0032. Si elle est fusionnée avant celle-ci,
remplacer ``down_revision`` par « 0032 » (une seule tête de migration).
"""

from pathlib import Path

from alembic import op

revision = "0033"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = Path(__file__).resolve().parents[1] / "sql" / "0033_source_mfiles.sql"
    op.execute(sql.read_text(encoding="utf-8"))


def downgrade() -> None:
    raise NotImplementedError("restaurer une sauvegarde")
