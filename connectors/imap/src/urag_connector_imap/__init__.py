"""Connecteur de boîte mail : toute messagerie qui parle IMAP, en lecture seule (ADR-0092).

Protocole standard (RFC 3501), bibliothèque standard de Python, aucune dépendance :

- connexion chiffrée seulement (port 993, certificat toujours vérifié) ;
- ``EXAMINE`` (jamais ``SELECT``) et ``BODY.PEEK`` : rien n'est marqué lu, déplacé ni supprimé ;
- ``BODYSTRUCTURE`` et les en-têtes suffisent à dresser la liste ; le texte et les pièces jointes ne
  sont téléchargés qu'à l'indexation, une par une.

Unités documentaires (touche propre à Ragoria) :

- une **conversation** (message et réponses, reliés par ``Message-ID``, ``In-Reply-To`` et
  ``References``) est un document : une réponse cite « l'échange où le prix a été fixé ». Le texte
  recopié sous chaque réponse est retiré quand le message d'origine est déjà là. En tête du document,
  une ligne dit **qui a écrit en dernier** et si la personne a répondu : « à qui dois-je répondre ? »
  devient une question à laquelle Ragoria sait répondre ;
- une **pièce jointe** (facture, contrat, photo d'un papier) est un document à part entière, qui garde
  l'expéditeur, la date et l'objet. Les logos de signature sont laissés de côté.

Les lettres d'information et les publicités (messages annoncés comme envois en nombre, sans pièce
jointe et sans réponse de la personne) sont écartées, sauf demande contraire (``newsletters``).
Indésirables, corbeille et brouillons ne sont jamais lus.

Droits : boîte personnelle, son propriétaire seul ; boîte partagée (``contact@…``), les membres de
l'espace qui la reçoit, si la source hérite des droits de l'espace (fermé par défaut).

Configuration : ``address``, ``host`` (facultatif), ``port`` (993), ``login`` (l'adresse par défaut),
``folders`` (vide = tous les dossiers utiles), ``days`` (365), ``attachments``, ``newsletters``,
``mode`` (``shared`` ou ``personal``). Identifiants (chiffrés) : ``{"password": …}``.
"""

from __future__ import annotations

import contextlib
import hashlib
import imaplib
import mimetypes
import re
import socket
import ssl
import threading
import time
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path
from typing import Any, ClassVar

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
)
from urag_connectors_base.net import is_hostname, resolve

from .protocol import (
    Part,
    alternatives,
    decode_folder,
    decode_part,
    decode_text,
    decode_words,
    html_text,
    parse_fetch,
    tidy,
    walk,
    without_quote,
)
from .providers import candidates, provider_for

TIMEOUT_S = 40
BATCH = 200  # messages par requête FETCH
MAX_THREAD = 150  # messages lus dans une conversation (les plus récents)
MAX_ATTACHMENT = 25 * 1024 * 1024
MIN_IMAGE = 40_000  # en dessous : logo, pictogramme de signature
KEPT = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".txt", ".csv", ".rtf", ".odt", ".md"}
IMAGES = {".jpg", ".jpeg", ".png"}
MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)  # fmt: skip
HEADERS = "MESSAGE-ID IN-REPLY-TO REFERENCES SUBJECT FROM TO CC DATE LIST-UNSUBSCRIBE LIST-ID PRECEDENCE"
ADDRESS = re.compile(r"^[^@\s\"<>]{1,64}@[^@\s\"<>]{1,253}$")
MSGID = re.compile(r"<([^<>\s]{1,400})>")
REPLY = re.compile(r"^\s*(?:(?:re|ref|rép|fwd?|tr|aw|wg)\s*(?:\[\d+\])?\s*:\s*)+", re.IGNORECASE)
# Dossiers jamais lus : attributs normalisés (RFC 6154), puis noms courants quand le serveur n'en donne pas.
SKIP_FLAGS = {"\\junk", "\\trash", "\\drafts", "\\flagged", "\\noselect", "\\nonexistent"}
SKIP_NAMES = re.compile(
    r"(spam|junk|ind[ée]sirable|corbeille|trash|deleted|supprim|brouillon|draft|bulk mail|bo[îi]te d.envoi|outbox)",
    re.IGNORECASE,
)


def _socket(host: str, port: int, public_only: bool) -> imaplib.IMAP4:
    """Connexion chiffrée vers l'adresse contrôlée ; le certificat est vérifié sur le nom du serveur."""
    address = resolve(host, port, public_only=public_only)
    context = ssl.create_default_context()

    class Pinned(imaplib.IMAP4_SSL):
        def _create_socket(self, timeout: float | None) -> socket.socket:
            raw = socket.create_connection((address, port), timeout)
            return context.wrap_socket(raw, server_hostname=host)

    return Pinned(host, port, ssl_context=context, timeout=TIMEOUT_S)


CONNECT: Any = _socket  # remplacé dans les tests (faux serveur IMAP local)

# Une indexation ouvre le connecteur pour chaque document : la connexion est gardée un instant pour le
# suivant, au lieu de se reconnecter des milliers de fois (les fournisseurs bloquent ce comportement).
_pool: dict[str, tuple[imaplib.IMAP4, float]] = {}
_pool_lock = threading.Lock()
IDLE_S = 60


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _date_label(d: datetime) -> str:
    return f"{d.day}{'er' if d.day == 1 else ''} {MONTHS[d.month - 1]} {d.year}"


def _quote(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _filename(value: str) -> str:
    value = unicodedata.normalize("NFC", value).replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"\s+", " ", re.sub(r'[\x00-\x1f\x7f:*?"<>|]', "", value)).strip(" .")


@dataclass
class _Mail:
    key: str  # Message-ID, ou empreinte des en-têtes s'il manque
    place: tuple[str, int, int]  # dossier, UIDVALIDITY, UID
    subject: str
    sender: tuple[str, str]  # nom, adresse
    recipients: list[tuple[str, str]]
    date: datetime
    parents: list[str]
    bulk: bool
    files: list[Part]


@dataclass
class _Thread:
    id: str
    mails: list[_Mail]


@dataclass
class _Scan:
    threads: dict[str, _Thread] = field(default_factory=dict)
    folders: list[str] = field(default_factory=list)
    messages: int = 0
    skipped_bulk: int = 0
    truncated: bool = False


class ImapConnector(BaseConnector):
    kind: ClassVar[str] = "imap"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=False, access=True, browse=True)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        self.address = str(config.get("address") or "").strip().lower()
        if not ADDRESS.match(self.address):
            raise UnsupportedError("adresse électronique invalide")
        self.mode = str(config.get("mode") or "shared")
        if self.mode not in ("shared", "personal"):
            raise UnsupportedError("mode inconnu (shared ou personal)")
        self.provider = provider_for(self.address)
        self.host = str(config.get("host") or "").strip().lower().rstrip(".")
        if self.host and not is_hostname(self.host):
            raise UnsupportedError("nom du serveur de messagerie invalide (exemple : imap.exemple.fr)")
        if not self.host and self.provider is not None and self.provider.blocked:
            raise UnsupportedError(self.provider.blocked)
        self.port = int(config.get("port") or 993)
        if not 1 <= self.port <= 65535 or self.port == 143:
            raise UnsupportedError("port refusé : la connexion doit être chiffrée (993)")
        self.login = str(config.get("login") or "").strip() or self.address
        self.folders = [str(f) for f in config.get("folders") or [] if str(f).strip()]
        self.days = max(1, min(int(config.get("days") or 365), 3650))
        self.max_messages = max(1, min(int(config.get("max_messages") or 10_000), 50_000))
        self.attachments = bool(config.get("attachments", True))
        self.newsletters = bool(config.get("newsletters", False))
        self.public_only = bool(config.get("public_only", self.mode == "personal"))
        self._imap: imaplib.IMAP4 | None = None
        self._selected: tuple[str, int] | None = None
        self._scan: _Scan | None = None

    # ------------------------------------------------------------------ connexion

    def _pool_key(self) -> str:
        return _hash(
            "\0".join([self.address, self.login, self.host, str(self.port), str(self.secrets.get("password"))])
        )

    def open(self) -> None:
        if self._imap is not None:
            return
        with _pool_lock:
            kept = _pool.pop(self._pool_key(), None)
        if kept is not None and time.monotonic() - kept[1] < IDLE_S:
            try:
                kept[0].noop()
                self._imap = kept[0]
                return
            except (imaplib.IMAP4.error, OSError):
                pass
        self._imap = self._connect()

    def close(self) -> None:
        imap, self._imap, self._selected, self._scan = self._imap, None, None, None
        if imap is None:
            return
        now = time.monotonic()
        with _pool_lock:
            old = [k for k, (_, at) in _pool.items() if now - at > IDLE_S]
            expired = [_pool.pop(k)[0] for k in old]
            if self._pool_key() in _pool or len(_pool) >= 8:
                expired.append(imap)
            else:
                _pool[self._pool_key()] = (imap, now)
        for conn in expired:
            _logout(conn)

    def _connect(self) -> imaplib.IMAP4:
        if not str(self.secrets.get("password") or ""):
            raise AuthenticationError("mot de passe de la boîte mail absent")
        hosts = [self.host] if self.host else candidates(self.address)
        last: ConnectorError | None = None
        for host in hosts:
            try:
                imap = CONNECT(host, self.port, self.public_only)
            except AccessDeniedError:
                raise
            except TransientError as e:
                last = e
                continue
            except ssl.SSLError as e:
                last = ConnectorError(
                    f"certificat du serveur {host} refusé : {getattr(e, 'reason', None) or 'invalide'}"
                )
                continue
            except (imaplib.IMAP4.error, OSError) as e:
                last = TransientError(f"le serveur {host} ne répond pas ({type(e).__name__})")
                continue
            self._sign_in(imap)
            self.host = host
            return imap
        if not self.host and self.provider is None:
            domain = self.address.rpartition("@")[2]
            raise TransientError(
                f"serveur de messagerie de {domain} introuvable : indiquez-le (votre hébergeur l'appelle « serveur "
                "entrant » ou « IMAP »)"
            )
        raise last or TransientError("serveur de messagerie introuvable")

    def _sign_in(self, imap: imaplib.IMAP4) -> None:
        password = str(self.secrets["password"])
        if self.provider is not None and self.provider.app_password:
            password = password.replace(" ", "")  # Google affiche son code en quatre groupes de quatre lettres
        try:
            if password.isascii() and self.login.isascii():
                imap.login(self.login, password)
            else:
                imap.authenticate("PLAIN", lambda _: f"\0{self.login}\0{password}".encode())
        except imaplib.IMAP4.abort as e:
            raise TransientError("la messagerie a coupé la connexion") from e
        except imaplib.IMAP4.error as e:
            _logout(imap)
            raise AuthenticationError(self._refused()) from e
        except OSError as e:
            raise TransientError("la messagerie ne répond plus") from e

    def _refused(self) -> str:
        if self.provider is not None and self.provider.app_password:
            return (
                f"{self.provider.name} a refusé la connexion : il faut un « mot de passe d'application », créé dans "
                "les réglages de sécurité du compte, et non votre mot de passe habituel"
            )
        return "adresse ou mot de passe refusé par la messagerie"

    def _command(self, name: str, *args: Any) -> list[Any]:
        self.open()
        assert self._imap is not None
        try:
            typ, data = getattr(self._imap, name)(*args)
        except imaplib.IMAP4.abort as e:
            self._imap = None
            raise TransientError("la messagerie a coupé la connexion") from e
        except imaplib.IMAP4.error as e:
            raise ConnectorError(f"réponse inattendue de la messagerie : {str(e)[:120]}") from e
        except OSError as e:
            self._imap = None
            raise TransientError("la messagerie ne répond plus") from e
        if typ != "OK":
            raise ConnectorError(f"la messagerie a refusé la commande {name}")
        return data

    # ------------------------------------------------------------------ dossiers

    def _all_folders(self) -> list[tuple[str, set[str]]]:
        found = []
        for line in self._command("list"):
            raw = line[0] + b" " + line[1] if isinstance(line, tuple) else line
            if not isinstance(raw, bytes):
                continue
            m = re.match(rb'^\(([^)]*)\)\s+(?:"(?:[^"\\]|\\.)*"|NIL)\s+(.*)$', raw, re.DOTALL)
            if not m:
                continue
            name = m.group(2).strip().decode("utf-8", "replace")
            if isinstance(line, tuple):
                name = line[1].decode("utf-8", "replace")
            elif name.startswith('"') and name.endswith('"'):
                name = re.sub(r"\\(.)", r"\1", name[1:-1])
            found.append((name, {f.lower() for f in m.group(1).decode("ascii", "replace").split()}))
        return found

    def _useful_folders(self) -> list[str]:
        found = self._all_folders()
        if self.folders:
            known = {n for n, _ in found} | {decode_folder(n) for n, _ in found}
            missing = [f for f in self.folders if f not in known]
            if missing:
                raise ConnectorError(f"dossier introuvable dans la boîte : {', '.join(missing)}")
            return [n for n, _ in found if n in self.folders or decode_folder(n) in self.folders]
        everything = [n for n, flags in found if "\\all" in flags]
        if everything:  # « Tous les messages » de Gmail : contient déjà chaque libellé, sans spam ni corbeille
            return everything[:1]
        return [
            n
            for n, flags in found
            if not flags & SKIP_FLAGS and not SKIP_NAMES.search(decode_folder(n).rsplit("/", 1)[-1])
        ]

    def _select(self, folder: str) -> int:
        """Ouvre un dossier en lecture seule ; renvoie son UIDVALIDITY."""
        if self._selected is not None and self._selected[0] == folder and self._imap is not None:
            return self._selected[1]
        self._command("select", _quote(folder), True)
        assert self._imap is not None
        _, data = self._imap.response("UIDVALIDITY")
        validity = int(data[0]) if data and data[0] and bytes(data[0]).isdigit() else 0
        self._selected = (folder, validity)
        return validity

    # ------------------------------------------------------------------ parcours

    def scan(self) -> _Scan:
        if self._scan is not None:
            return self._scan
        scan = _Scan()
        since = datetime.now(UTC) - timedelta(days=self.days)
        months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
        criteria = f"SINCE {since.day}-{months[since.month - 1]}-{since.year} UNDELETED UNDRAFT"
        mails: dict[str, _Mail] = {}
        for folder in self._useful_folders():
            try:
                validity = self._select(folder)
            except TransientError:
                raise
            except ConnectorError:
                continue  # dossier annoncé mais fermé à ce compte
            scan.folders.append(decode_folder(folder))
            data = self._command("uid", "SEARCH", criteria)
            uids = sorted((int(x) for x in (data[0] or b"").split()), reverse=True)  # les plus récents d'abord
            room = self.max_messages - len(mails)
            scan.truncated |= len(uids) > room
            for start in range(0, len(uids[:room]), BATCH):
                batch = uids[:room][start : start + BATCH]
                rows = self._command(
                    "uid", "FETCH", ",".join(map(str, batch)),
                    f"(UID INTERNALDATE BODYSTRUCTURE BODY.PEEK[HEADER.FIELDS ({HEADERS})])",
                )  # fmt: skip
                for row in parse_fetch(rows):
                    mail = self._mail(row, folder, validity)
                    if mail is not None:
                        mails.setdefault(mail.key, mail)  # même message dans deux dossiers : un seul
        scan.messages = len(mails)
        for thread in self._threads(mails):
            if not self.newsletters and self._is_noise(thread):
                scan.skipped_bulk += len(thread.mails)
                continue
            scan.threads[thread.id] = thread
        self._scan = scan
        return scan

    def _mail(self, row: dict[str, Any], folder: str, validity: int) -> _Mail | None:
        uid, raw = row.get("UID"), row.get("BODY[HEADER]")
        if not uid or not isinstance(raw, bytes):
            return None
        headers: dict[str, str] = {}
        for line in re.sub(rb"\r?\n[ \t]+", b" ", raw).splitlines():
            name, sep, value = line.partition(b":")
            if sep:
                headers.setdefault(name.decode("ascii", "replace").strip().lower(), _header(value.strip()))
        people = [(decode_words(n), a.lower()) for n, a in getaddresses([headers.get("from", "")]) if a]
        own = MSGID.findall(headers.get("message-id", ""))
        parents = MSGID.findall(headers.get("references", "")) + MSGID.findall(headers.get("in-reply-to", ""))
        date = _parse_date(headers.get("date")) or _internal_date(row.get("INTERNALDATE"))
        return _Mail(
            key=own[0] if own else "sans-id-" + _hash(raw.decode("utf-8", "replace"))[:32],
            place=(folder, validity, int(uid)),
            subject=decode_words(headers.get("subject", "")),
            sender=people[0] if people else ("", ""),
            recipients=[
                (decode_words(n), a.lower())
                for n, a in getaddresses([headers.get("to", ""), headers.get("cc", "")])
                if a
            ],
            date=date,
            parents=parents[-50:],
            bulk=bool(headers.get("list-unsubscribe") or headers.get("list-id"))
            or headers.get("precedence", "").lower() in ("bulk", "list", "junk"),
            files=[p for p in walk(row.get("BODYSTRUCTURE")) if self._keep(p)] if self.attachments else [],
        )

    @staticmethod
    def _keep(p: Part) -> bool:
        if not p.filename or p.size > MAX_ATTACHMENT * 4 // 3:
            return False
        ext = Path(_filename(p.filename)).suffix.lower()
        if ext in KEPT:
            return True
        # Image : gardée si c'est une vraie pièce jointe, pas le logo d'une signature.
        return ext in IMAGES and p.size >= MIN_IMAGE and not (p.disposition == "inline" and p.content_id)

    @staticmethod
    def _threads(mails: dict[str, _Mail]) -> list[_Thread]:
        root: dict[str, str] = {}

        def find(k: str) -> str:
            while root.setdefault(k, k) != k:
                root[k] = root[root[k]]
                k = root[k]
            return k

        for mail in mails.values():
            for parent in mail.parents:
                a, b = find(mail.key), find(parent)
                if a != b:
                    root[a] = b
        groups: dict[str, list[_Mail]] = {}
        for mail in mails.values():
            groups.setdefault(find(mail.key), []).append(mail)
        threads = []
        for group in groups.values():
            group.sort(key=lambda m: (m.date, m.place[2]))
            # Identifiant stable : le premier message cité par la conversation, même s'il n'est plus dans la
            # période lue ; le document garde donc son identité quand l'échange vieillit.
            first = next((m.parents[0] for m in group if m.parents), None) or group[0].key
            threads.append(_Thread(_hash(first)[:32], group))
        threads.sort(key=lambda t: t.mails[-1].date, reverse=True)
        return threads

    def _mine(self, mail: _Mail) -> bool:
        return mail.sender[1] in (self.address, self.login.lower())

    def _is_noise(self, thread: _Thread) -> bool:
        return all(m.bulk and not m.files for m in thread.mails) and not any(self._mine(m) for m in thread.mails)

    # ------------------------------------------------------------------ documents

    def _title(self, thread: _Thread) -> str:
        subject = next((REPLY.sub("", m.subject).strip() for m in thread.mails if m.subject), "")
        return subject or f"Message de {self._name(thread.mails[0])}"

    def _name(self, mail: _Mail) -> str:
        if self._mine(mail):
            return "Vous" if self.mode == "personal" else self.address
        return mail.sender[0] or mail.sender[1] or "Expéditeur inconnu"

    @staticmethod
    def _places(mails: list[_Mail]) -> str:
        """Où relire les messages : gardé dans la version, car l'indexation rouvre le connecteur par document."""
        by_folder: dict[tuple[str, int], list[int]] = {}
        for m in mails[-MAX_THREAD:]:
            by_folder.setdefault(m.place[:2], []).append(m.place[2])
        return "\n".join(f"{v} {','.join(map(str, u))} {f}" for (f, v), u in by_folder.items())

    def list_documents(self) -> Iterator[SourceDocument]:
        for thread in self.scan().threads.values():
            title, last = self._title(thread), thread.mails[-1]
            keys = "\n".join(m.key for m in thread.mails)
            folder = decode_folder(last.place[0])
            meta = {"correspondants": sorted({m.sender[1] for m in thread.mails if m.sender[1]})[:20]}
            yield SourceDocument(
                ref=DocumentRef(f"c:{thread.id}", f"{_hash(keys)[:16]}\n{self._places(thread.mails)}"),
                title=title,
                filename=f"{_filename(title)[:120] or 'conversation'}.md",
                extension="md",
                mime_type="text/markdown",
                created_at=thread.mails[0].date,
                modified_at=last.date,
                author=thread.mails[0].sender[0] or thread.mails[0].sender[1] or None,
                doc_class="Courriel",
                location=f"Courriels › {folder}",
                source_metadata=meta,
            )
            seen: set[tuple[str, int]] = set()
            for mail in thread.mails:
                for part in mail.files:
                    name = _filename(part.filename or "") or "piece-jointe"
                    if (name, part.size) in seen:
                        continue  # même fichier renvoyé dans la conversation
                    seen.add((name, part.size))
                    ext = Path(name).suffix.lower()
                    yield SourceDocument(
                        ref=DocumentRef(
                            f"p:{_hash(mail.key)[:32]}:{part.number}",
                            f"{part.size}\n{self._places([mail])}",
                        ),
                        title=f"{Path(name).stem} — de {self._name(mail)}, {_date_label(mail.date)}",
                        filename=name,
                        extension=ext.lstrip("."),
                        mime_type=mimetypes.guess_type(name)[0],
                        size_bytes=part.size * 3 // 4 if part.encoding == "base64" else part.size,
                        created_at=mail.date,
                        modified_at=mail.date,
                        author=mail.sender[0] or mail.sender[1] or None,
                        doc_class="Pièce jointe",
                        location=f"Courriels › {title}",
                        source_metadata={"courriel": title, "expediteur": mail.sender[1]},
                    )

    def _reload(self, version: str | None) -> list[tuple[_Mail, Any]]:
        """Relit les messages d'un document à partir de sa version (dossier, UIDVALIDITY, UID)."""
        found = []
        for line in (version or "").split("\n")[1:]:
            m = re.match(r"^(\d+) ([\d,]+) (.+)$", line)
            if not m:
                continue
            validity, uids, folder = int(m.group(1)), m.group(2), m.group(3)
            if self._select(folder) != validity:
                continue  # dossier recréé : les numéros ne désignent plus les mêmes messages
            rows = self._command(
                "uid", "FETCH", uids, f"(UID INTERNALDATE BODYSTRUCTURE BODY.PEEK[HEADER.FIELDS ({HEADERS})])"
            )
            for row in parse_fetch(rows):
                mail = self._mail(row, folder, validity)
                if mail is not None:
                    found.append((mail, row.get("BODYSTRUCTURE")))
        found.sort(key=lambda x: (x[0].date, x[0].place[2]))
        return found

    def _section(self, mail: _Mail, number: str) -> bytes:
        self._select(mail.place[0])
        rows = parse_fetch(self._command("uid", "FETCH", str(mail.place[2]), f"(UID BODY.PEEK[{number}])"))
        for row in rows:
            value = row.get(f"BODY[{number}]")
            if isinstance(value, bytes):
                return value
        return b""

    def _text(self, mail: _Mail, structure: Any) -> str:
        pieces = []
        for plain, html in alternatives(structure):
            text = ""
            if plain is not None:
                text = tidy(decode_text(self._section(mail, plain.number), plain.encoding, plain.charset))
            if html is not None and len(text) < 200:
                # Version texte absente ou vide de sens (« votre messagerie n'affiche pas ce message ») : la
                # version mise en forme est lue, et la plus complète des deux est gardée.
                rich = html_text(decode_text(self._section(mail, html.number), html.encoding, html.charset))
                text = rich if len(rich) > len(text) else text
            if text:
                pieces.append(text)
        return "\n\n".join(pieces)

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        kind, _, rest = ref.external_id.partition(":")
        version = ref.version
        if version is None:  # appel sans version : la liste la redonne
            version = next((d.ref.version for d in self.list_documents() if d.ref.external_id == ref.external_id), None)
        mails = self._reload(version)
        if not mails:
            raise NotFoundError(ref.external_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        if kind == "p":
            return self._fetch_attachment(rest, mails, dest_dir)
        dest = dest_dir / "conversation.md"
        dest.write_text(self._render(mails), encoding="utf-8")
        return FetchedFile(dest, "text/markdown", dest.stat().st_size)

    def _fetch_attachment(self, rest: str, mails: list[tuple[_Mail, Any]], dest_dir: Path) -> FetchedFile:
        key, _, number = rest.partition(":")
        for mail, structure in mails:
            part = next((p for p in walk(structure) if p.number == number), None)
            if part is None or _hash(mail.key)[:32] != key:
                continue
            content = decode_part(self._section(mail, number), part.encoding)
            if not content:
                break
            if len(content) > MAX_ATTACHMENT:
                raise UnsupportedError("pièce jointe trop volumineuse")
            ext = Path(_filename(part.filename or "")).suffix.lower()
            dest = dest_dir / f"piece{ext if ext in KEPT | IMAGES else '.bin'}"
            dest.write_bytes(content)
            return FetchedFile(dest, mimetypes.guess_type(dest.name)[0], len(content))
        raise NotFoundError(rest)

    def _render(self, mails: list[tuple[_Mail, Any]]) -> str:
        only = [m for m, _ in mails]
        thread = _Thread("", only)
        present = {m.key for m in only}
        out = [f"# {self._title(thread)}"]
        last = only[-1]
        when = _date_label(last.date)
        if self._mine(last):
            out.append(f"Dernier message : envoyé par {self._name(last)} le {when}.")
        elif not last.bulk:
            who = "vous n'avez pas encore répondu" if self.mode == "personal" else "pas encore de réponse"
            out.append(f"Dernier message : reçu de {self._name(last)} le {when} ; {who}.")
        for mail, structure in mails:
            text = self._text(mail, structure)
            if any(p in present for p in mail.parents):
                text = without_quote(text)
            to = ", ".join(n or a for n, a in mail.recipients[:6])
            out.append(f"## {self._name(mail)}, le {_date_label(mail.date)} à {mail.date:%H:%M}")
            if to:
                out.append(f"À : {to}")
            # Un message ne doit pas créer de titres dans le document.
            out.append(re.sub(r"^#", r"\\#", text, flags=re.MULTILINE) or "(message sans texte)")
            names = [_filename(p.filename or "") for p in mail.files]
            if names:
                out.append("Pièces jointes : " + ", ".join(names))
        return "\n\n".join(out) + "\n"

    def list_changes(self, cursor) -> ChangeBatch:
        raise UnsupportedError("une boîte mail n'a pas de journal de changements commun : comparaison complète")

    def browse(self, container: str | None = None) -> list[BrowseItem]:
        return [
            BrowseItem(name, decode_folder(name), "container")
            for name, flags in self._all_folders()
            if not flags & {"\\noselect", "\\nonexistent"}
        ]

    def test_connection(self) -> ConnectionReport:
        try:
            folders = [decode_folder(f) for f in self._useful_folders()]
        except ConnectorError as e:
            return ConnectionReport(False, str(e))
        if not folders:
            return ConnectionReport(False, "Connexion réussie, mais aucun dossier de courriels à lire")
        n = len(folders)
        return ConnectionReport(
            True,
            f"Connexion à {self.address} réussie : {n} dossier{'s' if n > 1 else ''} à lire, sur {self.days} jours. "
            "Lecture seule : rien n'est marqué lu, déplacé ni supprimé.",
            {"dossiers": n, "serveur": self.host},
        )

    def scan_report(self) -> dict[str, Any]:
        scan = self.scan()
        return {
            "dossiers": len(scan.folders),
            "messages": scan.messages,
            "conversations": len(scan.threads),
            "pieces_jointes": sum(len(m.files) for t in scan.threads.values() for m in t.mails),
            "publicites_ecartees": scan.skipped_bulk,
            "tronque": scan.truncated,
        }

    # ------------------------------------------------------------------ droits

    def _account(self) -> ExternalPrincipalRef:
        return ExternalPrincipalRef("user", self.address)

    def list_principals(self) -> PrincipalSnapshot:
        if self.mode != "personal":
            return PrincipalSnapshot()
        me = self._account()
        return PrincipalSnapshot((me,), (), {me: PrincipalInfo(self.address, self.address, self.address)})

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        if self.mode == "personal":
            entry, raw = AccessEntry(self._account()), {"compte": self.address}
        else:
            entry, raw = AccessEntry("space"), {"regle": "boîte partagée : membres de l'espace"}
        return [DocumentAccess(r, (entry,), True, None, raw) for r in refs]


# ------------------------------------------------------------------ outils


def _logout(imap: imaplib.IMAP4) -> None:
    with contextlib.suppress(imaplib.IMAP4.error, OSError):
        imap.logout()


def _header(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        d = _aware(parsedate_to_datetime(value))
    except (TypeError, ValueError):
        return None
    # Date d'en-tête farfelue (horloge fausse) : celle du serveur est préférée.
    return d if datetime(1990, 1, 1, tzinfo=UTC) < d < datetime.now(UTC) + timedelta(days=2) else None


def _internal_date(raw: Any) -> datetime:
    try:
        return datetime.strptime(raw.decode().strip(), "%d-%b-%Y %H:%M:%S %z")
    except (AttributeError, UnicodeDecodeError, ValueError):
        return datetime.fromtimestamp(0, UTC)


__all__ = ["ImapConnector", "candidates", "provider_for"]
