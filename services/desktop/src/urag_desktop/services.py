"""PostgreSQL et Qdrant embarqués : processus enfants sur 127.0.0.1, ports libres choisis au démarrage."""

from __future__ import annotations

import logging
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

log = logging.getLogger("urag.desktop")
EXE = ".exe" if sys.platform == "win32" else ""
# Pas de fenêtre de console pour les processus enfants sous Windows.
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _run(args: list[str], env: dict[str, str] | None = None, timeout: float = 300) -> str:
    proc = subprocess.run(  # noqa: S603 - binaires embarqués, arguments construits ici
        args, capture_output=True, text=True, env=env, timeout=timeout, creationflags=NO_WINDOW, check=False
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{Path(args[0]).name} a échoué ({proc.returncode}) : {proc.stderr.strip()[-2000:]}")
    return proc.stdout


def _run_logged(args: list[str], log_file: Path, timeout: float, env: dict[str, str] | None = None) -> None:
    """Pour ``pg_ctl start`` et ``stop`` : sorties vers un fichier, jamais vers un tube.

    Sous Windows, le serveur lancé par pg_ctl hérite des descripteurs standard : avec des tubes,
    Python attendrait leur fermeture, donc l'arrêt du serveur, et le démarrage ne rendrait jamais
    la main.
    """
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("ab") as out:
        proc = subprocess.Popen(  # noqa: S603 - binaires embarqués, arguments construits ici
            args, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=NO_WINDOW, env=env
        )
        try:
            code = proc.wait(timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise TimeoutError(f"{Path(args[0]).name} ne répond pas ; voir {log_file}") from None
    if code != 0:
        tail = log_file.read_text(encoding="utf-8", errors="replace")[-2000:]
        raise RuntimeError(f"{Path(args[0]).name} a échoué ({code}) : {tail.strip()}")


def pg_env(extra: dict[str, str] | None = None) -> dict[str, str] | None:
    """Environnement des binaires PostgreSQL. ``URAG_PG_PRELOAD`` (mode hébergé, ADR-0045) : bibliothèque
    chargée pour eux seuls quand l'hébergeur exécute l'image en root sans changement d'utilisateur possible."""
    preload = os.environ.get("URAG_PG_PRELOAD")
    if not preload and not extra:
        return None
    env = dict(os.environ, **(extra or {}))
    if preload:
        env["LD_PRELOAD"] = preload
    return env


class Postgres:
    def __init__(self, bin_dir: Path, data_dir: Path, log_file: Path) -> None:
        self.bin = bin_dir
        self.data = data_dir
        self.log_file = log_file
        self.port = 0

    def tool(self, name: str) -> str:
        path = self.bin / f"{name}{EXE}"
        if not path.is_file():
            raise FileNotFoundError(f"binaire PostgreSQL introuvable : {path}")
        return str(path)

    @property
    def initialized(self) -> bool:
        return (self.data / "PG_VERSION").is_file()

    def init(self, superuser_password: str) -> None:
        self.data.mkdir(parents=True, exist_ok=True)
        # Mot de passe passé par un fichier privé, jamais en argument.
        fd, pwfile = tempfile.mkstemp(prefix="pw", dir=self.data.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(superuser_password)
            _run([self.tool("initdb"), "-D", str(self.data), "-U", "postgres", f"--pwfile={pwfile}",
                  "--auth=scram-sha-256", "-E", "UTF8", "--locale=C", "--no-instructions"], env=pg_env())  # fmt: skip
        finally:
            os.unlink(pwfile)
        with (self.data / "postgresql.conf").open("a", encoding="utf-8") as f:
            f.write(
                "\n# Ragoria Desktop (ADR-0033)\n"
                "listen_addresses = '127.0.0.1'\n"
                "max_connections = 40\n"
                "shared_buffers = 128MB\n"
                "unix_socket_directories = ''\n"  # TCP local seulement, aucun fichier de socket
                "logging_collector = off\n"
            )

    def start(self, timeout: float = 60) -> None:
        self.port = free_port()
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        _run_logged([self.tool("pg_ctl"), "-D", str(self.data), "-l", str(self.log_file), "-w", "-t", str(int(timeout)),
                     "-o", f"-p {self.port} -c listen_addresses=127.0.0.1", "start"],
                    self.log_file.with_name("pg_ctl.log"), timeout + 30, env=pg_env())  # fmt: skip
        log.info("PostgreSQL démarré", extra={"port": self.port})

    def stop(self) -> None:
        if not self.initialized or not (self.data / "postmaster.pid").exists():
            return
        try:
            _run_logged([self.tool("pg_ctl"), "-D", str(self.data), "-m", "fast", "-w", "-t", "60", "stop"],
                        self.log_file.with_name("pg_ctl.log"), 90, env=pg_env())  # fmt: skip
        except Exception:  # noqa: BLE001 - arrêt au mieux
            log.exception("arrêt de PostgreSQL en échec")

    def url(self, user: str, password: str, database: str = "urag") -> str:
        from urllib.parse import quote

        return f"postgresql+psycopg://{user}:{quote(password, safe='')}@127.0.0.1:{self.port}/{database}"

    def dump(self, password: str, target: Path) -> None:
        env = pg_env({"PGPASSWORD": password})
        target.parent.mkdir(parents=True, exist_ok=True)
        _run([self.tool("pg_dump"), "-h", "127.0.0.1", "-p", str(self.port), "-U", "postgres", "-Fc",
              "-f", str(target), "urag"], env=env, timeout=3600)  # fmt: skip


class Qdrant:
    def __init__(self, exe: Path, storage: Path, api_key: str, log_file: Path) -> None:
        self.exe = exe
        self.storage = storage
        self.api_key = api_key
        self.log_file = log_file
        self.port = 0
        self.proc: subprocess.Popen | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self, timeout: float = 60) -> None:
        if not self.exe.is_file():
            raise FileNotFoundError(f"binaire Qdrant introuvable : {self.exe}")
        self.port, grpc = free_port(), free_port()
        self.storage.mkdir(parents=True, exist_ok=True)
        # Configuration par variables d'environnement QDRANT__… (documentation Qdrant, « Configuration »).
        env = dict(
            os.environ,
            QDRANT__SERVICE__HOST="127.0.0.1",
            QDRANT__SERVICE__HTTP_PORT=str(self.port),
            QDRANT__SERVICE__GRPC_PORT=str(grpc),
            QDRANT__SERVICE__API_KEY=self.api_key,
            QDRANT__STORAGE__STORAGE_PATH=str(self.storage / "storage"),
            QDRANT__STORAGE__SNAPSHOTS_PATH=str(self.storage / "snapshots"),
            QDRANT__TELEMETRY_DISABLED="true",
            QDRANT__LOG_LEVEL="WARN",
        )
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        out = self.log_file.open("ab")
        self.proc = subprocess.Popen(  # noqa: S603
            [str(self.exe)], cwd=self.storage, env=env, stdout=out, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, creationflags=NO_WINDOW,
        )  # fmt: skip
        out.close()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"Qdrant s'est arrêté au démarrage (code {self.proc.returncode}) ; voir {self.log_file}"
                )
            try:
                r = httpx.get(f"{self.url}/readyz", timeout=2, trust_env=False)
                if r.status_code == 200:
                    log.info("Qdrant démarré", extra={"port": self.port})
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.3)
        raise TimeoutError("Qdrant ne répond pas")

    def stop(self) -> None:
        if self.proc is None or self.proc.poll() is not None:
            return
        self.proc.terminate()  # SIGTERM / TerminateProcess ; stockage durable (journal d'écriture)
        try:
            self.proc.wait(30)
        except subprocess.TimeoutExpired:
            self.proc.kill()
