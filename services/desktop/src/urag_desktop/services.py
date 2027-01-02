# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""PostgreSQL et Qdrant embarqués : processus enfants sur 127.0.0.1, ports libres choisis au démarrage. Seule l'adresse
de l'interface reste la même d'une ouverture à l'autre."""

from __future__ import annotations

import contextlib
import logging
import os
import random
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import httpx

log = logging.getLogger("urag.desktop")
EMPTY_BASE = "base-vide.zip"
RELAY = "relais.exe"  # à la place de cmd.exe, qui perd l'identité du paquet (apps/desktop/msix/relais.rs)
EXE = ".exe" if sys.platform == "win32" else ""
# Pas de fenêtre de console pour les processus enfants sous Windows.
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def from_store() -> bool:
    """Ragoria vient-il du Microsoft Store (paquet MSIX, ADR-0118) ? Windows le sait, par l'identité du processus."""
    if sys.platform != "win32":
        return False
    import ctypes

    length = ctypes.c_uint32(0)
    # 122 : identité présente, tampon trop petit ; 15700 : aucune identité (installateur classique).
    return ctypes.windll.kernel32.GetCurrentPackageFamilyName(ctypes.byref(length), None) == 122


def local_zone(now: datetime | None = None) -> str:
    """Décalage horaire de l'ordinateur : « Etc/GMT-1 » à Cotonou (signe inversé : règle POSIX), connu de Python aussi.

    La base livrée est à l'heure universelle ; les échéances, elles, suivent la date de la personne."""
    offset = (now or datetime.now().astimezone()).utcoffset()
    minutes = int(offset.total_seconds() // 60) if offset else 0
    name, reverse = ("+", "-") if minutes >= 0 else ("-", "+")
    hours, rest = divmod(abs(minutes), 60)
    if rest:  # Inde, Népal… : aucun nom ne convient
        return f"<{name}{hours:02d}{rest:02d}>{reverse}{hours:02d}:{rest:02d}"
    return f"Etc/GMT{reverse}{hours}" if hours else "UTC"


def make_empty_base(bin_dir: Path, target: Path) -> Path:
    """À la fabrication du paquet du Store : base vide, prête à copier chez la personne (ADR-0118)."""
    with tempfile.TemporaryDirectory() as tmp:
        pg = Postgres(bin_dir, Path(tmp) / "pgdata", Path(tmp) / "pg.log")
        pg.direct = False
        pg.init(secrets.token_hex(32), settings=False)
        shutil.make_archive(str(target.with_suffix("")), "zip", pg.data)
    return target


def free_port(port: int = 0) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", port))
        return s.getsockname()[1]


def kept_port(place: Path) -> int:
    """Toujours la même adresse, d'une ouverture à l'autre (ADR-0141) : c'est à elle que la fenêtre attache les choix de
    la personne (thème, menu replié, visite déjà vue). Sous 49152, Windows ne la donne pas à un autre logiciel ; si l'un
    l'a prise quand même, une nouvelle est tirée, et gardée à son tour."""
    with contextlib.suppress(OSError, ValueError, OverflowError):
        return free_port(int(place.read_text("utf-8")) or -1)
    for _ in range(50):
        with contextlib.suppress(OSError):
            port = free_port(random.randint(20_000, 39_999))  # noqa: S311 - un numéro libre, pas un secret
            with contextlib.suppress(OSError):  # disque plein : l'adresse changera à la prochaine ouverture
                place.write_text(str(port), "utf-8")
            return port
    return free_port()


def _run(args: list[str], env: dict[str, str] | None = None, timeout: float = 300) -> str:
    proc = subprocess.run(  # noqa: S603 - binaires embarqués, arguments construits ici
        args,
        capture_output=True,
        text=True,
        errors="replace",
        env=env,
        timeout=timeout,
        creationflags=NO_WINDOW,
        check=False,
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


def process_name(pid: int) -> str:
    """Nom du programme d'un processus (« postgres »), vide s'il n'existe pas."""
    if pid <= 0:
        return ""
    if sys.platform == "win32":
        try:
            out = _run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], timeout=30)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            return ""
        first = out.strip().split(",", 1)[0].strip('"').lower() if out.strip().startswith('"') else ""
        return first.removesuffix(".exe")
    try:
        return Path(f"/proc/{pid}/comm").read_text(encoding="utf-8").strip().lower()
    except OSError:
        return ""


def kill_process(pid: int) -> None:
    if sys.platform == "win32":
        subprocess.run(  # noqa: S603 - outil de Windows, numéro vérifié par l'appelant
            ["taskkill", "/PID", str(pid), "/F"],  # noqa: S607
            capture_output=True,
            creationflags=NO_WINDOW,
            check=False,
            timeout=30,
        )
    else:
        import signal

        os.kill(pid, signal.SIGKILL)


def move(source: Path, target: Path) -> None:
    """Renomme un dossier. Sous Windows, un antivirus qui vient d'y jeter un œil peut le retenir un instant."""
    for attempt in range(20):
        try:
            source.rename(target)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.5)


def put_aside(folder: Path, why: str) -> Path:
    """Met un dossier abîmé de côté sous un nom daté. Un seul exemplaire est gardé par motif."""
    prefix = f"{folder.name}-{why}-"
    target = folder.with_name(prefix + time.strftime("%Y%m%d-%H%M%S"))
    move(folder, target)
    for old in folder.parent.glob(prefix + "*"):
        if old != target:
            shutil.rmtree(old, ignore_errors=True)
    return target


def _read_pid(path: Path) -> int:
    try:
        return int(path.read_text(encoding="utf-8", errors="replace").split()[0])
    except (OSError, ValueError, IndexError):
        return 0


class Postgres:
    def __init__(self, bin_dir: Path, data_dir: Path, log_file: Path) -> None:
        self.bin = bin_dir
        self.data = data_dir
        self.log_file = log_file
        self.port = 0
        # initdb et pg_ctl passent par cmd.exe, qui perd l'identité du paquet du Store : Windows refuse alors d'ouvrir
        # les programmes de Ragoria (« Access is denied »). D'où une base vide livrée, et un lancement direct.
        self.direct = from_store()

    def tool(self, name: str) -> str:
        path = self.bin / f"{name}{EXE}"
        if not path.is_file():
            raise FileNotFoundError(f"binaire PostgreSQL introuvable : {path}")
        return str(path)

    @property
    def initialized(self) -> bool:
        return (self.data / "PG_VERSION").is_file()

    def init(self, superuser_password: str, settings: bool = True) -> None:
        """Crée la base dans un dossier provisoire, renommé une fois complet : un ordinateur éteint pendant le
        premier lancement ne laisse jamais une moitié de base que Ragoria prendrait pour la bonne."""
        building = self.data.with_name(self.data.name + ".creation")
        shutil.rmtree(building, ignore_errors=True)
        building.mkdir(parents=True)
        # Mot de passe passé par un fichier privé, jamais en argument.
        fd, pwfile = tempfile.mkstemp(prefix="pw", dir=self.data.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(superuser_password)
            if self.direct:
                self._from_template(building, superuser_password)
            else:
                _run([self.tool("initdb"), "-D", str(building), "-U", "postgres", f"--pwfile={pwfile}",
                  "--auth=scram-sha-256", "-E", "UTF8", "--locale=C", "--no-instructions"],
                 env=pg_env())  # fmt: skip
        finally:
            os.unlink(pwfile)
        if settings:
            self._settings(building)
        if self.data.exists():  # reste d'une création interrompue : mis de côté, jamais effacé
            put_aside(self.data, "incomplet")
        move(building, self.data)

    @staticmethod
    def _settings(building: Path) -> None:
        with (building / "postgresql.conf").open("a", encoding="utf-8") as f:
            f.write(
                "\n# Ragoria Desktop (ADR-0033)\n"
                "listen_addresses = '127.0.0.1'\n"
                "max_connections = 40\n"
                "shared_buffers = 128MB\n"
                "unix_socket_directories = ''\n"  # TCP local seulement, aucun fichier de socket
                "logging_collector = off\n"
            )

    def _from_template(self, building: Path, superuser_password: str) -> None:
        """Copie la base vide livrée, puis lui donne un mot de passe propre à cet ordinateur."""
        template = self.bin.parent / EMPTY_BASE
        if not template.is_file():
            raise FileNotFoundError(f"binaire PostgreSQL introuvable : {template}")
        shutil.unpack_archive(template, building, "zip")
        if sys.platform != "win32":  # PostgreSQL exige un dossier privé ; une archive zip perd ce réglage
            for folder in (building, *(p for p in building.rglob("*") if p.is_dir())):
                folder.chmod(0o700)
        quoted = superuser_password.replace("'", "''")
        # Serveur à usage unique, sans réseau. La commande passe par l'entrée standard, jamais en argument.
        proc = subprocess.run(  # noqa: S603 - binaires embarqués, arguments construits ici
            [self.tool("postgres"), "--single", "-c", "log_statement=none", "-D", str(building), "postgres"],
            input=f"ALTER ROLE postgres PASSWORD '{quoted}';\n", capture_output=True, text=True, errors="replace",
            encoding="utf-8", timeout=300, creationflags=NO_WINDOW, env=pg_env(), check=False,
        )  # fmt: skip
        if proc.returncode != 0 or "ERROR" in proc.stderr:
            said = proc.stderr.replace(superuser_password, "…").strip()[-2000:]
            raise RuntimeError(f"postgres a échoué ({proc.returncode}) : {said}")

    def release(self, password: str) -> str | None:
        """Après un arrêt forcé, la base laisse un fichier « déjà en marche » qui empêche de la rouvrir.

        Numéro de processus éteint : PostgreSQL s'en occupe seul, en vérifiant qu'aucun de ses morceaux ne tourne
        encore. Numéro repris par un autre programme : le fichier est retiré. Notre serveur, resté seul en marche :
        on l'arrête proprement. Jamais deux serveurs sur les mêmes fichiers, jamais celui de quelqu'un d'autre."""
        lock = self.data / "postmaster.pid"
        pid = _read_pid(lock)
        name = process_name(pid)
        if not name:
            return None
        if name.startswith("postgres") and self._is_ours(lock, password):
            self.stop()
            if lock.exists() and process_name(pid).startswith("postgres"):
                kill_process(pid)
                time.sleep(2)
            return "stopped"
        lock.unlink(missing_ok=True)
        return "cleared"

    def _is_ours(self, lock: Path, password: str, patience: float = 60) -> bool:
        """Le serveur annoncé par ce fichier est-il bien celui de nos données ?"""
        import psycopg

        try:
            port = int(lock.read_text(encoding="utf-8", errors="replace").splitlines()[3])
        except (OSError, ValueError, IndexError):
            return False
        deadline = time.monotonic() + patience
        while True:
            try:
                with psycopg.connect(host="127.0.0.1", port=port, user="postgres", password=password,
                                     dbname="postgres", connect_timeout=5) as conn:  # fmt: skip
                    where = conn.execute("SHOW data_directory").fetchone()
                return where is not None and Path(where[0]).resolve() == self.data.resolve()
            except psycopg.Error as e:
                # Port muet : ce n'est pas lui. « the database system is starting up » : il répond, on attend.
                if "the database system is" not in str(e):
                    return False
                if time.monotonic() > deadline:
                    return True
                time.sleep(0.5)

    def answers(self) -> bool:
        """Le serveur accepte-t-il une connexion ? Aucune requête, aucun mot de passe."""
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=5):
                return True
        except OSError:
            return False

    def start(self, timeout: float = 60, port: int = 0) -> None:
        self.port = port or free_port()
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        if self.direct:
            self._start_direct(timeout)
            log.info("PostgreSQL démarré", extra={"port": self.port})
            return
        _run_logged([self.tool("pg_ctl"), "-D", str(self.data), "-l", str(self.log_file), "-w", "-t", str(int(timeout)),
                     "-o", f"-p {self.port} -c listen_addresses=127.0.0.1", "start"],
                    self.log_file.with_name("pg_ctl.log"), timeout + 30, env=pg_env())  # fmt: skip
        log.info("PostgreSQL démarré", extra={"port": self.port})

    def _start_direct(self, timeout: float) -> None:
        """Lance le serveur sans pg_ctl, puis attend qu'il accepte les connexions."""
        with self.log_file.open("ab") as out:
            server = subprocess.Popen(  # noqa: S603 - binaires embarqués, arguments construits ici
                [self.tool("postgres"), "-D", str(self.data), "-p", str(self.port), "-c", "listen_addresses=127.0.0.1",
                 "-c", f"timezone={local_zone()}"],
                stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                env=pg_env({"COMSPEC": str(self.bin / RELAY)}),  # PostgreSQL y passe pour vérifier sa version
            )  # fmt: skip
        ready = [self.tool("pg_isready"), "-q", "-h", "127.0.0.1", "-p", str(self.port), "-t", "5"]
        deadline = time.monotonic() + timeout
        while True:
            code = subprocess.run(ready, creationflags=NO_WINDOW, env=pg_env(), check=False).returncode  # noqa: S603
            if server.poll() is not None:
                tail = self.log_file.read_text(encoding="utf-8", errors="replace")[-2000:]
                raise RuntimeError(f"postgres a échoué ({server.returncode}) : {tail.strip()}")
            if code == 0:
                return
            if time.monotonic() > deadline:
                raise TimeoutError(f"postgres ne répond pas ; voir {self.log_file}")
            time.sleep(0.3)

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

    def restore(self, password: str, source: Path) -> None:
        env = pg_env({"PGPASSWORD": password})
        _run([self.tool("pg_restore"), "-h", "127.0.0.1", "-p", str(self.port), "-U", "postgres", "-d", "urag",
              "--exit-on-error", str(source)], env=env, timeout=3600)  # fmt: skip


class Qdrant:
    def __init__(self, exe: Path, storage: Path, api_key: str, log_file: Path) -> None:
        self.exe = exe
        self.storage = storage
        self.api_key = api_key
        self.log_file = log_file
        self.port = 0
        self.proc: subprocess.Popen | None = None
        self._pid_file = storage.parent / "qdrant.pid"

    def release(self) -> bool:
        """Arrête l'index resté seul en marche après un arrêt forcé de Ragoria : il garderait ses fichiers."""
        try:
            pid, port = (int(v) for v in self._pid_file.read_text(encoding="utf-8").split()[:2])
        except (OSError, ValueError):
            return False
        self._pid_file.unlink(missing_ok=True)
        if process_name(pid) != "qdrant" or not self._is_ours(port):
            return False
        kill_process(pid)  # sans risque : l'index rejoue son journal d'écriture au démarrage
        time.sleep(1)
        return True

    def _is_ours(self, port: int) -> bool:
        """Seul notre index accepte notre clé, propre à cet ordinateur."""
        try:
            r = httpx.get(f"http://127.0.0.1:{port}/collections", headers={"api-key": self.api_key},
                          timeout=5, trust_env=False)  # fmt: skip
        except httpx.TimeoutException:
            return True  # il tient bien ce port, mais ne répond plus
        except httpx.HTTPError:
            return False
        return r.status_code == 200

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, timeout: float = 60, port: int = 0) -> None:
        if not self.exe.is_file():
            raise FileNotFoundError(f"binaire Qdrant introuvable : {self.exe}")
        self.port, grpc = port or free_port(), free_port()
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
        self._pid_file.write_text(f"{self.proc.pid} {self.port}", encoding="utf-8")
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
        self._pid_file.unlink(missing_ok=True)
