# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Exports : reconstitutions (ADR-0046) écrites en toutes lettres."""

from urag_api.export import readable


def test_exports_lisibles():
    assert readable("Le dossier ⟦transmis au⟧ service, le ⟦illisible⟧ [1].") == (
        "Le dossier [reconstitué : transmis au] service, le [illisible] [1]."
    )
