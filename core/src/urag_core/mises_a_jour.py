# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Les versions de Ragoria (ADR-0141) : ce qui change dans celle-ci, et s'il en existe une plus récente.

Le site d'Archivexa est interrogé au plus une fois par jour, sans rien lui dire de l'installation. Il répond par un
numéro, une taille et quelques phrases, qui ne sont montrées que comme du texte. L'adresse du fichier n'est jamais
reprise de sa réponse : elle est reconstruite ici, vers le dépôt public de téléchargement.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from importlib import resources
from typing import Any

import httpx
from sqlalchemy import Connection, text

from . import __version__
from .rag import merge_setting, org_setting

log = logging.getLogger("urag.mises_a_jour")

SETTING = "mises_a_jour"
EVERY = timedelta(hours=24)
AGAIN = timedelta(hours=1)  # après un essai sans réponse
TIMEOUT_S = 8.0
FILE = "https://github.com/DanitechChabi/ragoria-telechargements/releases/download/v{0}/Ragoria_{0}_x64-setup.exe"
NUMBER = re.compile(r"\d{1,4}\.\d{1,4}\.\d{1,4}")
POINTS, LENGTH = 6, 200


class Unreachable(Exception):
    """Le site ne répond pas, ou pas comme prévu."""


def rank(version: str) -> tuple[int, ...]:
    return tuple(map(int, version.split(".")))


def changes(admin: bool = True) -> list[str]:
    """Ce que cette version apporte, en phrases courtes (``nouveautes.json``) ; ce qui ne sert qu'à l'administrateur
    n'est dit qu'à lui."""
    said = json.loads(resources.files("urag_core").joinpath("nouveautes.json").read_text("utf-8")).get(__version__, {})
    return [*said.get("tous", []), *(said.get("administrateur", []) if admin else [])]


# --------------------------------------------------------------------- une version plus récente


def ask(site: str, transport: Any = None) -> dict | None:
    """Dernière version proposée ; ``None`` : aucune en ligne. Ce qui n'a pas la forme attendue est refusé."""
    try:
        with httpx.Client(transport=transport, timeout=TIMEOUT_S) as client:
            r = client.get(f"{site.rstrip('/')}/api/telechargement")
            r.raise_for_status()
            offered = r.json().get("windows")
        if not offered:
            return None
        number, size, points = offered["version"], offered["taille"], offered.get("nouveautes")
        if not NUMBER.fullmatch(number) or not isinstance(size, int) or size <= 0:
            raise ValueError("version illisible")
    except (httpx.HTTPError, ValueError, AttributeError, KeyError, TypeError) as e:
        raise Unreachable(str(e)) from e
    points = [" ".join(p.split())[:LENGTH] for p in points or () if isinstance(p, str) and p.strip()]
    return {"version": number, "taille": size, "nouveautes": points[:POINTS]}


def check(db, org_id: uuid.UUID, site: str, transport: Any = None) -> None:
    """Demande au site, et garde sa réponse : elle s'affiche ensuite même sans connexion."""
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with db.org(org_id) as conn:
        merge_setting(conn, org_id, SETTING, essaye=now)
    offered = ask(site, transport)
    with db.org(org_id) as conn:
        merge_setting(conn, org_id, SETTING, verifie=now, derniere=offered)


def due(kept: dict) -> bool:
    def older(key: str, than: timedelta) -> bool:
        return not kept.get(key) or datetime.now(UTC) - datetime.fromisoformat(kept[key]) > than

    return kept.get("prevenir") is not False and older("verifie", EVERY) and older("essaye", AGAIN)


def following(kept: dict) -> dict | None:
    """La version plus récente que celle-ci, et l'adresse de son installateur."""
    offered = kept.get("derniere")
    if not isinstance(offered, dict) or rank(offered["version"]) <= rank(__version__):
        return None
    return {**offered, "lien": FILE.format(offered["version"])}


# --------------------------------------------------------------------- cette version


def reading(conn: Connection, org_id: uuid.UUID) -> dict:
    kept = org_setting(conn, org_id, SETTING, None)
    return kept if isinstance(kept, dict) else {}


def arrived(conn: Connection, org_id: uuid.UUID) -> bool:
    """Vrai si Ragoria a été mis à jour vers cette version ; faux s'il a été installé à neuf avec elle. Les versions
    d'avant la 0.5.0 ne notaient rien : un espace créé depuis plus d'un jour les a forcément connues."""
    kept = reading(conn, org_id)
    if kept.get("ici") != __version__:
        before = kept.get("ici")
        if before is None:
            old = conn.execute(
                text("SELECT created_at < now() - interval '1 day' FROM organizations WHERE id = :o"), {"o": org_id}
            ).scalar_one_or_none()
            before = "inconnue" if old else ""
        merge_setting(conn, org_id, SETTING, ici=__version__, avant=before)
        return bool(before)
    return bool(kept.get("avant"))
