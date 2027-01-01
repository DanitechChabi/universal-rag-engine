# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Ouverture des connecteurs avec leurs identifiants chiffrés (ADR-0012, ADR-0032).

Les identifiants d'une source (compte de service, jeton d'accès…) ne sont jamais dans sa
configuration : ils sont chiffrés par la clé maîtresse dans `secrets` (but ``source:<id>``)
et déchiffrés seulement au moment d'ouvrir le connecteur, en mémoire.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection
from urag_connectors_base import BaseConnector, load_connector_class

_BOX: Any = None  # SecretBox de l'installation, fixé au démarrage de l'API et du worker


def personal_sql(alias: str = "s") -> str:
    """Condition SQL « source personnelle » : dépôt « Mes documents » ou compte connecté par une personne
    (Drive, boîte mail, Nextcloud ; ``mode = personal``). Ses titres ne sont montrés qu'à son propriétaire."""
    return f"({alias}.kind = 'user_upload' OR coalesce({alias}.config->>'mode', '') = 'personal')"


def is_personal(kind: str, config: dict[str, Any] | None) -> bool:
    return kind == "user_upload" or str((config or {}).get("mode") or "") == "personal"


def configure_secrets(box: Any) -> None:
    global _BOX
    _BOX = box


def secret_purpose(source_id: uuid.UUID | str) -> str:
    return f"source:{source_id}"


def store_source_secret(conn: Connection, org_id: uuid.UUID, source_id: uuid.UUID, value: dict[str, Any]) -> uuid.UUID:
    """Chiffre et enregistre les identifiants (remplace les précédents)."""
    if _BOX is None:
        raise RuntimeError("clé maîtresse absente : impossible d'enregistrer des identifiants")
    nonce, ciphertext = _BOX.encrypt(org_id, secret_purpose(source_id), json.dumps(value).encode())
    old = conn.execute(text("SELECT secret_id FROM sources WHERE id = :s"), {"s": source_id}).scalar()
    new = conn.execute(
        text("""INSERT INTO secrets (org_id, purpose, key_version, nonce, ciphertext)
                VALUES (:o, :p, :v, :n, :c) RETURNING id"""),
        {"o": org_id, "p": secret_purpose(source_id), "v": _BOX.key_version, "n": nonce, "c": ciphertext},
    ).scalar_one()
    conn.execute(text("UPDATE sources SET secret_id = :n WHERE id = :s"), {"n": new, "s": source_id})
    if old is not None:
        conn.execute(text("DELETE FROM secrets WHERE id = :o"), {"o": old})
    return new


def load_source_secret(
    conn: Connection, org_id: uuid.UUID, source_id: uuid.UUID, secret_id: uuid.UUID | None
) -> dict[str, Any]:
    if secret_id is None or _BOX is None:
        return {}
    row = conn.execute(text("SELECT nonce, ciphertext FROM secrets WHERE id = :i"), {"i": secret_id}).first()
    if row is None:
        return {}
    return json.loads(_BOX.decrypt(org_id, secret_purpose(source_id), row.nonce, row.ciphertext))


def open_connector(
    conn: Connection,
    org_id: uuid.UUID,
    source_id: uuid.UUID,
    kind: str,
    config: dict[str, Any],
    secret_id: uuid.UUID | None = None,
) -> BaseConnector:
    """Instancie le connecteur de la source avec sa configuration et ses identifiants déchiffrés."""
    cls = load_connector_class(kind)
    secrets = load_source_secret(conn, org_id, source_id, secret_id)
    connector = cls(dict(config), secrets) if secrets else cls(dict(config))
    connector.refresh_secrets = _refresher(conn.engine, org_id, source_id)
    return connector


def _refresher(engine: Any, org_id: uuid.UUID, source_id: uuid.UUID) -> Any:
    """Renouvellement d'identifiants sous verrou, enregistré dans une transaction à part (ADR-0085) :
    le nouveau jeton est sauvegardé même si la transaction de l'appelant est ensuite annulée, et deux
    processus ne renouvellent jamais le même jeton en même temps."""

    def run(update: Any) -> dict[str, Any]:
        with engine.begin() as c:
            c.execute(text("SELECT set_config('urag.org_id', :o, true)"), {"o": str(org_id)})
            c.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"source-secret:{source_id}"})
            secret_id = c.execute(text("SELECT secret_id FROM sources WHERE id = :s"), {"s": source_id}).scalar()
            current = load_source_secret(c, org_id, source_id, secret_id) or {}
            new = update(dict(current))
            if new != current:
                store_source_secret(c, org_id, source_id, new)
            return new

    return run


# Sur un ordinateur personnel, les dossiers sont relus tout seuls : un nouveau papier dans Téléchargements doit être
# retrouvable quelques minutes plus tard, sans que personne n'ait à « synchroniser » (ADR-0095). Une liste
# identique à la précédente ne coûte qu'un parcours du dossier.
DESKTOP_SYNC_MINUTES = 3
