"""Orchestration : profil, PostgreSQL, migrations (sauvegarde avant), Qdrant, modèles, API et worker.

Événements JSON sur la sortie standard, une ligne chacun, lus par la fenêtre Tauri :
``{"event": "progress", "step": …, "message": …, "pct": …}``, ``{"event": "ready", "url": …}``,
``{"event": "error", "message": …}``, ``{"event": "stopped"}``. Les journaux vont dans
``logs/backend.log`` (jamais sur la sortie standard, réservée aux événements).
"""

from __future__ import annotations

import getpass
import json
import logging
import logging.handlers
import os
import secrets
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import httpx

from . import models, profile
from .local_ai import LocalAI, engine_available
from .services import Postgres, Qdrant, free_port

log = logging.getLogger("urag.desktop")
BACKUPS_KEPT = 3


def default_data_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "app.ragoria.desktop"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "app.ragoria.desktop"


def _repo_root() -> Path | None:
    import urag_api

    root = Path(urag_api.__file__).resolve().parents[4]
    return root if (root / "database" / "alembic.ini").is_file() else None


@dataclass
class Resources:
    pg_bin: Path
    qdrant_exe: Path
    web_dir: Path | None
    database_dir: Path
    bundled_models: Path | None = None

    @classmethod
    def locate(cls, base: Path | None) -> Resources:
        """``base`` : dossier des ressources de l'installateur. Absent : développement (dépôt cloné)."""
        exe = ".exe" if sys.platform == "win32" else ""
        if base is not None:
            return cls(base / "pgsql" / "bin", base / "qdrant" / f"qdrant{exe}", base / "web", base / "database",
                       base / "models" if (base / "models").is_dir() else None)  # fmt: skip
        repo = _repo_root()
        if repo is None:
            raise FileNotFoundError("dossier des ressources introuvable (--resources)")
        import shutil

        qdrant = os.environ.get("URAG_QDRANT_EXE") or shutil.which("qdrant") or "qdrant"
        web = repo / "apps" / "web" / "dist"
        return cls(Path(os.environ.get("URAG_PG_BIN", "/usr/lib/postgresql/16/bin")), Path(qdrant),
                   web if (web / "index.html").is_file() else None, repo / "database")  # fmt: skip


@dataclass
class Launcher:
    data: Path
    resources: Resources
    desktop_secret: str
    emit_stream: object = field(default_factory=lambda: sys.stdout)
    models_from: Path | None = None
    skip_models: bool = False  # tests : encodeur fourni par le test
    encoder_override: object = None
    # Mode hébergé (ADR-0045) : adresse d'écoute fixe et organisation nommée ; poste : 127.0.0.1, port libre.
    bind_host: str = "127.0.0.1"
    bind_port: int | None = None
    org_name: str = "Mon espace"
    org_slug: str = "mon-espace"
    space: tuple[str, str] = ("Mes documents", "Dossiers de ce poste")

    def __post_init__(self) -> None:
        self.pg = Postgres(self.resources.pg_bin, self.data / "pgdata", self.data / "logs" / "postgres.log")
        self.qdrant: Qdrant | None = None
        self.server = None
        self.state = None
        self.worker = None
        self.threads: list[threading.Thread] = []
        self.stopping = threading.Event()
        self.url = ""
        self.local_ai: LocalAI | None = None
        self._emit_lock = threading.Lock()

    # ------------------------------------------------------------ événements

    def emit(self, event: str, **fields) -> None:
        with self._emit_lock:
            # JSON en ASCII (accents échappés) : lisible quel que soit l'encodage de la console Windows.
            self.emit_stream.write(json.dumps({"event": event, **fields}) + "\n")
            self.emit_stream.flush()

    def progress(self, step: str, message: str, pct: float | None = None) -> None:
        log.info(message, extra={"step": step})
        self.emit("progress", step=step, message=message, pct=pct)

    # ------------------------------------------------------------ démarrage

    def start(self) -> str:
        for d in ("logs", "backups", "tmp", "models"):
            (self.data / d).mkdir(parents=True, exist_ok=True)
        if sys.platform != "win32":
            os.chmod(self.data, 0o700)
        self.progress("profile", "Ouverture du profil local")
        secrets_ = self._profile()

        first = not self.pg.initialized
        if first:
            self.progress("database", "Création de la base locale (premier lancement)")
            self.pg.init(secrets_.pg_superuser_password)
        self.progress("database", "Démarrage de la base de données")
        self.pg.start()
        superuser = self.pg.url("postgres", secrets_.pg_superuser_password)
        self._prepare_database(secrets_, superuser)

        self.progress("vectors", "Démarrage de l'index vectoriel")
        self.qdrant = Qdrant(self.resources.qdrant_exe, self.data / "qdrant", secrets_.qdrant_api_key,
                             self.data / "logs" / "qdrant.log")  # fmt: skip
        self.qdrant.start()

        if not self.skip_models:
            self._models()

        self.progress("api", "Chargement des modèles et démarrage du service")
        self._local_ai(superuser)
        self._serve(secrets_)
        log.info("service prêt", extra={"step": "ready"})
        self.emit("ready", url=self.url)
        return self.url

    def _profile(self) -> profile.ProfileSecrets:
        path = self.data / "profile.json"
        value = profile.load(path)
        if value is None:
            if self.pg.initialized:
                raise RuntimeError("profil absent mais base présente : restaurer profile.json depuis une sauvegarde")
            value = profile.ProfileSecrets.new()
            profile.save(path, value)
        return value

    def _prepare_database(self, s: profile.ProfileSecrets, superuser: str) -> None:
        from sqlalchemy import create_engine, text

        maintenance = superuser.rsplit("/", 1)[0] + "/postgres"
        engine = create_engine(maintenance, isolation_level="AUTOCOMMIT")
        with engine.connect() as conn:
            if not conn.execute(text("SELECT 1 FROM pg_database WHERE datname = 'urag'")).first():
                conn.exec_driver_sql("CREATE DATABASE urag ENCODING 'UTF8' TEMPLATE template0")
        engine.dispose()

        current, head = self._revisions(superuser)
        if current != head:
            if current is not None:
                self.progress("backup", "Sauvegarde avant mise à jour du schéma")
                self._backup(s)
            self.progress("migrate", "Mise à jour du schéma de la base")
            self._migrate(superuser)

        engine = create_engine(superuser)
        with engine.begin() as conn:
            quoted = conn.exec_driver_sql("SELECT quote_literal(%s)", (s.pg_app_password,)).scalar_one()
            conn.exec_driver_sql(f"ALTER ROLE urag_app PASSWORD {quoted}")
            has_org = conn.execute(text("SELECT 1 FROM organizations LIMIT 1")).first()
        engine.dispose()
        if not has_org:
            self.progress("bootstrap", "Création de votre espace")
            from urag_api.cli import bootstrap

            try:
                name = getpass.getuser()
            except Exception:  # noqa: BLE001
                name = "Administrateur"
            ids = bootstrap(superuser, self.org_name, self.org_slug, "admin", s.admin_password, name)
            # Poste mono-utilisateur : un espace prêt à recevoir des dossiers, ouvert à l'administrateur local.
            engine = create_engine(superuser)
            with engine.begin() as conn:
                space = conn.execute(
                    text("INSERT INTO spaces (org_id, name, description) VALUES (:o, :n, :d) RETURNING id"),
                    {"o": ids["org_id"], "n": self.space[0], "d": self.space[1]},
                ).scalar_one()
                conn.execute(
                    text("""INSERT INTO space_grants (org_id, space_id, principal_type, principal_id)
                            VALUES (:o, :s, 'user', :u)"""),
                    {"o": ids["org_id"], "s": space, "u": ids["user_id"]},
                )
            engine.dispose()
        self._online_ai(superuser, s)

    def _online_ai(self, superuser: str, s: profile.ProfileSecrets) -> None:
        """IA en ligne d'Archivexa par défaut (ADR-0035) : activée dès que la passerelle répond ;
        sans réseau, nouvel essai au prochain lancement (l'IA locale reste utilisable)."""
        from sqlalchemy import create_engine
        from urag_core.ai import online
        from urag_core.security import SecretBox

        engine = create_engine(superuser)
        try:
            if online.activate_pending(engine, SecretBox(bytes.fromhex(s.master_key))):
                self.progress("online_ai", "IA en ligne activée (essai de 7 jours)")
        except Exception:  # noqa: BLE001 - jamais bloquant pour le démarrage
            log.warning("activation de l'IA en ligne impossible", exc_info=True)
        finally:
            engine.dispose()

    def _local_ai(self, superuser: str) -> None:
        """IA de cet ordinateur (ADR-0094) : relie le moteur du poste au catalogue des modèles. Le catalogue
        suit toujours ce qui est réellement installé, y compris après un arrêt brutal."""
        if self.bind_port is not None or not engine_available():  # serveur hébergé, ou moteur non livré
            return
        from sqlalchemy import create_engine, text
        from urag_core.ai import local

        def follow(choice) -> None:
            engine = create_engine(superuser)
            try:
                with engine.begin() as conn:
                    orgs = conn.execute(text("SELECT id FROM organizations")).scalars().all()
                    for org_id in orgs:
                        if choice is None:
                            local.unregister(conn, org_id)
                        else:
                            local.register(conn, org_id, choice.context_window)
            finally:
                engine.dispose()
            if self.state is not None:
                for org_id in orgs:
                    self.state.routers.invalidate(org_id)

        self.local_ai = LocalAI(self.data / "ia-locale", on_change=follow)
        follow(self.local_ai.active)
        local.set_engine(self.local_ai)

    def _alembic(self, url: str):
        from alembic.config import Config

        cfg = Config(str(self.resources.database_dir / "alembic.ini"))
        cfg.set_main_option("script_location", str(self.resources.database_dir / "migrations"))
        cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
        return cfg

    def _revisions(self, url: str) -> tuple[str | None, str | None]:
        from alembic.runtime.migration import MigrationContext
        from alembic.script import ScriptDirectory
        from sqlalchemy import create_engine

        head = ScriptDirectory.from_config(self._alembic(url)).get_current_head()
        engine = create_engine(url)
        with engine.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
        engine.dispose()
        return current, head

    def _migrate(self, url: str) -> None:
        from alembic import command

        command.upgrade(self._alembic(url), "head")

    def _backup(self, s: profile.ProfileSecrets) -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        target = self.data / "backups" / f"urag-{stamp}.dump"
        self.pg.dump(s.pg_superuser_password, target)
        for old in sorted((self.data / "backups").glob("urag-*.dump"))[:-BACKUPS_KEPT]:
            old.unlink()
        return target

    def _models(self) -> None:
        dest = self.data / "models"
        if not models.missing(dest):
            return
        self.progress("models", "Téléchargement des modèles d'analyse (premier lancement, ≈ 1,2 Go)", 0)
        last = [0.0]

        def step(done: int, total: int, name: str) -> None:
            pct = round(100 * done / total, 1) if total else 100
            if pct - last[0] >= 1 or done == total:
                last[0] = pct
                self.emit("progress", step="models", message=f"Téléchargement des modèles : {name}", pct=pct)

        try:
            models.ensure(dest, step, source=self.models_from or self.resources.bundled_models)
        except OSError as e:
            if e.errno == 28:  # ENOSPC
                raise RuntimeError(
                    "Espace disque insuffisant pour les modèles d'analyse (≈ 1,2 Go nécessaires). "
                    "Libérez de la place puis réessayez."
                ) from e
            raise RuntimeError(f"Préparation des modèles impossible : {e}") from e
        except httpx.HTTPError as e:
            raise RuntimeError(
                "Téléchargement des modèles impossible. Une connexion Internet est nécessaire au premier "
                f"lancement (huggingface.co). Détail : {e}"
            ) from e

    def settings(self, s: profile.ProfileSecrets, port: int):
        from urag_core.config import Settings

        assert self.qdrant is not None
        md = self.data / "models"
        return Settings(
            _env_file=None,
            mode="desktop",
            env="production",
            database_url=self.pg.url("urag_app", s.pg_app_password),
            qdrant_url=self.qdrant.url,
            qdrant_api_key=s.qdrant_api_key,
            embedding_backend="onnx",
            embedding_model_dir=md / models.ENCODER_DIR,
            rerank_backend="onnx",
            rerank_model_dir=md / models.RERANKER_DIR,
            ocr_engine="rapidocr",
            tmp_dir=self.data / "tmp",
            cookie_secure=False,  # http://127.0.0.1 seulement
            api_host="127.0.0.1",
            api_port=port,
            api_workers=1,
            desktop_secret=self.desktop_secret,
            web_dir=self.resources.web_dir,
            refresh_token_ttl_hours=24 * 30,
        )

    def _serve(self, s: profile.ProfileSecrets) -> None:
        import uvicorn
        from urag_api.main import create_app
        from urag_api.state import AppState
        from urag_core.security import SecretBox, TokenService
        from urag_core.storage import Database, VectorStore
        from urag_worker.main import build

        os.environ.setdefault("URAG_LOCAL_FILES_ALLOWED_ROOTS", str(Path.home()))
        # Fichiers joints et « Mes documents » (ADR-0038, ADR-0090) : gardés dans le profil, sur ce poste.
        os.environ.setdefault("URAG_UPLOADS_DIR", str(self.data / "depots"))
        port = self.bind_port or free_port()
        settings = self.settings(s, port)
        box = SecretBox(bytes.fromhex(s.master_key))
        from datetime import timedelta

        tokens = TokenService(box.derive("access-token-signing"), timedelta(minutes=settings.access_token_ttl_minutes),
                              timedelta(hours=settings.refresh_token_ttl_hours))  # fmt: skip
        state = AppState(settings, Database(settings.database_url), VectorStore(settings.qdrant_url, s.qdrant_api_key),
                         tokens, secrets=box, encoder_override=self.encoder_override,
                         local_ai=self.local_ai)  # fmt: skip
        self.state = state
        app = create_app(state, warm=self.encoder_override is None)
        config = uvicorn.Config(app, host=self.bind_host, port=port, access_log=False, log_config=None,
                                lifespan="on", proxy_headers=settings.forwarded_allow_ips != "127.0.0.1",
                                forwarded_allow_ips=settings.forwarded_allow_ips)  # fmt: skip
        self.server = uvicorn.Server(config)
        self.server.install_signal_handlers = lambda: None  # signaux gérés par le lanceur
        t = threading.Thread(target=self.server.run, name="api", daemon=True)
        t.start()
        self.threads.append(t)
        deadline = time.monotonic() + 600
        while not self.server.started:
            if not t.is_alive():
                raise RuntimeError("le service de l'API s'est arrêté au démarrage ; voir logs/backend.log")
            if time.monotonic() > deadline:
                raise TimeoutError("le service de l'API ne démarre pas")
            time.sleep(0.1)
        self.url = f"http://127.0.0.1:{port}"

        self.worker = build(settings, encoder=state.encoder)
        w = threading.Thread(target=self.worker.run_forever, name="worker", daemon=True)
        w.start()
        self.threads.append(w)

    # ------------------------------------------------------------ arrêt

    def stop(self) -> None:
        if self.stopping.is_set():
            return
        self.stopping.set()
        log.info("arrêt demandé")
        if self.worker is not None:
            self.worker.stop()
        if self.server is not None:
            self.server.should_exit = True
        if self.local_ai is not None:
            from urag_core.ai import local

            local.set_engine(None)
            self.local_ai.close()  # avant d'attendre l'API : une réponse en cours s'arrête aussitôt
        for t in self.threads:
            t.join(timeout=30)
        if self.qdrant is not None:
            self.qdrant.stop()
        self.pg.stop()
        self.emit("stopped")


def configure_logging(data: Path) -> None:
    from urag_core.logs import JsonFormatter

    (data / "logs").mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        data / "logs" / "backend.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers[:] = []
        logging.getLogger(name).propagate = True
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("httpx").setLevel(logging.WARNING)


def new_secret() -> str:
    return secrets.token_urlsafe(32)
