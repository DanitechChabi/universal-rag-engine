# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""API publique (ADR-0084) : offres, quotas et décompte des requêtes.

Trois offres, comme sur la page Tarifs : **Gratuit** (quota limité), **Particulier** (20 $ par mois) et
**Entreprise** (sur devis : quotas réglés par contrat). Le quota mensuel compte les questions et les
recherches de toutes les clés de l'organisation ; le débit compte tous les appels de l'organisation par
minute. L'offre vient, dans l'ordre : du réglage ``api.plan`` posé par le super-administrateur de
l'installation, de la licence signée (fonction ``api:<offre>``), sinon Gratuit.

Une question qui n'aboutit pas (modèle indisponible, erreur interne, coupure) est rendue au quota :
on ne paie que les réponses reçues.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import Connection, text

KEY_PREFIX = "rgr_"
SCOPES = ("questions", "search", "documents:read")
DEFAULT_SCOPES = ("questions", "search", "documents:read")
PLAN_SETTING = "api.plan"


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    monthly_requests: int  # questions + recherches, toutes clés confondues
    per_minute: int  # appels de l'organisation par minute
    max_keys: int  # clés actives à la fois
    source: str = "defaut"  # defaut | licence | reglage

    def public(self) -> dict:
        return {
            "plan": self.key,
            "name": self.name,
            "monthly_requests": self.monthly_requests,
            "per_minute": self.per_minute,
            "max_keys": self.max_keys,
        }


PLANS: dict[str, Plan] = {
    "gratuit": Plan("gratuit", "Gratuit", monthly_requests=100, per_minute=5, max_keys=2),
    "particulier": Plan("particulier", "Particulier", monthly_requests=2000, per_minute=30, max_keys=5),
    "entreprise": Plan("entreprise", "Entreprise", monthly_requests=50000, per_minute=120, max_keys=50),
}
# Bornes des valeurs « sur devis » de l'offre Entreprise.
LIMITS = {"monthly_requests": (1, 10_000_000), "per_minute": (1, 6000), "max_keys": (1, 500)}


def month_start(now: datetime | None = None) -> date:
    now = now or datetime.now(UTC)
    return date(now.year, now.month, 1)


def next_month(now: datetime | None = None) -> datetime:
    first = month_start(now)
    year, month = (first.year + 1, 1) if first.month == 12 else (first.year, first.month + 1)
    return datetime(year, month, 1, tzinfo=UTC)


def resolve_plan(conn: Connection, license_features: list[str] | None = None) -> Plan:
    """Offre de l'organisation courante (connexion déjà liée à l'organisation)."""
    row = conn.execute(text("SELECT value FROM settings WHERE key = :k"), {"k": PLAN_SETTING}).first()
    if row is not None and row.value.get("plan") in PLANS:
        base = PLANS[row.value["plan"]]
        custom = {}
        if base.key == "entreprise":  # seules les valeurs sur devis sont réglables
            for name, (low, high) in LIMITS.items():
                value = row.value.get(name)
                if isinstance(value, int) and low <= value <= high:
                    custom[name] = value
        return replace(base, source="reglage", **custom)
    for feature in license_features or []:
        if feature.startswith("api:") and feature[4:] in PLANS:
            return replace(PLANS[feature[4:]], source="licence")
    return PLANS["gratuit"]


def license_features(conn: Connection) -> list[str]:
    row = conn.execute(
        text("SELECT payload FROM licenses WHERE status = 'active' ORDER BY activated_at DESC LIMIT 1")
    ).first()
    if row is None:
        return []
    expires = row.payload.get("expires_at")
    if expires and date.fromisoformat(expires) < datetime.now(UTC).date():
        return []
    return list(row.payload.get("features") or [])


@dataclass(frozen=True)
class Usage:
    used: int
    limit: int
    resets_at: datetime

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)


def month_usage(conn: Connection, plan: Plan, now: datetime | None = None) -> Usage:
    used = conn.execute(
        text("SELECT coalesce(sum(questions + searches), 0) FROM api_usage WHERE month = :m"),
        {"m": month_start(now)},
    ).scalar_one()
    return Usage(int(used), plan.monthly_requests, next_month(now))


class RateLimited(Exception):
    def __init__(self, retry_after: int, limit: int) -> None:
        super().__init__("débit dépassé")
        self.retry_after, self.limit = retry_after, limit


class QuotaExceeded(Exception):
    def __init__(self, usage: Usage) -> None:
        super().__init__("quota mensuel atteint")
        self.usage = usage


def _lock(conn: Connection, org_id: uuid.UUID) -> None:
    # Décompte sérialisé par organisation : deux appels simultanés ne dépassent jamais le quota.
    conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('urag.api:' || :o, 0))"), {"o": str(org_id)})


def take_call(conn: Connection, org_id: uuid.UUID, plan: Plan, now: datetime | None = None) -> int:
    """Compte un appel dans la minute en cours ; ``RateLimited`` au-delà du débit de l'offre.
    Renvoie le nombre d'appels encore possibles dans cette minute."""
    now = now or datetime.now(UTC)
    minute = now.replace(second=0, microsecond=0)
    _lock(conn, org_id)
    calls = conn.execute(
        text("""INSERT INTO api_rate (org_id, minute, calls) VALUES (:o, :m, 1)
                ON CONFLICT (org_id, minute) DO UPDATE SET calls = api_rate.calls + 1
                RETURNING calls"""),
        {"o": org_id, "m": minute},
    ).scalar_one()
    if now.second == 0 or calls == 1:  # ménage peu fréquent : lignes de plus d'une heure
        conn.execute(text("DELETE FROM api_rate WHERE minute < :m"), {"m": minute - timedelta(hours=1)})
    if calls > plan.per_minute:
        conn.execute(
            text("UPDATE api_rate SET calls = calls - 1 WHERE org_id = :o AND minute = :m"), {"o": org_id, "m": minute}
        )
        raise RateLimited(max(1, 60 - now.second), plan.per_minute)
    return plan.per_minute - calls


def take_request(
    conn: Connection, org_id: uuid.UUID, key_id: uuid.UUID, plan: Plan, kind: str, now: datetime | None = None
) -> Usage:
    """Décompte une question ou une recherche ; ``QuotaExceeded`` si le quota du mois est atteint."""
    assert kind in ("questions", "searches")
    _lock(conn, org_id)
    usage = month_usage(conn, plan, now)
    if usage.used >= plan.monthly_requests:
        raise QuotaExceeded(usage)
    conn.execute(
        text(f"""INSERT INTO api_usage (org_id, key_id, month, {kind}) VALUES (:o, :k, :m, 1)
                 ON CONFLICT (key_id, month) DO UPDATE SET {kind} = api_usage.{kind} + 1"""),
        {"o": org_id, "k": key_id, "m": month_start(now)},
    )
    return Usage(usage.used + 1, usage.limit, usage.resets_at)


def give_back(conn: Connection, key_id: uuid.UUID, kind: str, month: date) -> None:
    """Rend une requête qui n'a pas abouti (jamais en dessous de zéro)."""
    assert kind in ("questions", "searches")
    conn.execute(
        text(f"UPDATE api_usage SET {kind} = greatest({kind} - 1, 0) WHERE key_id = :k AND month = :m"),
        {"k": key_id, "m": month},
    )
