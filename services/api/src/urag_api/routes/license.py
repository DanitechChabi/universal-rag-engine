# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Licence de l'installation (cahier des charges §17, ADR-0029)."""

from __future__ import annotations

import base64
import json
from datetime import UTC, date, datetime, timedelta

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core.ai.online import PROVIDER_NAME
from urag_core.audit import record
from urag_core.licensing import LicenseError, LicenseState, shop_public_key, state_from, vendor_public_key, verify
from urag_core.sources import personal_sql

from ..deps import ORG_ADMIN, CurrentUser, desktop_only, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["administration"])


# Sources comptées par la licence : les sources personnelles (Drive, boîte mail, Nextcloud, « Mes
# documents ») n'en font pas partie (ADR-0032, ADR-0038, ADR-0092).
# Ni les comptes personnels ni la bibliothèque publique offerte à l'essai (ADR-0106) n'entament la licence.
COUNTED_SOURCES = f"""SELECT count(*) FROM sources s WHERE NOT {personal_sql()} AND NOT EXISTS (
    SELECT 1 FROM settings b WHERE b.org_id = s.org_id AND b.key = 'bibliotheque'
    AND b.value->>'source_id' = s.id::text)"""


def current_license(conn) -> LicenseState:
    row = conn.execute(
        text("SELECT payload FROM licenses WHERE status = 'active' ORDER BY activated_at DESC LIMIT 1")
    ).first()
    return state_from(row)


def check_limit(conn, what: str, adding: int = 1) -> None:
    """Refuse un ajout au-delà des limites de la licence (jamais l'usage de ce qui existe déjà)."""
    lic = current_license(conn)
    if what == "users":
        limit = lic.max_users
        used = conn.execute(text("SELECT count(*) FROM users WHERE status = 'active'")).scalar_one()
        label = "utilisateurs actifs"
    else:
        limit = lic.max_sources
        used = conn.execute(text(COUNTED_SOURCES)).scalar_one()
        label = "sources"
    if limit is not None and used + adding > limit:
        raise problem(403, "license.limit", f"Limite de la licence atteinte : {limit} {label} au plus")


@router.get("/admin/license")
def license_status(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        lic = current_license(conn)
        users = conn.execute(text("SELECT count(*) FROM users WHERE status = 'active'")).scalar_one()
        sources = conn.execute(text(COUNTED_SOURCES)).scalar_one()
        history = conn.execute(
            text("""SELECT license_id, license_type, activated_at, expires_at, status FROM licenses
                    ORDER BY activated_at DESC LIMIT 20""")
        ).all()
    return {
        **lic.__dict__,
        "usage": {"users": users, "sources": sources},
        "history": [dict(r._mapping) for r in history],
        "verifiable": any(_keys(state)),
    }


class LicenseIn(BaseModel):
    document: str = Field(min_length=10, max_length=20_000, description="contenu du fichier de licence")


def _keys(state: AppState) -> tuple[bytes | None, bytes | None]:
    return state.license_public_key or vendor_public_key(), state.license_shop_key or shop_public_key()


def activate_document(conn, state: AppState, user: CurrentUser, document: str, order: str | None = None) -> dict:
    """Vérifie et active une licence ; la précédente passe « remplacée ». Utilisé par l'import d'un
    fichier et par l'activation automatique après un paiement (ADR-0079)."""
    try:
        payload = verify(document, *_keys(state))
    except LicenseError as e:
        raise problem(422, "license.invalid", str(e)) from None
    org_name = conn.execute(text("SELECT name FROM organizations WHERE id = :o"), {"o": user.org_id}).scalar_one()
    if payload["organization"].strip().casefold() != org_name.strip().casefold():
        raise problem(422, "license.other_organization", f"Licence émise pour « {payload['organization']} »")
    if conn.execute(text("SELECT 1 FROM licenses WHERE license_id = :l"), {"l": payload["license_id"]}).first():
        raise problem(409, "license.exists", "Cette licence est déjà enregistrée")
    conn.execute(text("UPDATE licenses SET status = 'superseded' WHERE status = 'active'"))
    signature = base64.b64decode(json.loads(document)["signature"])
    conn.execute(
        text("""INSERT INTO licenses (org_id, license_id, license_type, payload, signature, expires_at,
                                      max_users, max_sources, features)
                VALUES (:o, :l, :t, CAST(:p AS jsonb), :s, CAST(:e AS timestamptz), :mu, :ms, :f)"""),
        {
            "o": user.org_id,
            "l": payload["license_id"],
            "t": payload["license_type"],
            "p": json.dumps(payload),
            "s": signature,
            "e": payload.get("expires_at"),
            "mu": payload.get("max_users"),
            "ms": payload.get("max_sources"),
            "f": list(payload.get("features") or []),
        },
    )
    # L'IA en ligne que la fin de l'essai avait fait marquer « indisponible » revient avec la licence (ADR-0140).
    conn.execute(
        text("""UPDATE ai_models m SET available = true FROM ai_providers p
                WHERE p.id = m.provider_id AND p.name = :n AND NOT m.available"""),
        {"n": PROVIDER_NAME},
    )
    details = {"licence": payload["license_id"], "type": payload["license_type"]}
    if order:
        details["commande"] = order
    record(conn, user.org_id, "license.activate", actor=user.user_id, details=details)
    return payload


@router.post("/admin/license", status_code=201, dependencies=[Depends(desktop_only)])
def activate_license(
    body: LicenseIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    """Activation hors ligne : signature vérifiée localement ; la licence précédente est remplacée."""
    with state.db.org(user.org_id) as conn:
        payload = activate_document(conn, state, user, body.document)
    state.routers.invalidate(user.org_id)  # la prochaine question présente déjà la licence
    return {"license_id": payload["license_id"]}


# ---------------------------------------------------------------------------------------------------
# Achat en ligne (ADR-0079) : la boutique Archivexa encaisse par SasPay et rend une licence signée.
# Cette installation ne parle jamais à SasPay ; elle ne contacte la boutique que sur un geste de
# l'administrateur (prix, commande, suivi). Le jeton de la commande reste chiffré côté serveur.
# ---------------------------------------------------------------------------------------------------

ORDER_KEY = "license.order"
ORDER_PURPOSE = "license.order"
SHOP_TIMEOUT_S = 20
SHOP_TRANSPORT: httpx.BaseTransport | None = None  # remplacé dans les tests


def _shop(state: AppState) -> str:
    url = (state.settings.boutique_url or "").strip().rstrip("/")
    if not url or state.settings.demo:
        raise problem(404, "shop.disabled", "L'achat en ligne n'est pas activé sur cette installation")
    return url


def _shop_call(state: AppState, method: str, path: str, body: dict | None = None) -> dict:
    try:
        with httpx.Client(timeout=SHOP_TIMEOUT_S, transport=SHOP_TRANSPORT, follow_redirects=False) as client:
            r = client.request(method, f"{_shop(state)}/api/{path}", json=body)
    except httpx.HTTPError:
        raise problem(
            502, "shop.unreachable", "La boutique Ragoria est injoignable : vérifiez la connexion à Internet"
        ) from None
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        message = str(data.get("erreur") or f"La boutique a refusé la demande ({r.status_code})")[:300]
        champs = data.get("champs")
        if isinstance(champs, dict) and champs:
            message += " : " + " ".join(str(v)[:120] for v in champs.values())
        raise problem(502 if r.status_code >= 500 else 422, "shop.refused", message)
    return data


def _active_users(conn) -> int:
    return conn.execute(text("SELECT count(*) FROM users WHERE status = 'active'")).scalar_one()


def _next_start(lic: LicenseState) -> str | None:
    """« Des jours qui se suivent » : lendemain de l'échéance si la licence court encore."""
    if lic.expires_at and lic.status == "active":
        end = date.fromisoformat(lic.expires_at[:10])
        if end >= datetime.now(UTC).date():
            return (end + timedelta(days=1)).isoformat()
    return None


def _pending(conn, org_id) -> dict | None:
    row = conn.execute(
        text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": ORDER_KEY}
    ).first()
    return row.value if row else None


def _forget(conn, org_id) -> None:
    conn.execute(text("DELETE FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": ORDER_KEY})


def _public_order(o: dict | None) -> dict | None:
    if not o:
        return None
    return {
        k: o.get(k) for k in ("commande", "utilisateurs", "mois", "montant", "devise", "debut", "fin", "created_at")
    }


@router.get("/admin/license/shop")
def shop_status(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """Ce qu'il faut pour proposer un achat, sans contacter la boutique."""
    enabled = bool((state.settings.boutique_url or "").strip()) and not state.settings.demo
    with state.db.org(user.org_id) as conn:
        lic = current_license(conn)
        return {
            "enabled": enabled,
            "active_users": _active_users(conn),
            "next_start": _next_start(lic),
            "pending": _public_order(_pending(conn, user.org_id)),
        }


@router.get("/admin/license/shop/price")
def shop_price(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    data = _shop_call(state, "GET", "boutique")
    return {
        "open": bool(data.get("ouvert")),
        "price_per_user_month": data.get("prix_utilisateur_mois"),
        "currency": data.get("devise") or "XOF",
        "durations": [int(m) for m in data.get("durees") or [] if isinstance(m, int)],
        "max_users": data.get("max_utilisateurs"),
        "sandbox": bool(data.get("bac_a_sable")),
    }


class OrderIn(BaseModel):
    users: int = Field(ge=1, le=1000)
    months: int = Field(ge=1, le=12)
    return_url: str = Field(min_length=8, max_length=500, pattern=r"^https?://")


@router.post("/admin/license/shop/order", status_code=201)
def shop_order(body: OrderIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    if state.secrets is None:
        raise problem(
            503, "shop.no_master_key", "Clé maîtresse absente : achat en ligne impossible sur cette installation"
        )
    _shop(state)
    with state.db.org(user.org_id) as conn:
        active = _active_users(conn)
        if body.users < active:
            raise problem(
                422,
                "license.too_few_users",
                f"{active} utilisateurs sont actifs : la licence doit en couvrir au moins autant",
            )
        org_name = conn.execute(text("SELECT name FROM organizations WHERE id = :o"), {"o": user.org_id}).scalar_one()
        me = conn.execute(text("SELECT display_name, email FROM users WHERE id = :u"), {"u": user.user_id}).one()
        start = _next_start(current_license(conn))
    if not me.email:
        raise problem(
            422,
            "shop.no_email",
            "Ajoutez une adresse électronique à votre compte (Paramètres → Profil) : le reçu y sera envoyé",
        )
    data = _shop_call(
        state,
        "POST",
        "achat",
        {
            "organisation": org_name,
            "nom": me.display_name,
            "email": me.email,
            "utilisateurs": body.users,
            "mois": body.months,
            "debut": start,
            "retour": body.return_url,
            "origine": "application",
        },
    )
    if not data.get("commande") or not data.get("jeton") or not data.get("checkout_url"):
        raise problem(502, "shop.refused", "Réponse incomplète de la boutique")
    nonce, sealed = state.secrets.encrypt(user.org_id, ORDER_PURPOSE, str(data["jeton"]).encode())
    order = {
        "commande": data["commande"],
        "nonce": base64.b64encode(nonce).decode(),
        "jeton": base64.b64encode(sealed).decode(),
        "utilisateurs": body.users,
        "mois": body.months,
        "montant": data.get("montant"),
        "devise": data.get("devise"),
        "debut": data.get("debut"),
        "fin": data.get("fin"),
        "created_at": datetime.now(UTC).isoformat(),
    }
    with state.db.org(user.org_id) as conn:
        conn.execute(
            text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                    ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_by = EXCLUDED.updated_by,
                                                         updated_at = now()"""),
            {"o": user.org_id, "k": ORDER_KEY, "v": json.dumps(order), "u": user.user_id},
        )
        record(
            conn,
            user.org_id,
            "license.order",
            actor=user.user_id,
            details={
                "commande": order["commande"],
                "utilisateurs": body.users,
                "mois": body.months,
                "montant": order["montant"],
            },
        )
    return {"checkout_url": data["checkout_url"], **_public_order(order)}


@router.post("/admin/license/shop/check")
def shop_check(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """Où en est la commande ? Une fois payée, la licence est vérifiée et activée toute seule."""
    with state.db.org(user.org_id) as conn:
        order = _pending(conn, user.org_id)
    if not order:
        return {"status": "none"}
    if state.secrets is None:
        raise problem(503, "shop.no_master_key", "Clé maîtresse absente")
    jeton = state.secrets.decrypt(
        user.org_id, ORDER_PURPOSE, base64.b64decode(order["nonce"]), base64.b64decode(order["jeton"])
    ).decode()
    data = _shop_call(state, "POST", "commande", {"commande": order["commande"], "jeton": jeton})
    status = data.get("statut")
    if status == "payee" and data.get("licence"):
        document = json.dumps(data["licence"])
        with state.db.org(user.org_id) as conn:
            license_id = f"RAG-{order['commande']}"
            if conn.execute(text("SELECT 1 FROM licenses WHERE license_id = :l"), {"l": license_id}).first():
                payload = data["licence"]["payload"]
            else:
                payload = activate_document(conn, state, user, document, order=order["commande"])
            _forget(conn, user.org_id)
        state.routers.invalidate(user.org_id)
        return {
            "status": "activated",
            "license_id": payload["license_id"],
            "expires_at": payload.get("expires_at"),
            "max_users": payload.get("max_users"),
        }
    if status in ("expiree", "annulee"):
        with state.db.org(user.org_id) as conn:
            _forget(conn, user.org_id)
        return {"status": "expired" if status == "expiree" else "cancelled"}
    return {"status": "pending", "checkout_url": data.get("checkout_url"), "order": _public_order(order)}


@router.delete("/admin/license/shop/order", status_code=204)
def shop_forget(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """L'administrateur renonce à une commande non payée (rien n'est débité tant qu'elle ne l'est pas)."""
    with state.db.org(user.org_id) as conn:
        order = _pending(conn, user.org_id)
        if order:
            _forget(conn, user.org_id)
            record(
                conn, user.org_id, "license.order_abandon", actor=user.user_id, details={"commande": order["commande"]}
            )
