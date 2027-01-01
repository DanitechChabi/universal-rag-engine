# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Secrets du profil local, chiffrés par DPAPI sous Windows (portée utilisateur), fichier 600 ailleurs.

Le fichier ``profile.json`` ne contient jamais de secret en clair sous Windows : la valeur
``secrets`` est le résultat de CryptProtectData, que seul le même compte Windows peut déchiffrer.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

VERSION = 1


@dataclass
class ProfileSecrets:
    master_key: str  # 64 caractères hexadécimaux (clé maîtresse des secrets applicatifs)
    pg_superuser_password: str
    pg_app_password: str
    qdrant_api_key: str
    admin_password: str  # compte local ; jamais affiché (session ouverte par le secret de démarrage)

    @classmethod
    def new(cls) -> ProfileSecrets:
        return cls(
            master_key=secrets.token_hex(32),
            pg_superuser_password=secrets.token_urlsafe(32),
            pg_app_password=secrets.token_urlsafe(32),
            qdrant_api_key=secrets.token_urlsafe(32),
            admin_password=secrets.token_urlsafe(32),
        )


# ----------------------------------------------------------------- DPAPI (Windows)


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = Blob()
    entropy_raw = b"Ragoria profil local"
    ebuf = ctypes.create_string_buffer(entropy_raw, len(entropy_raw))
    entropy = Blob(len(entropy_raw), ctypes.cast(ebuf, ctypes.POINTER(ctypes.c_char)))
    flags = 0x1  # CRYPTPROTECT_UI_FORBIDDEN
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    args = (
        (ctypes.byref(blob_in), "Ragoria", ctypes.byref(entropy), None, None, flags, ctypes.byref(blob_out))
        if protect
        else (ctypes.byref(blob_in), None, ctypes.byref(entropy), None, None, flags, ctypes.byref(blob_out))
    )
    if not fn(*args):
        raise OSError(f"DPAPI : échec ({ctypes.GetLastError()})")  # type: ignore[attr-defined]
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def protect(data: bytes) -> tuple[str, str]:
    if sys.platform == "win32":
        return "dpapi", base64.b64encode(_dpapi(data, True)).decode()
    return "file600", base64.b64encode(data).decode()


def unprotect(scheme: str, value: str) -> bytes:
    raw = base64.b64decode(value)
    if scheme == "dpapi":
        return _dpapi(raw, False)
    if scheme == "file600":
        return raw
    raise ValueError(f"protection inconnue : {scheme}")


# ----------------------------------------------------------------- fichier


def _write_private(path: Path, text: str) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def load(path: Path) -> ProfileSecrets | None:
    if not path.exists():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("version") != VERSION:
        raise ValueError(f"version de profil non prise en charge : {doc.get('version')}")
    if sys.platform != "win32" and path.stat().st_mode & 0o077:
        raise PermissionError(f"{path} est lisible par d'autres utilisateurs (mode 600 attendu)")
    data = json.loads(unprotect(doc["protection"], doc["secrets"]))
    return ProfileSecrets(**data)


def save(path: Path, value: ProfileSecrets) -> None:
    scheme, blob = protect(json.dumps(asdict(value)).encode())
    _write_private(path, json.dumps({"version": VERSION, "protection": scheme, "secrets": blob}, indent=1))
