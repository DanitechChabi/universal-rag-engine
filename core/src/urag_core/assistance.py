# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Assistance (ADR-0136) : l'état technique de l'installation, envoyé à l'équipe Ragoria avec l'accord de
l'administrateur, et les demandes qu'il lui écrit depuis l'application.

Sans accord, rien ne part. Ce qui part est exactement ce que ``state`` prépare, et l'écran le montre avant l'envoi :
des nombres, des codes, des noms de logiciels. Jamais un document, un nom de fichier, une question, une adresse ni un
nom de personne. La passerelle tient la même liste de son côté et jette tout le reste.

Une raison d'échec est une phrase, qui peut citer un fichier : c'est son code qui part (``motifs.reason``).
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import platform
import re
import shutil
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from cryptography.exceptions import InvalidTag
from sqlalchemy import Connection, text

from . import __version__
from .ai import DataKind, online
from .ai.catalog import provider_secret_purpose, read_secret
from .audit import record
from .licensing import state_from
from .memoire import free_memory, total_memory
from .motifs import reason
from .rag import load_policy, org_setting

log = logging.getLogger("urag.assistance")

SETTING = "assistance"
REQUESTS = "assistance.demandes"
INSTALLATION = "installation"
PURPOSE = "assistance"
EVERY = timedelta(hours=6)  # sans rien de nouveau ; un changement part au contrôle suivant
REQUESTS_KEPT = 20
TIMEOUT_S = 20.0
STARTED = datetime.now(UTC)  # démarrage de ce programme
GO = 1024**3


class AssistanceError(Exception):
    """Refus ou silence de l'équipe ; ``public`` : phrase montrée telle quelle, ``field`` : champ à corriger."""

    def __init__(self, public: str, status: int = 503, field: str | None = None) -> None:
        super().__init__(public)
        self.public, self.status, self.field = public, status, field


# --------------------------------------------------------------------- l'ordinateur


def system_name() -> str:
    if sys.platform == "win32":
        v = sys.getwindowsversion()  # type: ignore[attr-defined]
        edition = "Server" if v.product_type != 1 else "11" if v.build >= 22000 else str(v.major)
        return f"Windows {edition} ({v.build})"
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except OSError:
        return platform.system()


def _go(octets: int | None) -> float | None:
    return round(octets / GO, 1) if octets else None


def free_disk(folder: Path) -> int | None:
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


_TABLET = re.compile(r"iPad|Tablet|\bAndroid\b(?!.*Mobile)")
_PHONE = re.compile(r"iPhone|\bAndroid\b.*Mobile")
_SYSTEMS = (
    ("iPhone", r"iPhone"), ("iPad", r"iPad"), ("Android", r"Android (\d+)"), ("Android", r"Android"),
    ("Windows", r"Windows"), ("macOS", r"Mac OS X|Macintosh"), ("ChromeOS", r"CrOS"), ("Linux", r"Linux"),
)  # fmt: skip
_BROWSERS = (("Edge", r"Edg"), ("Opera", r"OPR/"), ("Samsung", r"SamsungBrowser"), ("Firefox", r"Firefox|FxiOS"),
             ("Chrome", r"Chrome|CriOS"), ("Safari", r"Safari"))  # fmt: skip


def device(agent: str | None) -> tuple[str, str]:
    """Appareil et logiciel d'une session, d'après le navigateur : (« telephone », « Android 14, Chrome »).
    L'application Android de Ragoria donne sa version : on sait ainsi sur quels téléphones elle est installée."""
    agent = agent or ""
    kind = "tablette" if _TABLET.search(agent) else "telephone" if _PHONE.search(agent) else "ordinateur"
    system = ""
    for name, pattern in _SYSTEMS:
        if found := re.search(pattern, agent):
            system = f"{name} {found[1]}" if found.lastindex else name
            break
    app = re.search(r"RagoriaAndroid/(\d+(?:\.\d+){1,3})", agent)
    browser = f"Ragoria {app[1]}" if app else next((name for name, x in _BROWSERS if re.search(x, agent)), "")
    return kind, ", ".join(x for x in (system, browser) if x)[:40]


# --------------------------------------------------------------------- l'état, prêt à être montré puis envoyé


@dataclass(frozen=True)
class Surroundings:
    """Ce que le programme qui prépare l'état voit autour de la base."""

    folder: Path  # un dossier du disque où Ragoria range ses données
    lost: int | None  # documents absents de l'index ; ``None`` : la recherche ne répond pas
    local_ai: Any = None  # IA de cet ordinateur (``urag_desktop.local_ai.LocalAI``), application Windows
    server_model: str | None = None  # modèle de l'installation, sur un serveur sans modèle déclaré


def _piece(name: str, etat: str, code: str | None = None) -> dict:
    return {"piece": name, "etat": etat, "code": f"{name}.{code}" if code else None}


def _trial(token: str | None) -> dict:
    """Contenu d'un jeton d'essai (identifiant d'installation ``i``, fin ``exp``) ; vide si ce n'en est pas un."""
    try:
        kind, data, _ = (token or "").split(".")
        read = json.loads(base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))) if kind == "essai" else {}
    except ValueError:
        return {}
    return read if isinstance(read, dict) else {}


def _trial_token(conn: Connection, org_id: uuid.UUID, box) -> str | None:
    row = conn.execute(
        text("SELECT id, secret_id FROM ai_providers WHERE org_id = :o AND name = :n"),
        {"o": org_id, "n": online.PROVIDER_NAME},
    ).first()
    try:
        return read_secret(conn, box, org_id, row.secret_id, provider_secret_purpose(row.id)) if row else None
    except InvalidTag:  # sauvegarde remise avec une autre clé maîtresse
        return None


def _licence(conn: Connection):
    return state_from(
        conn.execute(
            text("SELECT payload FROM licenses WHERE status = 'active' ORDER BY activated_at DESC LIMIT 1")
        ).first()
    )


def _ai(conn: Connection, org_id: uuid.UUID, box, around: Surroundings, licence) -> tuple[dict, list[dict]]:
    """Quelle IA répond, et l'état de chacune."""
    rows = conn.execute(
        text("""SELECT p.name AS provider, p.locality::text AS locality, p.enabled AND m.enabled AS used, m.available,
                       m.name FROM ai_models m JOIN ai_providers p ON p.id = m.provider_id
                WHERE m.purpose = 'chat' ORDER BY m.priority, m.name""")
    ).all()
    outside = load_policy(conn, org_id).allows_external({DataKind.QUESTION, DataKind.DOCUMENTS})
    used = [r for r in rows if r.used and (r.locality == "local" or outside)]
    first = next((r for r in used if r.available), None)
    mode, model = "aucune", None
    if first is not None:
        ours = first.provider == online.PROVIDER_NAME
        mode, model = "en_ligne" if ours else "locale" if first.locality == "local" else "compte", first.name
    elif not rows and around.server_model:
        mode, model = "locale", around.server_model
    return {"mode": mode, "modele": model}, [
        _piece("ia", "attention", "aucune") if mode == "aucune" else _piece("ia", "ok"),
        _online_piece(conn, org_id, box, used, licence),
        _local_piece(around, used, mode),
    ]


def _online_piece(conn: Connection, org_id: uuid.UUID, box, used: list, licence) -> dict:
    ours = next((r for r in used if r.provider == online.PROVIDER_NAME), None)
    if ours is None:
        return _piece("ia_en_ligne", "coupe")
    if licence.status == "expired":
        return _piece("ia_en_ligne", "attention", "licence_finie")
    if licence.status == "unlicensed":
        end = _trial(_trial_token(conn, org_id, box)).get("exp")
        if isinstance(end, int) and end < datetime.now(UTC).timestamp():
            return _piece("ia_en_ligne", "attention", "essai_termine")
    return _piece("ia_en_ligne", "ok") if ours.available else _piece("ia_en_ligne", "panne", "refusee")


def _local_piece(around: Surroundings, used: list, mode: str) -> dict:
    if around.local_ai is not None:  # application Windows : le moteur livré avec elle
        said = around.local_ai.status()
        if said["state"] == "ready":
            return _piece("ia_locale", "attention", "prudente") if said.get("careful") else _piece("ia_locale", "ok")
        if said["state"] == "error":
            return _piece("ia_locale", "panne", "erreur")
        return (
            _piece("ia_locale", "coupe")
            if said["state"] == "absent"
            else _piece("ia_locale", "attention", "installation")
        )
    here = next((r for r in used if r.locality == "local"), None)
    if here is not None:
        return _piece("ia_locale", "ok") if here.available else _piece("ia_locale", "panne", "injoignable")
    return _piece("ia_locale", "ok" if mode == "locale" else "coupe")


def _reading(conn: Connection) -> tuple[dict, dict]:
    """Lecture des documents : ce qui est lu, ce qui attend, et si rien n'avance plus."""
    n = conn.execute(
        text("""SELECT count(*) FILTER (WHERE status IN ('indexed', 'indexed_with_warning')) AS read,
                       (SELECT count(*) FROM jobs WHERE status IN ('queued', 'running')) AS pending,
                       (SELECT count(*) FROM jobs WHERE status = 'queued'
                          AND run_after < now() - interval '30 minutes') AS late,
                       (SELECT max(greatest(finished_at, heartbeat_at)) FROM jobs) AS last
                FROM documents WHERE deleted_at IS NULL""")
    ).one()
    # Au démarrage, les tâches de la veille attendent depuis longtemps : ce n'est pas une panne.
    half_hour_ago = datetime.now(UTC) - timedelta(minutes=30)
    stuck = n.late and half_hour_ago > STARTED and (n.last is None or n.last < half_hour_ago)
    return {"lus": n.read, "attente": n.pending}, _piece("lecture", "panne", "arretee") if stuck else _piece(
        "lecture", "ok"
    )


_TASKS = {"sync_source": "source", "fetch_library": "bibliotheque", "restore_vectors": "index"}


def _failures(conn: Connection) -> tuple[dict[str, int], list[dict]]:
    """Documents non lus par raison (tous), et ce qui a échoué ces sept jours : ``[{code, le, fois}]``."""
    unread: dict[str, int] = {}
    recent: dict[str, tuple[datetime, int]] = {}
    week = datetime.now(UTC) - timedelta(days=7)

    def note(code: str, at: datetime, times: int = 1) -> None:
        last, n = recent.get(code, (at, 0))
        recent[code] = (max(last, at), n + times)

    for r in conn.execute(
        text("SELECT status_detail, updated_at FROM documents WHERE status = 'failed' AND deleted_at IS NULL")
    ):
        code = reason(r.status_detail)
        unread[code] = unread.get(code, 0) + 1
        if r.updated_at > week:
            note(f"lecture.{code}", r.updated_at)
    for r in conn.execute(
        text("""SELECT kind, last_error, finished_at FROM jobs
                WHERE status = 'failed' AND finished_at > :w AND kind <> 'ingest_document'"""),
        {"w": week},
    ):
        note(f"{_TASKS.get(r.kind, 'tache')}.{reason(r.last_error)}", r.finished_at)
    for r in conn.execute(
        text("""SELECT details->>'motif' AS motif, max(created_at) AS last, count(*) AS n FROM audit_log
                WHERE action = 'ai.failed' AND created_at > :w GROUP BY 1"""),
        {"w": week},
    ):
        note(f"ia.{r.motif if re.fullmatch(r'[a-z_]{2,30}', r.motif or '') else 'autre'}", r.last, r.n)
    latest = sorted(recent.items(), key=lambda kv: kv[1][0], reverse=True)[:30]
    return unread, [{"code": c, "le": at.isoformat(), "fois": n} for c, (at, n) in latest]


def _sources(conn: Connection) -> tuple[dict[str, int], dict]:
    counts: dict[str, int] = {}
    trouble = None
    for r in conn.execute(
        text("SELECT kind::text AS kind, status::text AS status, last_sync_status AS last FROM sources WHERE enabled")
    ):
        counts[r.kind] = counts.get(r.kind, 0) + 1
        try:
            said = json.loads(r.last or "{}")
        except ValueError:
            said = {}
        if r.status == "error":
            trouble = "refusee"
        elif trouble is None and (said.get("waiting") or said.get("trouble") or said.get("error")):
            trouble = "injoignable" if said.get("waiting") else "interrompue"
    return counts, _piece("sources", "attention", trouble) if trouble else _piece(
        "sources", "ok" if counts else "coupe"
    )


def _backup(conn: Connection, documents: int) -> tuple[dict, dict]:
    row = conn.execute(
        text("""SELECT (SELECT max(coalesce(finished_at, started_at)) FROM backups
                        WHERE status IN ('succeeded', 'verified')) AS good,
                       (SELECT status FROM backups WHERE status IN ('succeeded', 'verified', 'failed')
                        ORDER BY coalesce(finished_at, started_at) DESC LIMIT 1) AS last""")
    ).one()
    etat = "echec" if row.last == "failed" else "ok" if row.good else "aucune"
    old = row.good is not None and row.good < datetime.now(UTC) - timedelta(days=10)
    piece = (
        _piece("sauvegarde", "panne", "echec") if etat == "echec"
        else _piece("sauvegarde", "attention", "ancienne") if old
        else _piece("sauvegarde", "attention", "aucune") if etat == "aucune" and documents
        else _piece("sauvegarde", "ok")
    )  # fmt: skip
    return {"derniere": row.good.isoformat() if row.good else None, "etat": etat}, piece


_RANK = (
    ("administrateur", {"org_admin", "super_admin"}), ("gestionnaire", {"doc_admin"}),
    ("auditeur", {"auditor"}), ("utilisateur", {"user"}),
)  # fmt: skip


def _sessions(conn: Connection) -> list[dict]:
    """Une ligne par personne et par appareil : son rôle, l'appareil, depuis quand, la dernière activité. Jamais qui."""
    rows = conn.execute(
        text("""SELECT s.user_id, min(s.created_at) AS since, max(s.created_at) AS seen,
                       (array_agg(s.user_agent ORDER BY s.created_at DESC))[1] AS agent,
                       (SELECT array_agg(r.role::text) FROM user_roles r WHERE r.user_id = s.user_id) AS roles
                FROM sessions s WHERE s.family_id IN (
                    SELECT family_id FROM sessions WHERE revoked_at IS NULL AND expires_at > now())
                GROUP BY s.user_id, s.family_id""")
    ).all()
    found: dict[tuple, dict] = {}
    for r in rows:
        kind, system = device(r.agent)
        role = next((name for name, roles in _RANK if roles & set(r.roles or ())), "utilisateur")
        line = found.setdefault(
            (r.user_id, kind, system),
            {"role": role, "appareil": kind, "systeme": system, "depuis": r.since, "vue": r.seen},
        )
        line["depuis"], line["vue"] = min(line["depuis"], r.since), max(line["vue"], r.seen)
    latest = sorted(found.values(), key=lambda x: x["vue"], reverse=True)[:50]
    return [{**x, "depuis": x["depuis"].isoformat(), "vue": x["vue"].isoformat()} for x in latest]


def state(conn: Connection, org_id: uuid.UUID, box, around: Surroundings) -> dict:
    """L'état technique, tel qu'il est montré à l'administrateur et tel qu'il part. Rien d'autre ne part."""
    kept = reading(conn, org_id)
    licence = _licence(conn)
    documents, reading_piece = _reading(conn)
    unread, errors = _failures(conn)
    sources, sources_piece = _sources(conn)
    backup, backup_piece = _backup(conn, documents["lus"])
    ai, ai_pieces = _ai(conn, org_id, box, around, licence)
    n = conn.execute(
        text("""SELECT (SELECT count(*) FROM users WHERE status = 'active') AS accounts,
                       (SELECT count(DISTINCT user_id) FROM sessions WHERE created_at > :w) AS active,
                       (SELECT count(*) FROM messages WHERE role = 'user' AND created_at > :w) AS asked,
                       (SELECT count(*) FROM messages WHERE role = 'assistant' AND insufficient
                          AND created_at > :w) AS unanswered,
                       (SELECT created_at FROM organizations WHERE id = :o) AS since"""),
        {"w": datetime.now(UTC) - timedelta(days=7), "o": org_id},
    ).one()
    disk, memory = free_disk(around.folder), free_memory()
    search = (
        _piece("recherche", "panne", "injoignable") if around.lost is None
        else _piece("recherche", "attention", "a_reparer") if around.lost
        else _piece("recherche", "ok")
    )  # fmt: skip
    return {
        "client": kept["client"],
        "poste": {
            "nom": kept["poste"],
            "forme": "windows" if sys.platform == "win32" else "serveur",
            "version": __version__,
            "systeme": system_name(),
            "coeurs": os.cpu_count(),
            "memoire_go": _go(total_memory()),
            "memoire_libre_go": _go(memory),
            "disque_libre_go": _go(disk),
            "installe": n.since.isoformat() if n.since else None,
            "demarre": STARTED.isoformat(),
        },
        "pieces": [
            _piece("base", "ok"),
            search,
            reading_piece,
            *ai_pieces,
            sources_piece,
            backup_piece,
            _piece("disque", "ok" if disk is None or disk >= 5 * GO else "panne" if disk < 2 * GO else "attention"),
            _piece("memoire", "ok" if memory is None or memory >= GO // 2 else "attention"),
        ],
        "documents": {**documents, "erreurs": unread, "sources": sources},
        "ia": {**ai, "questions_7j": n.asked, "sans_reponse_7j": n.unanswered},
        "sessions": _sessions(conn),
        "personnes": {"comptes": n.accounts, "actives_7j": n.active},
        "licence": {"numero": licence.license_id, "utilisateurs": licence.max_users, "fin": licence.expires_at},
        "sauvegarde": backup,
        "erreurs": errors,
    }


# --------------------------------------------------------------------- réglage


def reading(conn: Connection, org_id: uuid.UUID) -> dict:
    """Réglage de l'organisation. Fermé par défaut ; le nom proposé, celui de l'organisation, se change ou se vide."""
    kept = org_setting(conn, org_id, SETTING, None)
    kept = kept if isinstance(kept, dict) else {}
    name = kept.get("client")
    if name is None:
        name = conn.execute(text("SELECT name FROM organizations WHERE id = :o"), {"o": org_id}).scalar_one_or_none()
    return {**kept, "accord": kept.get("accord") is True, "client": name or "", "poste": kept.get("poste") or ""}


def _keep(conn: Connection, org_id: uuid.UUID, key: str = SETTING, **changes: Any) -> None:
    """Ne change que les champs donnés : l'écran et l'envoi régulier écrivent chacun les leurs."""
    conn.execute(
        text("""INSERT INTO settings (org_id, key, value) VALUES (:o, :k, CAST(:v AS jsonb))
                ON CONFLICT (org_id, key) DO UPDATE
                SET value = settings.value || EXCLUDED.value, updated_at = now()"""),
        {"o": org_id, "k": key, "v": json.dumps(changes)},
    )


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# --------------------------------------------------------------------- parler à l'équipe


@dataclass
class Office:
    """Le service client d'Archivexa, joint par la passerelle (``/v1/aide``)."""

    token: str
    installation: str
    transport: Any = None  # tests seulement

    def call(self, action: str, body: dict) -> dict:
        headers = {"authorization": f"Bearer {self.token}", "x-ragoria-installation": self.installation}
        try:
            with httpx.Client(transport=self.transport, timeout=TIMEOUT_S) as client:
                r = client.post(f"{online.gateway_url()}/aide/{action}", headers=headers, json=body)
        except httpx.HTTPError as e:
            raise AssistanceError(
                "L'équipe Ragoria est injoignable pour le moment. Vérifiez la connexion à Internet, puis réessayez."
            ) from e
        try:
            data = r.json()
        except ValueError:
            data = None
        if r.status_code != 200 or not isinstance(data, dict):
            said = data.get("message") if isinstance(data, dict) else None
            field = data.get("champ") if isinstance(data, dict) else None
            raise AssistanceError(
                str(said)[:300] if said else "Le service n'a pas pu répondre. Réessayez dans un instant.",
                r.status_code if r.status_code in (404, 409, 422, 429) else 503,
                field if isinstance(field, str) else None,
            )
        return data


def installation_id(conn: Connection, org_id: uuid.UUID, box) -> str:
    """Identifiant de l'installation, tiré au hasard à son premier lancement : le même avant et après l'achat."""
    kept = org_setting(conn, org_id, INSTALLATION, None)
    if isinstance(kept, dict) and kept.get("id"):
        return str(kept["id"])
    waiting = org_setting(conn, org_id, online.PENDING_KEY, None)
    found = _trial(_trial_token(conn, org_id, box)).get("i") or (waiting or {}).get("installation")
    found = str(found or uuid.uuid4()).lower()
    _keep(conn, org_id, INSTALLATION, id=found)
    return found


def _seal(box, org_id: uuid.UUID, value: str) -> dict:
    nonce, sealed = box.encrypt(org_id, PURPOSE, value.encode())
    return {"nonce": base64.b64encode(nonce).decode(), "scelle": base64.b64encode(sealed).decode()}


def _unseal(box, org_id: uuid.UUID, kept: dict) -> str | None:
    try:
        return box.decrypt(org_id, PURPOSE, base64.b64decode(kept["nonce"]), base64.b64decode(kept["scelle"])).decode()
    except (InvalidTag, KeyError, ValueError, TypeError):
        return None


def office(db, box, org_id: uuid.UUID, transport: Any = None) -> Office:
    """De quoi parler à l'équipe : la licence, sinon le jeton d'essai de l'IA en ligne, même terminés (un client dont
    l'essai est fini a toujours le droit d'être aidé). Une installation qui n'a ni l'un ni l'autre se présente ici."""
    with db.org(org_id) as conn:
        installation = installation_id(conn, org_id, box)
        token = online.licence_token(conn, org_id) or _trial_token(conn, org_id, box)
        if token is None:
            token = _unseal(box, org_id, reading(conn, org_id).get("jeton") or {})
    if token is None:
        try:
            with httpx.Client(transport=transport, timeout=TIMEOUT_S) as client:
                token = online.request_trial(online.gateway_url(), installation, client)
        except RuntimeError as e:
            raise AssistanceError(
                "L'équipe Ragoria est injoignable pour le moment. Vérifiez la connexion à Internet, puis réessayez."
            ) from e
        with db.org(org_id) as conn:
            _keep(conn, org_id, jeton=_seal(box, org_id, token))
    return Office(token, installation, transport)


def _mark(payload: dict) -> str:
    """Ce qui va bien ou mal, réduit à une empreinte : l'état repart dès qu'elle change."""
    said = json.dumps([[p["piece"], p["etat"], p["code"]] for p in payload["pieces"]] + [payload["poste"]["version"]])
    return hashlib.sha256(said.encode()).hexdigest()[:16]


def send(db, box, org_id: uuid.UUID, around: Surroundings, transport: Any = None, payload: dict | None = None) -> dict:
    """Envoie l'état et rend le réglage à jour. Lève ``AssistanceError`` si l'équipe est injoignable."""
    with db.org(org_id) as conn:
        if not reading(conn, org_id)["accord"]:
            raise AssistanceError("Le partage de l'état n'est pas activé.", 409)
        payload = payload or state(conn, org_id, box, around)
    try:
        answer = office(db, box, org_id, transport).call("poste", {"accord": True, **payload})
    except AssistanceError as e:
        with db.org(org_id) as conn:
            _keep(conn, org_id, echec=_now(), cause=e.public)
        raise
    return _receive(db, box, org_id, answer, transport, envoye=_now(), echec=None, cause=None, empreinte=_mark(payload))


def _receive(db, box, org_id: uuid.UUID, answer: dict, transport: Any, **changes: Any) -> dict:
    """Garde le message que l'équipe a laissé. Déjà lu ici sans qu'elle l'ait su, il ne revient pas : on lui redit."""
    said = answer.get("message")
    said = said if isinstance(said, dict) and isinstance(said.get("texte"), str) else None
    with db.org(org_id) as conn:
        again = said is not None and said.get("le") == reading(conn, org_id).get("message_lu")
        new = None if again or said is None else {"le": said.get("le"), "texte": said["texte"][:1200]}
        _keep(conn, org_id, message=new, **changes)
        kept = reading(conn, org_id)
    if again:
        _tell(db, box, org_id, {"geste": "lu"}, transport)
    return kept


def _tell(db, box, org_id: uuid.UUID, body: dict, transport: Any = None) -> bool:
    try:
        office(db, box, org_id, transport).call("poste", body)
    except AssistanceError as e:
        log.info("équipe non prévenue pour l'instant : %s", e.public)
        return False
    return True


def read_message(db, box, org_id: uuid.UUID, transport: Any = None) -> None:
    with db.org(org_id) as conn:
        message = reading(conn, org_id).get("message")
        if not message:
            return
        _keep(conn, org_id, message=None, message_lu=message.get("le"))
    _tell(db, box, org_id, {"geste": "lu"}, transport)


def decide(
    db, box, org_id: uuid.UUID, agreed: bool, client: str, name: str, actor: uuid.UUID | None, transport: Any = None
) -> bool:
    """L'administrateur accepte, change les noms, ou retire son accord. Au retrait, tout ce que l'équipe gardait du
    poste est effacé ; ``False`` : elle est injoignable, l'effacement est repris jusqu'à ce qu'il aboutisse."""
    with db.org(org_id) as conn:
        before = reading(conn, org_id)
        if agreed:
            _keep(conn, org_id, accord=True, client=client, poste=name, a_retirer=False)
        else:
            known = before["accord"] or bool(before.get("a_retirer"))  # l'équipe a pu recevoir quelque chose
            _keep(conn, org_id, accord=False, client=client, poste=name, a_retirer=known, message=None, empreinte=None)
        if agreed != before["accord"]:
            record(conn, org_id, "assistance.on" if agreed else "assistance.off", actor=actor)
    return True if agreed else withdraw(db, box, org_id, transport)


def withdraw(db, box, org_id: uuid.UUID, transport: Any = None) -> bool:
    with db.org(org_id) as conn:
        if not reading(conn, org_id).get("a_retirer"):
            return True
    if not _tell(db, box, org_id, {"geste": "retirer"}, transport):
        return False
    with db.org(org_id) as conn:
        _keep(conn, org_id, a_retirer=False, envoye=None, echec=None, cause=None)
    return True


def turn(db, box, org_id: uuid.UUID, around: Callable[[], Surroundings], transport: Any = None) -> str | None:
    """Passage régulier : envoie si quelque chose a changé ou si le dernier envoi date. Renvoie ce qui a été fait."""
    with db.org(org_id) as conn:
        kept = reading(conn, org_id)
    if not kept["accord"]:
        return "retire" if kept.get("a_retirer") and withdraw(db, box, org_id, transport) else None
    seen = around()
    with db.org(org_id) as conn:
        payload = state(conn, org_id, box, seen)
    fresh = kept.get("envoye") and datetime.now(UTC) - datetime.fromisoformat(kept["envoye"]) < EVERY
    if fresh and not kept.get("echec") and _mark(payload) == kept.get("empreinte"):
        return None
    try:
        send(db, box, org_id, seen, transport, payload)
    except AssistanceError as e:
        log.info("état non envoyé : %s", e.public)
        return "echec"
    return "envoye"


# --------------------------------------------------------------------- écrire à l'équipe


CHECK_EVERY = timedelta(minutes=5)  # l'écran, lui, redemande toutes les dix minutes
WATCHED = 3  # demandes ouvertes regardées à chaque passage, les plus récentes


def requests_of(conn: Connection, org_id: uuid.UUID) -> list[dict]:
    """Demandes écrites depuis cette application, la plus récente d'abord, sans ce qui les ouvre. ``nouvelle`` :
    l'équipe a répondu, et personne ne l'a encore lu ici."""
    return [
        {
            **{k: x.get(k) for k in ("numero", "sujet", "cree", "limite", "etat")},
            "nouvelle": bool(x.get("reponse")) and x["reponse"] > (x.get("lue") or ""),
        }
        for x in _requests(conn, org_id)
    ]


def _requests(conn: Connection, org_id: uuid.UUID) -> list[dict]:
    kept = org_setting(conn, org_id, REQUESTS, None)
    items = kept.get("liste") if isinstance(kept, dict) else None
    return [x for x in items or [] if isinstance(x, dict) and x.get("numero")]


def write(db, box, org_id: uuid.UUID, body: dict, actor: uuid.UUID | None, transport: Any = None) -> dict:
    """Écrit à l'équipe. Ce qui ouvre la demande (son jeton) est gardé chiffré : on la suit d'ici, sans compte."""
    made = office(db, box, org_id, transport).call("demande", {**body, "langue": "fr"})
    if not made.get("numero") or not made.get("jeton"):
        raise AssistanceError("Réponse incomplète du service. Réessayez dans un instant.")
    line = {
        "numero": made["numero"], "sujet": body.get("sujet"), "cree": _now(), "limite": made.get("limite"),
        "etat": "recue", **_seal(box, org_id, str(made["jeton"])),
    }  # fmt: skip
    with db.org(org_id) as conn:
        _keep(conn, org_id, REQUESTS, liste=[line, *_requests(conn, org_id)][:REQUESTS_KEPT], verifie=None)
        record(conn, org_id, "assistance.request", actor=actor, target_type="request", target_id=line["numero"],
               details={"sujet": body.get("sujet")})  # fmt: skip
        return requests_of(conn, org_id)[0]


def follow(db, box, org_id: uuid.UUID, number: str, body: dict, transport: Any = None, read: bool = True) -> dict:
    """Lit une demande, y ajoute un message, dit si la réponse a suffi, la ferme ou l'efface. ``read`` : quelqu'un la
    regarde ; sinon, on ne fait que voir si l'équipe a répondu."""
    with db.org(org_id) as conn:
        line = next((x for x in _requests(conn, org_id) if x["numero"] == number), None)
    if line is None:
        raise AssistanceError("Cette demande n'a pas été écrite depuis cette installation.", 404)
    key = _unseal(box, org_id, line)
    try:
        seen = office(db, box, org_id, transport).call("suivre", {"numero": number, "jeton": key or "", **body})
    except AssistanceError as e:
        if e.status != 404:
            raise
        seen = {"efface": True}  # effacée là-bas, ou supprimée un an après le dernier échange
    with db.org(org_id) as conn:
        kept = []
        for x in _requests(conn, org_id):
            if x["numero"] != number:
                kept.append(x)
            elif not seen.get("efface"):
                answers = [e.get("le") for e in seen.get("echanges") or [] if e.get("de") == "equipe"]
                last = answers[-1] if answers else None
                kept.append({**x, "etat": seen.get("etat"), "reponse": last, "lue": last if read else x.get("lue")})
        _keep(conn, org_id, REQUESTS, liste=kept)
    return seen


def news(db, box, org_id: uuid.UUID, transport: Any = None) -> dict:
    """Ce que l'équipe a écrit et que personne n'a encore lu ici : ``message``, et ``reponses``, les demandes auxquelles
    elle a répondu. Elle n'est interrogée que s'il peut y avoir du nouveau : état partagé, ou demande ouverte."""
    with db.org(org_id) as conn:
        kept = reading(conn, org_id)
        known = bool(kept["accord"] and kept.get("envoye"))
        waiting = [x["numero"] for x in _requests(conn, org_id) if x.get("etat") != "close"][:WATCHED]
        checked = (org_setting(conn, org_id, REQUESTS, None) or {}).get("verifie")
        late = not checked or datetime.now(UTC) - datetime.fromisoformat(checked) >= CHECK_EVERY
        due = late and (known or bool(waiting))
        if due:
            _keep(conn, org_id, REQUESTS, verifie=_now())
    if due:
        try:
            if known:
                answer = office(db, box, org_id, transport).call("poste", {"geste": "message"})
                _receive(db, box, org_id, answer, transport)
            for number in waiting:
                follow(db, box, org_id, number, {}, transport, read=False)
        except AssistanceError as e:
            log.info("rien de nouveau connu : %s", e.public)  # injoignable : au prochain passage
    with db.org(org_id) as conn:
        return {
            "message": reading(conn, org_id).get("message"),
            "reponses": [x for x in requests_of(conn, org_id) if x["nouvelle"]],
        }
