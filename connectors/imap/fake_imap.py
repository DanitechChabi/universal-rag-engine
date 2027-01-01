# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux serveur IMAP pour les tests : un vrai serveur TCP local qui parle le sous-ensemble utilisé.

Il **refuse** toute commande qui modifierait la boîte (``SELECT``, ``STORE``, ``BODY[...]`` sans
``PEEK``) : le connecteur ne peut pas s'en servir sans faire échouer les tests.
"""

from __future__ import annotations

import email
import email.policy
import re
import socketserver
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage


@dataclass
class Box:
    flags: str = "\\HasNoChildren"
    validity: int = 7
    next_uid: int = 1
    mails: dict[int, bytes] = field(default_factory=dict)
    drafts: set[int] = field(default_factory=set)


def _q(value: str | None) -> bytes:
    if value is None:
        return b"NIL"
    return b'"' + value.replace("\\", "\\\\").replace('"', '\\"').encode("utf-8") + b'"'


def _params(pairs) -> bytes:
    inner = b" ".join(_q(k) + b" " + _q(v) for k, v in pairs)
    return b"(" + inner + b")" if inner else b"NIL"


def _raw_param(part, header: str) -> list[tuple[str, str]]:
    """Paramètres tels qu'écrits dans l'en-tête (RFC 2231 compris), comme un vrai serveur."""
    raw = re.sub(r"\r?\n[ \t]+", " ", str(dict(part._headers).get(header, "")))
    return [(k, v.strip('"')) for k, v in re.findall(r';\s*([\w*]+)=("[^"]*"|[^;\s]+)', raw)]


def structure(part) -> bytes:
    if part.is_multipart() and part.get_content_maintype() == "multipart":
        return b"(" + b"".join(structure(p) for p in part.get_payload()) + b" " + _q(part.get_content_subtype()) + b")"
    payload = part.get_payload() if not part.is_multipart() else ""
    body = payload if isinstance(payload, str) else ""
    disposition = part.get_content_disposition()
    fields = [
        _q(part.get_content_maintype()),
        _q(part.get_content_subtype()),
        _params(_raw_param(part, "Content-Type")),
        _q(part.get("Content-ID")),
        b"NIL",
        _q(str(part.get("Content-Transfer-Encoding", "7bit"))),
        str(len(body.encode("utf-8", "surrogateescape"))).encode(),
    ]
    if part.get_content_maintype() == "text":
        fields.append(str(body.count("\n")).encode())
    fields.append(b"NIL")  # md5
    where = _params(_raw_param(part, "Content-Disposition"))
    fields.append(b"(" + _q(disposition) + b" " + where + b")" if disposition else b"NIL")
    return b"(" + b" ".join(fields) + b")"


def section(message, number: str) -> bytes:
    node = message
    for n in number.split("."):
        node = node.get_payload()[int(n) - 1] if node.is_multipart() else node
    return node.get_payload().encode("utf-8", "surrogateescape")


class FakeImap:
    def __init__(self, login: str = "ama@exemple.test", password: str = "code-application") -> None:  # noqa: S107
        self.login, self.password = login, password
        self.boxes: dict[str, Box] = {"INBOX": Box()}
        self.logins = 0
        self.commands: list[str] = []
        self.port = 0
        self._server: socketserver.ThreadingTCPServer | None = None
        self._ids = 0

    # ---------------------------------------------------------------- contenu

    def folder(self, name: str, flags: str = "\\HasNoChildren") -> None:
        self.boxes[name] = Box(flags)

    def message(
        self, sender: str, subject: str, text: str, *, to: str = "Ama <ama@exemple.test>", html: str | None = None,
        reply_to: str | None = None, files=(), days_ago: float = 1, folder: str = "INBOX", headers=None,
        inline=(), message_id: str | None = None,
    ) -> tuple[str, int]:  # fmt: skip
        self._ids += 1
        m = EmailMessage(policy=email.policy.SMTP)
        m["From"], m["To"], m["Subject"] = sender, to, subject
        m["Date"] = datetime.now(UTC) - timedelta(days=days_ago)
        mid = message_id or f"<{self._ids}@exemple.test>"
        m["Message-ID"] = mid
        if reply_to:
            m["In-Reply-To"] = reply_to
            m["References"] = reply_to
        for k, v in (headers or {}).items():
            m[k] = v
        m.set_content(text)
        if html is not None:
            m.add_alternative(html, subtype="html")
        for name, mime, data in files:
            main, _, sub = mime.partition("/")
            m.add_attachment(data, maintype=main, subtype=sub, filename=name)
        for name, mime, data in inline:
            main, _, sub = mime.partition("/")
            m.add_attachment(data, maintype=main, subtype=sub, filename=name, disposition="inline", cid="<logo@x>")
        return mid, self.put(m.as_bytes(), folder)

    def put(self, raw: bytes, folder: str = "INBOX") -> int:
        box = self.boxes[folder]
        uid = box.next_uid
        box.next_uid += 1
        box.mails[uid] = raw
        return uid

    def delete(self, uid: int, folder: str = "INBOX") -> None:
        del self.boxes[folder].mails[uid]

    # ---------------------------------------------------------------- serveur

    def start(self) -> FakeImap:
        fake = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                self.wfile.write(b"* OK Faux IMAP pret\r\n")
                box: Box | None = None
                signed = False
                while line := self.rfile.readline():
                    tag, _, rest = line.decode("utf-8", "replace").strip().partition(" ")
                    fake.commands.append(re.sub(r"^LOGIN .*", "LOGIN …", rest))
                    name = rest.split(" ", 1)[0].upper()
                    ok = f"{tag} OK {name} fait\r\n".encode()
                    if name == "CAPABILITY":
                        self.wfile.write(b"* CAPABILITY IMAP4rev1\r\n" + ok)
                    elif name == "LOGIN":
                        fake.logins += 1
                        user, password = re.findall(r'"((?:[^"\\]|\\.)*)"|(\S+)', rest[6:])[:2]
                        given = (user[0] or user[1], re.sub(r"\\(.)", r"\1", password[0] or password[1]))
                        signed = given == (fake.login, fake.password)
                        self.wfile.write(ok if signed else f"{tag} NO [AUTHENTICATIONFAILED] refus\r\n".encode())
                    elif name == "LOGOUT":
                        self.wfile.write(b"* BYE\r\n" + ok)
                        return
                    elif name == "NOOP":
                        self.wfile.write(ok)
                    elif not signed:
                        self.wfile.write(f"{tag} NO connexion requise\r\n".encode())
                    elif name == "LIST":
                        for n, b in fake.boxes.items():
                            self.wfile.write(f'* LIST ({b.flags}) "/" "{n}"\r\n'.encode())
                        self.wfile.write(ok)
                    elif name == "EXAMINE":
                        found = fake.boxes.get(rest.split(" ", 1)[1].strip('"'))
                        if found is None or "\\Noselect" in found.flags:
                            self.wfile.write(f"{tag} NO dossier inconnu\r\n".encode())
                            continue
                        box = found
                        self.wfile.write(
                            f"* {len(box.mails)} EXISTS\r\n* OK [UIDVALIDITY {box.validity}] ok\r\n".encode()
                            + f"{tag} OK [READ-ONLY] fait\r\n".encode()
                        )
                    elif rest.upper().startswith("UID SEARCH") and box is not None:
                        since = datetime.strptime(re.search(r"SINCE (\S+)", rest).group(1), "%d-%b-%Y").date()
                        hits = [
                            u for u, raw in box.mails.items()
                            if email.message_from_bytes(raw, policy=email.policy.default)["Date"].datetime.date()
                            >= since and u not in box.drafts
                        ]  # fmt: skip
                        self.wfile.write(f"* SEARCH {' '.join(map(str, hits))}\r\n".encode() + ok)
                    elif rest.upper().startswith("UID FETCH") and box is not None:
                        _, _, uids, what = rest.split(" ", 3)
                        assert "BODY[" not in what, "BODY sans PEEK marquerait le message comme lu"
                        for i, uid in enumerate(int(u) for u in uids.split(",")):
                            if uid in box.mails:
                                self.wfile.write(fake._fetch(i + 1, uid, box.mails[uid], what))
                        self.wfile.write(ok)
                    else:
                        self.wfile.write(f"{tag} BAD commande refusee\r\n".encode())

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads, allow_reuse_address = True, True

        self._server = Server(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, args=(0.02,), daemon=True).start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()

    @staticmethod
    def _fetch(seq: int, uid: int, raw: bytes, what: str) -> bytes:
        m = email.message_from_bytes(raw, policy=email.policy.compat32)
        out = [f"UID {uid}".encode()]
        if "INTERNALDATE" in what:
            out.append(b'INTERNALDATE "01-Jan-2026 10:00:00 +0000"')
        if "BODYSTRUCTURE" in what:
            out.append(b"BODYSTRUCTURE " + structure(m))
        wanted = re.search(r"BODY\.PEEK\[(HEADER\.FIELDS \(([^)]*)\)|[\d.]+)\]", what)
        if wanted:
            if wanted.group(2):
                names = wanted.group(2).lower().split()
                head = raw.split(b"\r\n\r\n", 1)[0] + b"\r\n"
                fields = re.findall(rb"(?m)^[^\s:]+:[^\r]*(?:\r\n[ \t][^\r]*)*\r\n", head)
                data = b"".join(f for f in fields if f.split(b":")[0].decode().lower() in names) + b"\r\n"
            else:
                data = section(m, wanted.group(1))
            out.append(f"BODY[{wanted.group(1)}] {{{len(data)}}}\r\n".encode() + data)
        return f"* {seq} FETCH (".encode() + b" ".join(out) + b")\r\n"
