# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""IA en ligne fournie par Archivexa (ADR-0035).

À la création d'un espace, Ragoria s'inscrit à l'essai auprès de la passerelle d'Archivexa et ajoute
au catalogue de l'organisation le fournisseur « IA en ligne Archivexa » (compatible OpenAI, externe),
avec une politique qui l'autorise et informe l'utilisateur à chaque réponse. Le jeton d'essai est
stocké chiffré comme toute clé d'API (ADR-0012). Chaque envoi est déjà tracé dans le journal d'audit,
sans contenu (moteur RAG).

Sans réseau au premier lancement, l'activation reste « en attente » et elle est retentée au
démarrage suivant ; l'espace fonctionne entre-temps avec l'IA locale. Les installations existantes ne
changent pas de mode : seule une organisation marquée « en attente » à sa création est concernée.

Une installation qui a une licence la présente à la place du jeton d'essai (ADR-0140) : l'IA en ligne
continue après l'essai.
Désactivation : variable d'environnement ``URAG_ONLINE_AI=0`` (aucun appel à la passerelle).
"""

from __future__ import annotations

import base64
import json
import logging
import os
import uuid

import httpx
from sqlalchemy import Connection, text

from ..audit import record
from .catalog import provider_secret_purpose

DEFAULT_URL = "https://ragoria-ia.vercel.app/v1"
PROVIDER_NAME = "IA en ligne Archivexa"
PENDING_KEY = "online_ai.pending"  # valeur : {"installation": "<uuid>"}

log = logging.getLogger("urag.online_ai")


def gateway_url() -> str:
    return os.environ.get("URAG_ONLINE_AI_URL", DEFAULT_URL).rstrip("/")


def enabled() -> bool:
    return os.environ.get("URAG_ONLINE_AI", "1").strip().lower() not in ("0", "false", "non", "no", "off")


def _scope(conn: Connection, org_id: uuid.UUID) -> None:
    conn.execute(text("SELECT set_config('urag.org_id', :o, true)"), {"o": str(org_id)})


def mark_pending(conn: Connection, org_id: uuid.UUID) -> None:
    """À la création de l'organisation : l'IA en ligne sera activée dès que la passerelle répond."""
    _scope(conn, org_id)
    conn.execute(
        text("""INSERT INTO settings (org_id, key, value) VALUES (:o, :k, CAST(:v AS jsonb))
                ON CONFLICT (org_id, key) DO NOTHING"""),
        {"o": org_id, "k": PENDING_KEY, "v": f'{{"installation": "{uuid.uuid4()}"}}'},
    )


def request_trial(base_url: str, installation: str, client: httpx.Client) -> str:
    """Jeton d'essai de la passerelle (7 jours). Lève ``RuntimeError`` avec le message de la passerelle."""
    try:
        r = client.post(f"{base_url}/essai", json={"installation": installation}, timeout=20)
    except httpx.HTTPError as e:
        raise RuntimeError(f"passerelle injoignable ({type(e).__name__})") from e
    if r.status_code != 200:
        try:
            message = r.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            message = f"HTTP {r.status_code}"
        raise RuntimeError(message)
    token = r.json().get("jeton")
    if not isinstance(token, str) or not token:
        raise RuntimeError("réponse de la passerelle invalide")
    return token


def licence_token(conn: Connection, org_id: uuid.UUID) -> str | None:
    """Licence de l'organisation, telle qu'on la présente à la passerelle (ADR-0140) : « licence. » puis le fichier
    signé en base64url. Même terminée : la passerelle répond alors par sa date de fin, pas par celle de l'essai."""
    row = conn.execute(
        text("""SELECT payload, signature FROM licenses WHERE org_id = :o AND status = 'active'
                ORDER BY activated_at DESC LIMIT 1"""),
        {"o": org_id},
    ).first()
    if row is None:
        return None
    signed = {"payload": row.payload, "signature": base64.b64encode(bytes(row.signature)).decode()}
    raw = json.dumps(signed, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return "licence." + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def provision(conn: Connection, box, org_id: uuid.UUID, token: str, base_url: str) -> uuid.UUID:
    """Ajoute le fournisseur et son modèle, et autorise l'IA en ligne avec information de l'utilisateur."""
    _scope(conn, org_id)
    provider_id = uuid.uuid4()
    nonce, ciphertext = box.encrypt(org_id, provider_secret_purpose(provider_id), token.encode())
    secret_id = conn.execute(
        text("""INSERT INTO secrets (org_id, purpose, key_version, nonce, ciphertext)
                VALUES (:o, :p, :v, :n, :c) RETURNING id"""),
        {"o": org_id, "p": provider_secret_purpose(provider_id), "v": box.key_version, "n": nonce, "c": ciphertext},
    ).scalar_one()
    conn.execute(
        text("""INSERT INTO ai_providers (id, org_id, kind, name, endpoint, locality, secret_id, enabled)
                VALUES (:i, :o, 'openai_compatible', :n, :e, 'external', :s, true)"""),
        {"i": provider_id, "o": org_id, "n": PROVIDER_NAME, "e": base_url, "s": secret_id},
    )
    # Le nom du modèle est celui affiché à l'utilisateur ; la passerelle choisit elle-même le modèle réel.
    conn.execute(
        text("""INSERT INTO ai_models (org_id, provider_id, name, purpose, priority, enabled, available,
                    temperature, max_output_tokens, context_window, max_concurrency)
                VALUES (:o, :p, :n, 'chat', 10, true, true, 0.1, 1000, 32000, 4)"""),
        {"o": org_id, "p": provider_id, "n": PROVIDER_NAME},
    )
    conn.execute(
        text("""INSERT INTO ai_policies (org_id, mode, allow_external_questions, allow_external_documents,
                    notify_user_on_external, allow_fallback_to_external)
                VALUES (:o, 'cloud_allowed', true, true, true, false)
                ON CONFLICT (org_id) DO UPDATE SET mode = 'cloud_allowed', allow_external_questions = true,
                    allow_external_documents = true, notify_user_on_external = true, updated_at = now()"""),
        {"o": org_id},
    )
    conn.execute(text("DELETE FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": PENDING_KEY})
    record(conn, org_id, "ai.online.activated", details={"provider": PROVIDER_NAME, "endpoint": base_url})
    return provider_id


def activate_pending(engine, box, client: httpx.Client | None = None) -> list[uuid.UUID]:
    """Active l'IA en ligne des organisations en attente. Connexion propriétaire (lanceur, installation) :
    lit toutes les organisations. Un échec (hors ligne, inscriptions saturées) laisse l'attente en place."""
    if not enabled() or box is None:
        return []
    base = gateway_url()
    with engine.begin() as conn:
        pending = conn.execute(
            text("SELECT org_id, value->>'installation' AS installation FROM settings WHERE key = :k"),
            {"k": PENDING_KEY},
        ).all()
    done: list[uuid.UUID] = []
    if not pending:
        return done
    own = client is None
    client = client or httpx.Client(trust_env=True)
    try:
        for row in pending:
            try:
                with engine.begin() as conn:  # déjà cliente : rien à demander, la licence suffit (ADR-0140)
                    token = licence_token(conn, row.org_id)
                token = token or request_trial(base, row.installation, client)
            except RuntimeError as e:
                log.warning("IA en ligne non activée pour le moment : %s", e)
                continue
            with engine.begin() as conn:
                provision(conn, box, row.org_id, token, base)
            log.info("IA en ligne Archivexa activée (%s)", token.partition(".")[0])
            done.append(row.org_id)
    finally:
        if own:
            client.close()
    return done


def online_adapter(router):
    """Fournisseur « IA en ligne Archivexa » du routeur de l'organisation : ``(modèle, adaptateur)``,
    ou ``None`` s'il n'est pas configuré (ou désactivé)."""
    if router is None:
        return None
    for model in router.models:
        adapter = router.adapters.get(model.provider)
        if model.name == PROVIDER_NAME and model.locality == "external" and hasattr(adapter, "transcribe"):
            return model, adapter
    return None


def vision_reader(conn, org_id: uuid.UUID, box):
    """Lecteur de page manuscrite par l'IA de vision en ligne (ADR-0046) : ``(png) -> texte``, ou ``None``
    si l'organisation ne l'autorise pas (politique d'IA sans envoi externe des documents, plafond de
    consommation atteint, IA en ligne Archivexa non configurée). L'accord par source est vérifié par
    l'indexation (réglage ``handwriting_online``)."""
    from ..rag import load_policy
    from ..usage import external_allowed
    from . import DataKind
    from .catalog import load_router

    if box is None or not load_policy(conn, org_id).allows_external({DataKind.DOCUMENTS}):
        return None
    if not external_allowed(conn, org_id, None):
        return None
    found = online_adapter(load_router(conn, org_id, box))
    if found is None:
        return None
    _, adapter = found
    if not hasattr(adapter, "read_page"):
        return None
    return lambda png: adapter.read_page(png, "image/png")
