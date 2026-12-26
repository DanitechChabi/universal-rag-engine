# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Serveur https d'essai, avec un certificat signé par « l'entreprise » (ADR-0114). Sert un faux logiciel (une fonction
``httpx.Request -> httpx.Response``) sur une vraie connexion chiffrée : la vérification du certificat est la vraie."""

from __future__ import annotations

import datetime as dt
import ipaddress
import ssl
import tempfile
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def certificate(
    name: str = "127.0.0.1", *, days: int = 30, organization: str = "Mairie d'essai"
) -> tuple[bytes, bytes]:
    """(certificat, clé) en PEM ; ``days`` négatif : déjà expiré."""
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name(
        [x509.NameAttribute(NameOID.ORGANIZATION_NAME, organization), x509.NameAttribute(NameOID.COMMON_NAME, name)]
    )
    try:
        alternative: x509.GeneralName = x509.IPAddress(ipaddress.ip_address(name))
    except ValueError:
        alternative = x509.DNSName(name)
    now = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=400))
        .not_valid_after(now + dt.timedelta(days=days))
        .add_extension(x509.SubjectAlternativeName([alternative]), critical=False)
        .sign(key, hashes.SHA256())
    )
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    return cert.public_bytes(serialization.Encoding.PEM), private


class HttpsServer:
    """``with HttpsServer(faux.handle) as s`` : ``s.url``, et ``s.present(certificat)`` pour en changer."""

    def __init__(self, handle: Callable[[httpx.Request], httpx.Response], pair: tuple[bytes, bytes] | None = None):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def answer(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                url = f"https://{self.headers['Host']}{self.path}"
                r = handle(httpx.Request(self.command, url, headers=dict(self.headers), content=body))
                self.send_response(r.status_code)
                for k, v in r.headers.items():
                    if k.lower() not in ("content-length", "transfer-encoding", "connection"):
                        self.send_header(k, v)
                self.send_header("Content-Length", str(len(r.content)))
                self.end_headers()
                self.wfile.write(r.content)

            do_GET = do_POST = do_PUT = do_DELETE = do_PROPFIND = answer

            def log_message(self, *args) -> None:
                pass

        class Quiet(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address) -> None:  # connexion coupée après lecture du certificat
                pass

        self.server = Quiet(("127.0.0.1", 0), Handler)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.present(pair or certificate())
        self.server.socket = self.context.wrap_socket(
            self.server.socket, server_side=True, do_handshake_on_connect=False
        )
        self.port = self.server.server_port
        self.url = f"https://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def present(self, pair: tuple[bytes, bytes]) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for name, data in zip(("cert.pem", "cle.pem"), pair, strict=True):
                Path(folder, name).write_bytes(data)
            self.context.load_cert_chain(Path(folder, "cert.pem"), Path(folder, "cle.pem"))

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def __enter__(self) -> HttpsServer:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
