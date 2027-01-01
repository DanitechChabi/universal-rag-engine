# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux serveur SMTP pour les tests (ADR-0075) : vrai protocole sur une socket locale, messages gardés.

Suffisant pour `smtplib` : EHLO/HELO, AUTH PLAIN, MAIL, RCPT, DATA, RSET, NOOP, QUIT. Pas de chiffrement
(boucle locale seulement). Les messages reçus sont aussi écrits dans `outbox` s'il est fourni, pour que
les tests de bout en bout les lisent depuis le navigateur de test.
"""

from __future__ import annotations

import base64
import email
import email.policy
import json
import socketserver
import threading
from pathlib import Path


class FakeSMTP:
    def __init__(self, username: str | None = None, password: str | None = None, outbox: Path | None = None):
        self.username, self.password, self.outbox = username, password, outbox
        self.messages: list[email.message.EmailMessage] = []
        self.envelopes: list[tuple[str, list[str]]] = []
        owner = self

        class Handler(socketserver.StreamRequestHandler):
            def reply(self, line: str) -> None:
                self.wfile.write((line + "\r\n").encode())

            def handle(self) -> None:
                self.reply("220 faux-smtp pret")
                authed = owner.username is None
                sender, rcpts = None, []
                while True:
                    raw = self.rfile.readline()
                    if not raw:
                        return
                    line = raw.decode("utf-8", "replace").rstrip("\r\n")
                    verb = line.split(" ", 1)[0].upper()
                    if verb in ("EHLO", "HELO"):
                        self.reply("250-faux-smtp")
                        self.reply("250 AUTH PLAIN")
                    elif verb == "AUTH":
                        parts = line.split()
                        blob = parts[2] if len(parts) > 2 else ""
                        try:
                            _, user, pwd = base64.b64decode(blob).decode().split("\0")
                        except ValueError:
                            user = pwd = None
                        if user == owner.username and pwd == owner.password:
                            authed = True
                            self.reply("235 ok")
                        else:
                            self.reply("535 identifiants refuses")
                    elif verb == "MAIL":
                        if not authed:
                            self.reply("530 authentification requise")
                            continue
                        sender, rcpts = line.split(":", 1)[1].strip().strip("<>").split(">")[0], []
                        self.reply("250 ok")
                    elif verb == "RCPT":
                        rcpts.append(line.split(":", 1)[1].strip().strip("<>"))
                        self.reply("250 ok")
                    elif verb == "DATA":
                        self.reply("354 fin par un point seul")
                        data = []
                        while True:
                            chunk = self.rfile.readline()
                            if chunk in (b".\r\n", b".\n", b""):
                                break
                            data.append(chunk[1:] if chunk.startswith(b"..") else chunk)
                        message = email.message_from_bytes(b"".join(data), policy=email.policy.default)
                        owner._keep(sender or "", rcpts, message)
                        self.reply("250 recu")
                    elif verb == "RSET":
                        sender, rcpts = None, []
                        self.reply("250 ok")
                    elif verb == "NOOP":
                        self.reply("250 ok")
                    elif verb == "QUIT":
                        self.reply("221 au revoir")
                        return
                    else:
                        self.reply("502 inconnu")

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self.server = Server(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self._lock = threading.Lock()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _keep(self, sender: str, rcpts: list[str], message) -> None:
        with self._lock:
            self.messages.append(message)
            self.envelopes.append((sender, rcpts))
            if self.outbox is not None:
                self.outbox.mkdir(parents=True, exist_ok=True)
                n = len(self.messages)
                (self.outbox / f"{n:04d}.eml").write_bytes(message.as_bytes())
                summary = {"to": str(message["To"]), "subject": str(message["Subject"]), "text": body(message)}
                (self.outbox / f"{n:04d}.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")

    def last(self, to: str):
        """Dernier message pour cette adresse, ou None."""
        with self._lock:
            for message in reversed(self.messages):
                if message["To"] == to:
                    return message
        return None

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def body(message, subtype: str = "plain") -> str:
    part = message.get_body(preferencelist=(subtype,))
    return part.get_content() if part is not None else ""
