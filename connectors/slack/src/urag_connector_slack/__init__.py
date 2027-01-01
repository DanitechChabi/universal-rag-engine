# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Slack : canaux où l'application Ragoria est invitée, lecture seule (ADR-0076).

Tout vient de la documentation officielle de l'API Web Slack (docs.slack.dev), rappelée dans l'ADR :

- ``https://slack.com/api/<méthode>``, jeton dans ``Authorization: Bearer`` ; une erreur répond
  ``{"ok": false, "error": "<code>"}`` (souvent avec HTTP 200) : ``ok`` est toujours vérifié ;
- ``conversations.list`` (``types=public_channel,private_channel``, ``exclude_archived``, ``is_member``),
  ``conversations.history`` (``oldest``), ``conversations.replies`` (``ts`` du message parent),
  ``conversations.members`` (identifiants seuls), ``users.info`` (``profile.email`` : portée
  ``users:read.email``), ``chat.getPermalink`` (``message_ts``) ;
- pagination ``cursor`` / ``response_metadata.next_cursor`` (vide = fin) ;
- dépassement de débit : HTTP 429 et ``Retry-After`` en secondes. Slack limite les applications
  non publiées sur sa Marketplace (créées après le 29 mai 2025) à **une** lecture d'historique par
  minute et 15 messages par page : le connecteur attend donc patiemment, et l'annonce.

Unité documentaire (touche propre à Ragoria) : un **fil de discussion** (message et réponses) est un
document ; les messages hors fil d'un canal sont regroupés **par journée**. Une réponse cite donc
« le fil où l'équipe a tranché », pas un message isolé ni un canal entier. Les mentions ``<@U…>``
sont remplacées par le nom de la personne.

Droits (fermé par défaut) : un document n'est ouvert qu'aux **membres du canal** (groupe
``channel:<id>``), rapprochés des comptes Ragoria par leur adresse électronique, comme les autres
annuaires. Un membre sans adresse lisible, un robot ou un compte désactivé n'ouvre rien. Si la liste
des membres est illisible, le document est signalé « droits incomplets » et n'est ouvert à personne.

Configuration : ``channels`` (noms ``#canal`` ou identifiants ; vide = tous les canaux où
l'application est invitée), ``days`` (historique lu, 365 jours), ``max_documents`` (5 000).
Identifiants (chiffrés) : ``{"token": "xoxb-…"}``.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

import httpx
from urag_connectors_base import (
    AccessDeniedError,
    AccessEntry,
    AuthenticationError,
    BaseConnector,
    BrowseItem,
    Capabilities,
    ChangeBatch,
    ConnectionReport,
    ConnectorError,
    DocumentAccess,
    DocumentRef,
    ExternalPrincipalRef,
    FetchedFile,
    NotFoundError,
    PrincipalInfo,
    PrincipalSnapshot,
    SourceDocument,
    TransientError,
    UnsupportedError,
    memoire,
)

API = "https://slack.com/api/"
AUTHORIZE = "https://slack.com/oauth/v2/authorize"  # connexion en un clic (OAuth v2, ADR-0076)
# Portées du robot : lecture des canaux publics et privés où il est invité, et des adresses des membres.
SCOPES = ("channels:read", "channels:history", "groups:read", "groups:history", "users:read", "users:read.email")
TRANSPORT: httpx.BaseTransport | None = None  # tests : faux Slack (httpx.MockTransport)
MAX_RETRY_AFTER = 90  # niveau 1 : une requête par minute ; au-delà, on réessaiera à la prochaine synchro
PAGE = 200  # recommandation de la documentation
MONTHS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
# Messages de service (arrivées, départs, sujet…) : sans contenu utile. Les autres sous-types sont gardés.
KEEP_SUBTYPES = {None, "thread_broadcast", "file_share", "bot_message", "me_message"}
AUTH_ERRORS = {"invalid_auth", "not_authed", "token_revoked", "token_expired", "account_inactive"}
DENIED_ERRORS = {"missing_scope", "not_in_channel", "channel_not_found", "access_denied", "no_permission"}
CHANNEL_ID = re.compile(r"^[CG][A-Z0-9]{6,}$")
MENTION = re.compile(r"<@([UW][A-Z0-9]+)(?:\|[^>]*)?>")
LINK = re.compile(r"<(https?://[^|>]+)(?:\|([^>]*))?>")


def _ts_time(ts: str) -> datetime:
    return datetime.fromtimestamp(float(ts), UTC)


def _day_label(day: str) -> str:
    y, m, d = (int(x) for x in day.split("-"))
    return f"{d} {MONTHS[m - 1]} {y}"


@dataclass
class _Doc:
    id: str  # « C…:ts » pour un fil, « C…:AAAA-MM-JJ » pour une journée
    channel: str
    title: str
    lines: list[str]
    created: datetime
    modified: datetime
    anchor_ts: str  # message cité pour le lien permanent


@dataclass
class _Scan:
    channels: dict[str, dict[str, Any]]
    docs: dict[str, _Doc] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    truncated: bool = False


class SlackConnector(BaseConnector):
    kind: ClassVar[str] = "slack"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=False, access=True, browse=True)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        wanted = [str(c).strip().lstrip("#").strip() for c in config.get("channels") or []]
        self.wanted = [w for w in dict.fromkeys(wanted) if w]
        for w in self.wanted:
            if not (CHANNEL_ID.match(w) or re.fullmatch(r"[a-z0-9][a-z0-9_\-]{0,79}", w)):
                raise UnsupportedError(f"nom de canal Slack invalide : {w}")
        self.days = max(1, min(int(config.get("days") or 365), 3650))
        self.max_documents = int(config.get("max_documents") or 5000)
        self._client: httpx.Client | None = None
        self._scan: _Scan | None = None
        self._users: dict[str, dict[str, Any] | None] = {}
        self._members: dict[str, list[str] | None] = {}

    # ------------------------------------------------------------------ connexion

    def open(self) -> None:
        if self._client is None:
            self._client = httpx.Client(timeout=60, transport=TRANSPORT, follow_redirects=False)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
        self._scan = None

    def _call(self, method: str, **params: Any) -> dict[str, Any]:
        token = str(self.secrets.get("token") or "")
        if not token:
            raise AuthenticationError("jeton Slack absent")
        self.open()
        assert self._client is not None
        headers = {"Authorization": f"Bearer {token}"}
        for attempt in range(6):
            try:
                r = self._client.get(API + method, params=params, headers=headers)
            except httpx.HTTPError as e:
                raise TransientError(f"Slack injoignable : {e}") from e
            if r.status_code == 429 and attempt < 5:
                wait = r.headers.get("Retry-After", "")
                if wait.isdigit() and int(wait) <= MAX_RETRY_AFTER:
                    time.sleep(int(wait))
                    continue
                raise TransientError("Slack limite le débit : nouvelle tentative à la prochaine synchronisation")
            if r.status_code >= 500 and attempt == 0:
                continue  # lecture : une seule nouvelle tentative
            break
        if r.status_code == 429 or r.status_code >= 500:
            raise TransientError(f"Slack occupé ({r.status_code})")
        try:
            body = r.json()
        except ValueError as e:
            raise ConnectorError(f"réponse Slack illisible ({r.status_code})") from e
        if body.get("ok"):
            return body
        code = str(body.get("error") or "erreur_inconnue")
        if code in AUTH_ERRORS or r.status_code == 401:
            raise AuthenticationError(f"jeton Slack refusé ({code})")
        if code == "ratelimited":
            raise TransientError("Slack limite le débit : nouvelle tentative plus tard")
        if code == "missing_scope":
            raise AccessDeniedError(f"autorisation manquante dans l'application Slack : {body.get('needed') or code}")
        if code in DENIED_ERRORS:
            raise AccessDeniedError(f"accès refusé par Slack ({code})")
        if code in ("thread_not_found", "message_not_found", "user_not_found"):
            raise NotFoundError(code)
        raise ConnectorError(f"erreur Slack : {code}")

    def _pages(self, method: str, key: str, **params: Any) -> Iterator[Any]:
        cursor = ""
        while True:
            body = self._call(method, **params, limit=PAGE, **({"cursor": cursor} if cursor else {}))
            yield from body.get(key) or []
            cursor = str((body.get("response_metadata") or {}).get("next_cursor") or "")
            if not cursor:
                return

    # ------------------------------------------------------------------ annuaire

    def _user(self, uid: str) -> dict[str, Any] | None:
        if uid not in self._users:
            try:
                self._users[uid] = self._call("users.info", user=uid).get("user") or None
            except (NotFoundError, AccessDeniedError):
                self._users[uid] = None  # compte inconnu ou adresse non autorisée : n'ouvre rien
        return self._users[uid]

    def _name(self, uid: str | None) -> str:
        if not uid:
            return "Quelqu'un"
        u = self._user(uid)
        if not u:
            return "Quelqu'un"
        p = u.get("profile") or {}
        return str(p.get("display_name") or p.get("real_name") or u.get("real_name") or u.get("name") or "Quelqu'un")

    def _email(self, uid: str) -> str | None:
        u = self._user(uid)
        if not u or u.get("deleted") or u.get("is_bot"):
            return None
        email = str((u.get("profile") or {}).get("email") or "").strip().lower()
        return email or None

    def _channel_members(self, cid: str) -> list[str] | None:
        if cid not in self._members:
            try:
                self._members[cid] = [str(m) for m in self._pages("conversations.members", "members", channel=cid)]
            except (AccessDeniedError, NotFoundError):
                self._members[cid] = None
        return self._members[cid]

    # ------------------------------------------------------------------ parcours

    def _channels(self) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for ch in self._pages(
            "conversations.list", "channels", types="public_channel,private_channel", exclude_archived="true"
        ):
            if ch.get("is_archived"):
                continue
            cid, name = str(ch.get("id") or ""), str(ch.get("name") or "")
            if self.wanted and cid not in self.wanted and name not in self.wanted:
                continue
            found[cid] = ch
        if self.wanted:
            known = {c["id"] for c in found.values()} | {c.get("name") for c in found.values()}
            missing = [w for w in self.wanted if w not in known]
            if missing:
                raise AccessDeniedError(f"canal Slack introuvable : #{', #'.join(missing)}")
        absent = [f"#{c.get('name')}" for c in found.values() if not c.get("is_member")]
        if absent and self.wanted:
            raise AccessDeniedError(
                f"l'application Ragoria n'est pas invitée dans {', '.join(absent)} : "
                "tapez /invite @Ragoria dans le canal"
            )
        return {cid: ch for cid, ch in found.items() if ch.get("is_member")}

    def _render(self, text: str) -> str:
        text = MENTION.sub(lambda m: "@" + self._name(m.group(1)), text or "")
        text = LINK.sub(lambda m: m.group(2) or m.group(1), text)
        return text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&").strip()

    def _line(self, msg: dict[str, Any]) -> str | None:
        text = self._render(str(msg.get("text") or ""))
        files = [str(f.get("name") or f.get("title") or "") for f in msg.get("files") or []]
        if files:
            text = (text + "\n" if text else "") + "Fichier joint : " + ", ".join(f for f in files if f)
        if not text:
            return None
        who = self._name(msg.get("user")) if msg.get("user") else str(msg.get("username") or "Robot")
        at = _ts_time(str(msg["ts"])).strftime("%H:%M")
        edited = " (modifié)" if msg.get("edited") else ""
        return f"**{who}** ({at}){edited} : {text}"

    def scan(self) -> _Scan:
        if self._scan is not None:
            return self._scan
        scan = _Scan(self._channels())
        # À partir de minuit : une journée est lue entière ou pas du tout. Coupée à l'heure de la synchronisation,
        # la plus ancienne changerait à chaque passage et serait réindexée pour rien.
        first_day = (datetime.now(UTC) - timedelta(days=self.days)).replace(hour=0, minute=0, second=0, microsecond=0)
        oldest = f"{first_day.timestamp():.6f}"
        for cid, ch in scan.channels.items():
            label = f"#{ch.get('name') or cid}"
            days: dict[str, list[dict[str, Any]]] = {}
            for msg in self._pages("conversations.history", "messages", channel=cid, oldest=oldest):
                if msg.get("subtype") not in KEEP_SUBTYPES or not msg.get("ts"):
                    continue
                ts = str(msg["ts"])
                if int(msg.get("reply_count") or 0) > 0 and str(msg.get("thread_ts") or ts) == ts:
                    self._thread(scan, cid, label, ts)
                elif msg.get("subtype") != "thread_broadcast":  # une réponse « aussi au canal » est dans son fil
                    days.setdefault(_ts_time(ts).date().isoformat(), []).append(msg)
            for day in sorted(days):
                msgs = sorted(days[day], key=lambda m: float(m["ts"]))
                lines = [x for x in (self._line(m) for m in msgs) if x]
                if lines:
                    first = str(msgs[0]["ts"])
                    title = f"{label} — {_day_label(day)}"
                    doc = _Doc(f"{cid}:{day}", cid, title, lines, _ts_time(first), self._modified(msgs), first)
                    self._add(scan, doc)
        self._scan, self.truncated = scan, scan.truncated
        memoire.keep(self._memory_key(), {did: self._text(scan.docs[did]) for did in scan.order})
        return scan

    def _memory_key(self) -> str | None:
        return memoire.key_of(self.kind, self.config, self.secrets)

    @staticmethod
    def _modified(msgs: list[dict[str, Any]]) -> datetime:
        stamps = [float(m["ts"]) for m in msgs] + [float((m.get("edited") or {}).get("ts") or 0) for m in msgs]
        return datetime.fromtimestamp(max(stamps), UTC)

    def _thread(self, scan: _Scan, cid: str, label: str, ts: str) -> None:
        try:
            msgs = list(self._pages("conversations.replies", "messages", channel=cid, ts=ts))
        except NotFoundError:
            return
        unique = {str(m["ts"]): m for m in msgs if m.get("ts") and m.get("subtype") in KEEP_SUBTYPES}
        if ts not in unique:
            return
        msgs = [unique[ts]] + sorted((m for k, m in unique.items() if k != ts), key=lambda m: float(m["ts"]))
        lines = [x for x in (self._line(m) for m in msgs) if x]
        if not lines:
            return
        first = next(iter(self._render(str(msgs[0].get("text") or "")).splitlines()), "")
        short = first[:60] + ("…" if len(first) > 60 else "")
        title = f"{label} — fil de {self._name(msgs[0].get('user'))}" + (f" : {short}" if short else "")
        n = len(msgs) - 1
        if n:
            lines.insert(1, f"— {n} réponse{'s' if n > 1 else ''} —")
        self._add(scan, _Doc(f"{cid}:{ts}", cid, title, lines, _ts_time(ts), self._modified(msgs), ts))

    def _add(self, scan: _Scan, doc: _Doc) -> None:
        if len(scan.docs) >= self.max_documents:
            scan.truncated = True
            return
        scan.docs[doc.id] = doc
        scan.order.append(doc.id)

    # ------------------------------------------------------------------ documents

    @staticmethod
    def _text(doc: _Doc) -> str:
        return f"# {doc.title}\n\n" + "\n\n".join(doc.lines) + "\n"

    def _document(self, doc: _Doc, scan: _Scan) -> SourceDocument:
        text = self._text(doc)
        version = memoire.version_of(text)
        ch = scan.channels.get(doc.channel) or {}
        return SourceDocument(
            ref=DocumentRef(doc.id, version),
            title=doc.title,
            filename=f"{re.sub(r'[^\w .#—:-]', '', doc.title)[:120]}.md",
            extension="md",
            mime_type="text/markdown",
            size_bytes=len(text.encode()),
            created_at=doc.created,
            modified_at=doc.modified,
            location=f"Slack › #{ch.get('name') or doc.channel}",
            source_metadata={"channel": doc.channel, "ts": doc.anchor_ts, "private": bool(ch.get("is_private"))},
            content_hash=version,
        )

    def list_documents(self) -> Iterator[SourceDocument]:
        scan = self.scan()
        for did in scan.order:
            yield self._document(scan.docs[did], scan)

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        text = memoire.recall(self._memory_key(), ref.external_id, ref.version) if self._scan is None else None
        if text is None:
            doc = self.scan().docs.get(ref.external_id)
            if doc is None:
                raise NotFoundError(ref.external_id)
            text = self._text(doc)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / "conversation.md"
        dest.write_text(text, encoding="utf-8")
        return FetchedFile(dest, "text/markdown", dest.stat().st_size)

    def external_link(self, ref: DocumentRef) -> str | None:
        cid, _, rest = ref.external_id.partition(":")
        doc = (self._scan.docs if self._scan else {}).get(ref.external_id)
        ts = doc.anchor_ts if doc else (rest if re.fullmatch(r"\d+\.\d+", rest) else None)
        try:
            if not ts and re.fullmatch(r"\d{4}-\d{2}-\d{2}", rest):  # journée : son dernier message suffit
                start = datetime.fromisoformat(rest).replace(tzinfo=UTC).timestamp()
                found = self._call("conversations.history", channel=cid, oldest=f"{start:.6f}",
                                   latest=f"{start + 86400:.6f}", limit=1).get("messages")  # fmt: skip
                ts = str(found[0]["ts"]) if found else None
            if not ts:
                return None
            return self._call("chat.getPermalink", channel=cid, message_ts=ts).get("permalink")
        except ConnectorError:
            return None

    def list_changes(self, cursor) -> ChangeBatch:
        raise UnsupportedError("Slack n'a pas de journal de changements lisible ici : comparaison complète")

    def browse(self, container: str | None = None) -> list[BrowseItem]:
        return [BrowseItem(cid, f"#{ch.get('name') or cid}", "container") for cid, ch in self._channels().items()]

    def test_connection(self) -> ConnectionReport:
        try:
            names = [f"#{ch.get('name')}" for ch in self._channels().values()]
        except ConnectorError as e:
            return ConnectionReport(False, str(e))
        if not names:
            return ConnectionReport(
                False, "Connexion à Slack réussie, mais l'application n'est invitée dans aucun canal : "
                "tapez /invite @Ragoria dans les canaux à indexer",
            )  # fmt: skip
        n = len(names)
        return ConnectionReport(
            True,
            f"Connexion à Slack réussie : {n} {'canaux' if n > 1 else 'canal'} ({', '.join(names)}). "
            "Une application Slack non publiée sur la Marketplace ne lit qu'une page d'historique par minute : "
            "la première synchronisation peut prendre du temps.",
            {"canaux": n},
        )

    def scan_report(self) -> dict[str, Any]:
        scan = self.scan()
        threads = sum(1 for d in scan.docs.values() if not re.search(r":\d{4}-\d{2}-\d{2}$", d.id))
        return {"canaux": len(scan.channels), "fils": threads, "journees": len(scan.docs) - threads,
                "tronque": scan.truncated}  # fmt: skip

    # ------------------------------------------------------------------ droits

    def list_principals(self) -> PrincipalSnapshot:
        scan = self.scan()
        info: dict[ExternalPrincipalRef, PrincipalInfo] = {}
        memberships: list[tuple[ExternalPrincipalRef, ExternalPrincipalRef]] = []
        for cid, ch in scan.channels.items():
            members = self._channel_members(cid)
            if members is None:
                continue
            group = ExternalPrincipalRef("group", f"channel:{cid}")
            info[group] = PrincipalInfo(f"Membres de #{ch.get('name') or cid} (Slack)", None, None)
            for uid in members:
                email = self._email(uid)
                if not email:
                    continue  # robot, compte désactivé ou adresse illisible : n'ouvre rien
                user = ExternalPrincipalRef("user", email)
                info.setdefault(user, PrincipalInfo(self._name(uid), email, email))
                memberships.append((group, user))
        principals = tuple(info)
        return PrincipalSnapshot(principals, tuple(dict.fromkeys(memberships)), info)

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        result = []
        for r in refs:
            cid = r.external_id.partition(":")[0]
            members = self._channel_members(cid)
            if members is None:
                result.append(DocumentAccess(r, (), False, "membres du canal Slack illisibles"))
                continue
            group = ExternalPrincipalRef("group", f"channel:{cid}")
            result.append(DocumentAccess(r, (AccessEntry(group),), True, None, {"regle": "membres du canal"}))
        return result
