# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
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
import imaplib
import mimetypes
import re
import socket
import ssl
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import getaddresses
from pathlib import Path
from typing import Any, ClassVar

from urag_connectors_base import (
    AccessDeniedError,
    AuthenticationError,
    BrowseItem,
    Capabilities,
    ChangeBatch,
    ConnectionReport,
    ConnectorError,
    DocumentRef,
    FetchedFile,
    NotFoundError,
    SourceDocument,
    TransientError,
    UnsupportedError,
)
from urag_connectors_base.net import is_hostname, resolve

from .mails import (
    IMAGES,
    KEPT,
    MAX_ATTACHMENT,
    MAX_THREAD,
    MSGID,
    Mail,
    MailConnector,
    Thread,
    clean_filename,
    digest,
    is_bulk,
    parse_date,
)  # fmt: skip
from .protocol import (
    alternatives,
    decode_folder,
    decode_part,
    decode_text,
    decode_words,
    html_text,
    parse_fetch,
    tidy,
    walk,
)
from .providers import candidates, provider_for

TIMEOUT_S = 40
BATCH = 200  # messages par requête FETCH
HEADERS = "MESSAGE-ID IN-REPLY-TO REFERENCES SUBJECT FROM TO CC DATE LIST-UNSUBSCRIBE LIST-ID PRECEDENCE"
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


def _quote(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


@dataclass
class _Scan:
    threads: dict[str, Thread] = field(default_factory=dict)
    folders: list[str] = field(default_factory=list)
    messages: int = 0
    skipped_bulk: int = 0
    truncated: bool = False


class ImapConnector(MailConnector):
    kind: ClassVar[str] = "imap"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=False, access=True, browse=True)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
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
        self.own.add(self.login.lower())
        self.folders = [str(f) for f in config.get("folders") or [] if str(f).strip()]
        self.public_only = bool(config.get("public_only", self.mode == "personal"))
        self._imap: imaplib.IMAP4 | None = None
        self._selected: tuple[str, int] | None = None
        self._scan: _Scan | None = None

    # ------------------------------------------------------------------ connexion

    def _pool_key(self) -> str:
        return digest(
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
        self._selected = None  # refusé : le serveur n'a plus aucun dossier ouvert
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
        mails: dict[str, Mail] = {}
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
        self._scan, self.truncated = scan, scan.truncated
        return scan

    def _mail(self, row: dict[str, Any], folder: str, validity: int) -> Mail | None:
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
        date = parse_date(headers.get("date")) or _internal_date(row.get("INTERNALDATE"))
        return Mail(
            key=own[0] if own else "sans-id-" + digest(raw.decode("utf-8", "replace"))[:32],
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
            bulk=is_bulk(headers),
            files=[p for p in walk(row.get("BODYSTRUCTURE")) if self._keep(p)] if self.attachments else [],
        )

    # ------------------------------------------------------------------ documents

    @staticmethod
    def _places(mails: list[Mail]) -> str:
        """Où relire les messages : gardé dans la version, car l'indexation rouvre le connecteur par document."""
        by_folder: dict[tuple[str, int], list[int]] = {}
        for m in mails[-MAX_THREAD:]:
            by_folder.setdefault(m.place[:2], []).append(m.place[2])
        return "\n".join(f"{v} {','.join(map(str, u))} {f}" for (f, v), u in by_folder.items())

    def list_documents(self) -> Iterator[SourceDocument]:
        for thread in self.scan().threads.values():
            keys = "\n".join(m.key for m in thread.mails)
            folder = decode_folder(thread.mails[-1].place[0])
            version = f"{digest(keys)[:16]}\n{self._places(thread.mails)}"
            yield self._conversation(thread, version, f"Courriels › {folder}", {})
            for mail, part, name in self._files(thread):
                ref = DocumentRef(f"p:{digest(mail.key)[:32]}:{part.number}", f"{part.size}\n{self._places([mail])}")
                yield self._attachment(thread, mail, part, name, ref)

    def _reload(self, version: str | None) -> list[tuple[Mail, Any]]:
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

    def _section(self, mail: Mail, number: str) -> bytes:
        self._select(mail.place[0])
        rows = parse_fetch(self._command("uid", "FETCH", str(mail.place[2]), f"(UID BODY.PEEK[{number}])"))
        for row in rows:
            value = row.get(f"BODY[{number}]")
            if isinstance(value, bytes):
                return value
        return b""

    def _text(self, mail: Mail, structure: Any) -> str:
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
        structures = {id(m): structure for m, structure in mails}
        text = self._render([m for m, _ in mails], lambda m: self._text(m, structures[id(m)]))
        dest.write_text(text, encoding="utf-8")
        return FetchedFile(dest, "text/markdown", dest.stat().st_size)

    def _fetch_attachment(self, rest: str, mails: list[tuple[Mail, Any]], dest_dir: Path) -> FetchedFile:
        key, _, number = rest.partition(":")
        for mail, structure in mails:
            part = next((p for p in walk(structure) if p.number == number), None)
            if part is None or digest(mail.key)[:32] != key:
                continue
            content = decode_part(self._section(mail, number), part.encoding)
            if not content:
                break
            if len(content) > MAX_ATTACHMENT:
                raise UnsupportedError("pièce jointe trop volumineuse")
            ext = Path(clean_filename(part.filename or "")).suffix.lower()
            dest = dest_dir / f"piece{ext if ext in KEPT | IMAGES else '.bin'}"
            dest.write_bytes(content)
            return FetchedFile(dest, mimetypes.guess_type(dest.name)[0], len(content))
        raise NotFoundError(rest)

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


# ------------------------------------------------------------------ outils


def _logout(imap: imaplib.IMAP4) -> None:
    with contextlib.suppress(imaplib.IMAP4.error, OSError):
        imap.logout()


def _header(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def _internal_date(raw: Any) -> datetime:
    try:
        return datetime.strptime(raw.decode().strip(), "%d-%b-%Y %H:%M:%S %z")
    except (AttributeError, UnicodeDecodeError, ValueError):
        return datetime.fromtimestamp(0, UTC)


__all__ = ["ImapConnector", "candidates", "provider_for"]
