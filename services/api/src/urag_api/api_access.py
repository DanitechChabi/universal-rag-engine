# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Clés d'API (ADR-0084) : authentification, périmètre et portée.

Une clé appartient à une organisation et agit avec les droits d'un compte de cette organisation (le
« compte de la clé »), relus à chaque appel : un compte désactivé, un rôle retiré ou un accès supprimé
s'appliquent à l'appel suivant. La clé ne peut que restreindre ces droits :

- **espaces** : sans espace choisi, tous les espaces partagés du compte, jamais ses « Mes documents » ;
  avec des espaces, seulement ceux-là ;
- **permissions** : ``questions``, ``search``, ``documents:read``.

Seul le hachage SHA-256 de la clé est gardé ; elle n'est montrée qu'une fois.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import Connection, text
from urag_core.agents import NO_SOURCE, member_space_ids
from urag_core.api_plans import KEY_PREFIX, Plan
from urag_core.permissions import AccessScope

CAN_ASK = ("user", "doc_admin", "org_admin")
DOC_ADMIN = ("doc_admin", "org_admin", "super_admin")
TOUCH_EVERY = timedelta(minutes=1)


def new_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(30)


def key_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


@dataclass(frozen=True)
class ApiKey:
    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    prefix: str
    account_id: uuid.UUID
    space_ids: tuple[uuid.UUID, ...]
    scopes: frozenset[str]
    expires_at: datetime | None
    plan: Plan
    roles: frozenset[str]

    def allows(self, scope: str) -> bool:
        return scope in self.scopes


def load_key(conn: Connection, key_id: uuid.UUID):
    """Clé active avec l'état de son compte (``None`` si révoquée, expirée ou compte inactif)."""
    return conn.execute(
        text("""SELECT k.id, k.org_id, k.name, k.prefix, k.account_id, k.space_ids, k.scopes, k.expires_at,
                       k.last_used_at, u.status::text AS account_status,
                       coalesce(array_agg(r.role::text) FILTER (WHERE r.role IS NOT NULL), '{}') AS roles
                FROM api_keys k JOIN users u ON u.id = k.account_id
                LEFT JOIN user_roles r ON r.user_id = u.id
                WHERE k.id = :k AND k.revoked_at IS NULL AND (k.expires_at IS NULL OR k.expires_at > now())
                GROUP BY k.id, u.status"""),
        {"k": key_id},
    ).first()


def touch(conn: Connection, key_id: uuid.UUID, last_used_at: datetime | None) -> None:
    if last_used_at is None or last_used_at < datetime.now(UTC) - TOUCH_EVERY:
        conn.execute(text("UPDATE api_keys SET last_used_at = now() WHERE id = :k"), {"k": key_id})


def allowed_spaces(conn: Connection, account_id: uuid.UUID, roles: frozenset[str] | set[str]) -> dict[uuid.UUID, str]:
    """Espaces partagés que le compte peut ouvrir (membre, ou administrateur des documents) ; jamais un
    espace « Mes documents »."""
    if set(roles) & set(DOC_ADMIN):
        rows = conn.execute(text("SELECT id, name FROM spaces WHERE kind <> 'personnel'")).all()
    else:
        members = [str(x) for x in member_space_ids(conn, account_id)]
        rows = conn.execute(
            text("SELECT id, name FROM spaces WHERE kind <> 'personnel' AND id = ANY(CAST(:s AS uuid[]))"),
            {"s": members},
        ).all()
    return {r.id: r.name for r in rows}


def key_sources(conn: Connection, space_ids: tuple[uuid.UUID, ...] | list[uuid.UUID]) -> set[uuid.UUID]:
    """Sources que la clé peut interroger : celles de ses espaces, ou de tous les espaces partagés."""
    if space_ids:
        rows = conn.execute(
            text("""SELECT s.id FROM sources s JOIN spaces sp ON sp.id = s.space_id
                    WHERE sp.kind <> 'personnel' AND s.space_id = ANY(CAST(:s AS uuid[]))"""),
            {"s": [str(x) for x in space_ids]},
        )
    else:
        rows = conn.execute(
            text("SELECT s.id FROM sources s JOIN spaces sp ON sp.id = s.space_id WHERE sp.kind <> 'personnel'")
        )
    return set(rows.scalars())


def as_filter(sources: set[uuid.UUID]) -> tuple[uuid.UUID, ...]:
    """Liste de sources pour ``SearchFilters`` : un ensemble vide devient le filtre impossible (une liste
    vide voudrait dire « aucune restriction »)."""
    return tuple(sorted(sources)) if sources else (NO_SOURCE,)


VISIBLE_DOCS = """d.deleted_at IS NULL AND NOT d.excluded AND d.acl_status = 'complete'
    AND urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[]))
    AND d.source_id = ANY(CAST(:sources AS uuid[]))"""


def reach(conn: Connection, org_id: uuid.UUID, account_id: uuid.UUID, roles, space_ids: list[uuid.UUID]) -> dict:
    """Portée d'une clé, avant de la confier : espaces et nombre de documents qu'elle pourra lire.
    Des nombres et des noms d'espaces seulement, jamais de titre de document."""
    spaces = allowed_spaces(conn, account_id, roles)
    if space_ids:
        chosen = {s: spaces[s] for s in space_ids if s in spaces}
        sources = key_sources(conn, list(chosen)) if chosen else set()
    else:  # tous les espaces partagés ; les droits du compte font le reste
        chosen, sources = spaces, key_sources(conn, [])
    scope = AccessScope.for_user(conn, org_id, account_id)
    documents = ready = 0
    if sources and scope.keys:
        row = conn.execute(
            text(f"""SELECT count(*) AS total,
                            count(*) FILTER (WHERE d.status::text IN ('indexed', 'indexed_with_warning')) AS ready
                     FROM documents d WHERE {VISIBLE_DOCS}"""),
            {"keys": list(scope.keys), "sources": [str(s) for s in sources]},
        ).one()
        documents, ready = row.total, row.ready
    return {
        "spaces": [{"id": str(k), "name": v} for k, v in sorted(chosen.items(), key=lambda kv: kv[1].lower())],
        "documents": documents,
        "ready": ready,
        "personal_included": False,
    }


def wider_than(
    conn: Connection, org_id: uuid.UUID, account_id: uuid.UUID, creator_id: uuid.UUID, space_ids: list[uuid.UUID]
) -> int:
    """Documents que la clé lirait au nom de ``account_id`` et que ``creator_id`` ne peut pas lire lui-même.
    Une clé ne sert jamais à contourner les droits de la personne qui la crée : au-delà de zéro, refus."""
    if account_id == creator_id:
        return 0
    sources = key_sources(conn, space_ids)
    if not sources:
        return 0
    theirs = AccessScope.for_user(conn, org_id, account_id)
    mine = AccessScope.for_user(conn, org_id, creator_id)
    if not theirs.keys:
        return 0
    return conn.execute(
        text(f"""SELECT count(*) FROM documents d WHERE {VISIBLE_DOCS}
                 AND NOT urag_doc_visible(d.access_keys, d.deny_keys, CAST(:mine AS text[]))"""),
        {"keys": list(theirs.keys), "mine": list(mine.keys), "sources": [str(s) for s in sources]},
    ).scalar_one()
