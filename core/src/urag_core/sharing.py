# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Pages partagées par un lien (ADR-0101).

La page est chiffrée ici (AES-GCM, une clé par lien) puis confiée à l'hébergement d'Archivexa, qui ne voit qu'un
texte illisible : la clé n'est que dans le lien, après « # », partie que les navigateurs n'envoient à aucun serveur.

Un lien ne survit pas aux droits qui l'ont permis. ``review`` passe régulièrement (worker) et arrête celui dont
l'auteur n'a plus son compte, plus le droit de partager, ou plus accès à l'un des documents de la page ; elle efface
aussi les pages arrivées à leur date de fin. Un arrêt demandé sans réseau est repris au passage suivant.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import Connection, text

from .ai.catalog import provider_secret_purpose, read_secret
from .ai.online import PROVIDER_NAME, gateway_url
from .audit import record
from .permissions import AccessScope

log = logging.getLogger("urag.sharing")

SETTING = "sharing"
WHO = ("personne", "admins", "tous")
DEFAULT_WHO = "admins"
DAYS = (7, 30, 90, 365)
MAX_BYTES = 2_000_000
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class ShareError(Exception):
    """Refus de l'hébergement ; ``public`` : phrase montrée telle quelle, ``gone`` : lien déjà arrêté là-bas."""

    def __init__(self, public: str, gone: bool = False) -> None:
        super().__init__(public)
        self.public = public
        self.gone = gone


# --------------------------------------------------------------------- chiffrement


def _base58(raw: bytes) -> str:
    """Sans « - », « _ » ni « 0OIl » : rien qu'une messagerie coupe ou qu'une personne confonde."""
    n, out = int.from_bytes(raw), ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    return out or "1"


def new_key() -> bytes:
    return AESGCM.generate_key(bit_length=128)


def seal(key: bytes, title: str, page: bytes) -> str:
    clear = json.dumps({"v": 1, "titre": title, "html": page.decode("utf-8")}, ensure_ascii=False).encode("utf-8")
    nonce = os.urandom(12)
    return base64.urlsafe_b64encode(nonce + AESGCM(key).encrypt(nonce, clear, None)).decode().rstrip("=")


def link(site: str, remote_id: str, key: bytes) -> str:
    return f"{site.rstrip('/')}/{remote_id}#{_base58(key)}"


def fingerprint(title: str, page: bytes) -> bytes:
    return hashlib.sha256(title.encode("utf-8") + b"\0" + page).digest()


# --------------------------------------------------------------------- hébergement


@dataclass
class ShareHost:
    """Service d'hébergement d'Archivexa (passerelle), avec le jeton de l'installation."""

    base_url: str
    token: str | None = None
    transport: Any = None  # tests seulement

    def _call(self, method: str, path: str, body: dict | None = None, manage: str | None = None) -> dict:
        headers = {"authorization": f"Bearer {self.token}"} if self.token else {}
        if manage:
            headers["x-ragoria-gestion"] = manage
        try:
            with httpx.Client(transport=self.transport, timeout=30.0) as client:
                r = client.request(method, f"{self.base_url}/partages{path}", headers=headers, json=body)
        except httpx.HTTPError as e:
            raise ShareError(
                "Le service de partage ne répond pas. Vérifiez la connexion à Internet, puis réessayez."
            ) from e
        if r.status_code == 204:
            return {}
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code >= 400 or not isinstance(data, dict):
            said = data.get("error") if isinstance(data, dict) else None
            message = said.get("message") if isinstance(said, dict) else None
            raise ShareError(
                str(message)[:300]
                if message
                else "Le service de partage n'a pas pu répondre. Réessayez dans un instant.",
                gone=isinstance(said, dict) and said.get("code") in ("inconnu", "fin", "arrete", "retire"),
            )
        return data

    def create(self, content: str, days: int) -> tuple[str, str, datetime]:
        d = self._call("POST", "", {"contenu": content, "jours": days})
        try:
            return str(d["id"]), str(d["gestion"]), datetime.fromtimestamp(int(d["fin"]), UTC)
        except (KeyError, TypeError, ValueError) as e:
            raise ShareError("Réponse du service de partage invalide.") from e

    def update(self, remote_id: str, manage: str, content: str | None = None, days: int | None = None) -> datetime:
        body = {**({"contenu": content} if content else {}), **({"jours": days} if days else {})}
        d = self._call("PUT", f"/{remote_id}", body, manage)
        try:
            return datetime.fromtimestamp(int(d["fin"]), UTC)
        except (KeyError, TypeError, ValueError) as e:
            raise ShareError("Réponse du service de partage invalide.") from e

    def stop(self, remote_id: str, manage: str) -> None:
        self._call("DELETE", f"/{remote_id}", None, manage)


def host_for(conn: Connection, org_id: uuid.UUID, box, transport: Any = None) -> ShareHost:
    """Hébergement avec le jeton que l'installation possède déjà auprès d'Archivexa (essai ou licence)."""
    row = conn.execute(
        text(
            "SELECT id, endpoint, secret_id FROM ai_providers WHERE org_id = :o AND name = :n AND locality = 'external'"
        ),
        {"o": org_id, "n": PROVIDER_NAME},
    ).first()
    if row is None or not row.endpoint:
        return ShareHost(gateway_url(), None, transport)
    try:
        token = read_secret(conn, box, org_id, row.secret_id, provider_secret_purpose(row.id))
    except InvalidTag:
        token = None  # l'hébergement répondra que Ragoria n'est pas reconnu
    return ShareHost(row.endpoint.rstrip("/"), token, transport)


# --------------------------------------------------------------------- droits


def who_may_share(conn: Connection, org_id: uuid.UUID) -> str:
    value = conn.execute(
        text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": SETTING}
    ).scalar_one_or_none()
    who = value.get("qui") if isinstance(value, dict) else None
    return who if who in WHO else DEFAULT_WHO


def allowed(who: str, roles: frozenset[str] | set[str]) -> bool:
    if who == "personne":
        return False
    if roles & {"org_admin", "super_admin"}:
        return True
    return who == "tous" and bool(roles & {"user", "doc_admin"})


def lost_documents(conn: Connection, org_id: uuid.UUID, user_id: uuid.UUID, documents: list[dict]) -> bool:
    """Un des documents de la page n'est plus lisible par son auteur (droit retiré, document supprimé ou exclu)."""
    ids = sorted({str(d.get("document")) for d in documents if d.get("document")})
    if not ids:
        return False
    scope = AccessScope.for_user(conn, org_id, user_id)
    seen = conn.execute(
        text("""SELECT count(*) FROM documents d WHERE d.id = ANY(CAST(:ids AS uuid[]))
                AND urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[]))
                AND d.acl_status = 'complete' AND d.deleted_at IS NULL AND NOT d.excluded"""),
        {"ids": ids, "keys": list(scope.keys)},
    ).scalar_one()
    return seen < len(ids)


# --------------------------------------------------------------------- clés gardées


def _purpose(share_id: uuid.UUID | str) -> str:
    return f"share:{share_id}"


def keep_keys(conn: Connection, box, org_id: uuid.UUID, share_id: uuid.UUID, key: bytes, manage: str) -> uuid.UUID:
    value = json.dumps({"cle": key.hex(), "gestion": manage}).encode()
    nonce, ciphertext = box.encrypt(org_id, _purpose(share_id), value)
    return conn.execute(
        text("""INSERT INTO secrets (org_id, purpose, key_version, nonce, ciphertext)
                VALUES (:o, :p, :v, :n, :c) RETURNING id"""),
        {"o": org_id, "p": _purpose(share_id), "v": box.key_version, "n": nonce, "c": ciphertext},
    ).scalar_one()


def read_keys(conn: Connection, box, org_id: uuid.UUID, share_id, secret_id) -> tuple[bytes, str] | None:
    try:
        raw = read_secret(conn, box, org_id, secret_id, _purpose(share_id))
    except InvalidTag:  # sauvegarde restaurée avec une autre clé maîtresse
        raw = None
    if raw is None:
        return None
    d = json.loads(raw)
    return bytes.fromhex(d["cle"]), d["gestion"]


# --------------------------------------------------------------------- arrêt


def stop(db, box, org_id: uuid.UUID, share_id: uuid.UUID, reason: str, actor: uuid.UUID | None = None,
         transport: Any = None) -> bool:  # fmt: skip
    """Arrête un lien : la raison est gardée d'abord, la page effacée ensuite. ``False`` : l'hébergement ne répond
    pas ; l'arrêt reste demandé et ``review`` le reprend."""
    with db.org(org_id) as conn:
        row = conn.execute(
            text("""UPDATE shared_pages SET stop_reason = coalesce(stop_reason, :r) WHERE id = :s AND stopped_at IS NULL
                    RETURNING remote_id, secret_id, stop_reason"""),
            {"r": reason, "s": share_id},
        ).first()
        if row is None:
            return True
        keys = read_keys(conn, box, org_id, share_id, row.secret_id)
        host = host_for(conn, org_id, box, transport)
    if (
        keys is None
    ):  # clé maîtresse changée : le lien reste ouvert là-bas jusqu'à sa date de fin, on ne dit pas « arrêté »
        log.error("clé de gestion du lien %s illisible", share_id)
        return False
    try:
        host.stop(row.remote_id, keys[1])
    except ShareError as e:
        if not e.gone:  # déjà fermé là-bas : rien de plus à faire
            log.warning("arrêt d'un lien à reprendre : %s", e.public)
            return False
    with db.org(org_id) as conn:
        conn.execute(
            text("UPDATE shared_pages SET stopped_at = now(), secret_id = NULL WHERE id = :s"), {"s": share_id}
        )
        if row.secret_id:
            conn.execute(text("DELETE FROM secrets WHERE id = :s"), {"s": row.secret_id})
        record(conn, org_id, "share.stop", actor=actor, target_type="share", target_id=str(share_id),
               details={"raison": row.stop_reason})  # fmt: skip
    return True


def review(db, box, org_id: uuid.UUID, enabled: bool = True, transport: Any = None) -> int:
    """Revoit les liens ouverts d'une organisation ; renvoie le nombre de liens arrêtés."""
    with db.org(org_id) as conn:
        who = who_may_share(conn, org_id) if enabled else "personne"
        rows = conn.execute(
            text("""SELECT s.id, s.user_id, s.documents, s.stop_reason, s.expires_at <= now() AS ended,
                           u.status::text AS status,
                           (SELECT coalesce(array_agg(r.role::text), '{}') FROM user_roles r
                            WHERE r.user_id = u.id) AS roles
                    FROM shared_pages s JOIN users u ON u.id = s.user_id
                    WHERE s.stopped_at IS NULL ORDER BY s.created_at""")
        ).all()
        todo = []
        for r in rows:
            reason = r.stop_reason or ("fin" if r.ended else None)
            if reason is None and r.status != "active":
                reason = "compte"
            if reason is None and not allowed(who, set(r.roles)):
                reason = "regle"
            if reason is None and lost_documents(conn, org_id, r.user_id, r.documents):
                reason = "document"
            if reason:
                todo.append((r.id, reason))
    return sum(stop(db, box, org_id, sid, reason, transport=transport) for sid, reason in todo)
