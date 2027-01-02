# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Orchestration : profil, PostgreSQL, migrations (sauvegarde avant), Qdrant, modèles, API et worker.

Événements JSON sur la sortie standard, une ligne chacun, lus par la fenêtre Tauri :
``{"event": "progress", "step": …, "message": …, "pct": …}``, ``{"event": "ready", "url": …}``,
``{"event": "error", "message": …}``, ``{"event": "stopped"}``. Les journaux vont dans
``logs/backend.log`` (jamais sur la sortie standard, réservée aux événements).
"""

from __future__ import annotations

import errno
import getpass
import json
import logging
import logging.handlers
import os
import secrets
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

import httpx

from . import certificats, models, profile
from .courant import Courant
from .discretion import Discretion, Egalite
from .doctor import StartupError, day
from .local_ai import LocalAI, engine_available
from .maintenance import KEPT, Maintenance, dump_date, dumps
from .poste import Poste, drives, private_folders
from .services import Postgres, Qdrant, from_store, kept_port, move, put_aside

log = logging.getLogger("urag.desktop")
DISK_FLOOR = 300_000_000  # en dessous, une panne au démarrage vient du disque, pas des fichiers


def index_dir(data: Path, store: bool) -> Path:
    """Dossier de l'index. Il y crée des chemins de 170 caractères, et Windows s'arrête à 260 : le dossier du paquet du
    Store est déjà trop long. L'index va sous un nom court, que Windows range dans le paquet, et supprime avec lui."""
    if not store:
        return data / "qdrant"
    return Path(os.environ["LOCALAPPDATA"]) / "ragoria.index" / "q"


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
    restore: bool = False  # base qui ne s'ouvre plus : repartir de la dernière sauvegarde (ADR-0095)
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
        self.maintenance: Maintenance | None = None
        self._rebuild = False  # index abîmé ou base restaurée : vecteurs à recalculer
        self._restored = False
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
        certificats.install(self.data)  # avant tout service : ils héritent du réglage (ADR-0114)
        # Bibliothèque publique (ADR-0106) : parmi les données de Ragoria, créée seulement si on la demande.
        os.environ.setdefault("URAG_LIBRARY_DIR", str(self.data / "bibliotheque"))
        self.progress("profile", "Ouverture de vos réglages")
        secrets_ = self._profile()

        self._start_database(secrets_)
        superuser = self.pg.url("postgres", secrets_.pg_superuser_password)
        self._prepare_database(secrets_, superuser)
        self._start_index(secrets_)

        if not self.skip_models:
            self._models()

        self.progress("api", "Derniers préparatifs")
        self._follow_folders(superuser)
        self._local_ai(superuser)
        self._serve(secrets_)
        if self.bind_port is None:  # poste ; un serveur hébergé a ses propres sauvegardes
            self.maintenance = Maintenance(superuser, self.data / "backups", lambda: self._backup(secrets_))
            self.maintenance.start()
        threading.Thread(target=self._watch, args=(secrets_,), name="gardien", daemon=True).start()
        if self._rebuild:
            threading.Thread(target=self._rebuild_index, args=(superuser,), name="reconstruction", daemon=True).start()
        log.info("service prêt", extra={"step": "ready"})
        self.emit("ready", url=self.url)
        return self.url

    # ------------------------------------------------------------ base et index : se relever d'une panne

    def _start_database(self, s: profile.ProfileSecrets) -> None:
        if self.restore:
            self._restore_database(s)
            return
        if not self.pg.initialized:
            self.progress("database", "Préparation de votre espace")
            self.pg.init(s.pg_superuser_password)
        self.progress("database", "Ouverture de vos documents")
        if state := self.pg.release(s.pg_superuser_password):
            log.warning("Ragoria ne s'était pas arrêté normalement ; reprise", extra={"etat": state})
        try:
            self.pg.start()
        except (RuntimeError, TimeoutError) as e:
            if self.pg.release(s.pg_superuser_password):  # serveur à moitié démarré
                log.warning("base arrêtée après un démarrage incomplet")
            saved = dumps(self.data / "backups")
            if not saved or self.bind_port is not None:
                raise
            when = day(dump_date(saved[-1]).astimezone())
            raise StartupError(
                f"La base de Ragoria ne s'ouvre plus, sans doute après une coupure. Réessayez d'abord. Si cela ne "
                f"change rien, Ragoria peut remettre sa sauvegarde du {when}. Vos fichiers ne sont pas concernés : "
                "seuls les conversations et les réglages faits depuis cette date seraient à refaire.",
                action="restore", label=f"Remettre la sauvegarde du {when}",
            ) from e  # fmt: skip

    def _restore_database(self, s: profile.ProfileSecrets) -> None:
        """Repart de la sauvegarde la plus récente qui s'ouvre. Tout se prépare à côté : la base en place n'est
        remplacée qu'une fois la nouvelle complète, et elle est mise de côté, jamais effacée."""
        saved = dumps(self.data / "backups")
        if not saved:
            raise StartupError("Aucune sauvegarde n'a été trouvée sur cet ordinateur.")
        self.pg.release(s.pg_superuser_password)
        place = self.pg.data
        side = place.with_name("pgdata.restauration")
        for dump in reversed(saved):
            self.progress("restore", f"Remise de la sauvegarde du {day(dump_date(dump).astimezone())}")
            self.pg.data = side
            try:
                shutil.rmtree(side, ignore_errors=True)
                self.pg.init(s.pg_superuser_password)
                self.pg.start()
                superuser = self.pg.url("postgres", s.pg_superuser_password)
                self._create_database(superuser)
                self._migrate(superuser)  # crée le rôle de l'application, propre au serveur, absent de la sauvegarde
                self._create_database(superuser, again=True)
                self.pg.restore(s.pg_superuser_password, dump)
            except (RuntimeError, TimeoutError):
                log.exception("cette sauvegarde ne s'ouvre pas ; essai de la précédente", extra={"fichier": dump.name})
                continue
            finally:
                self.pg.stop()
                self.pg.data = place
            if place.exists():
                put_aside(place, "abimee")
            move(side, place)
            self.pg.start()
            self._rebuild = self._restored = True
            log.info("sauvegarde remise", extra={"fichier": dump.name})
            return
        shutil.rmtree(side, ignore_errors=True)
        raise StartupError(
            "Aucune des sauvegardes de cet ordinateur ne s'ouvre. Rien n'a été effacé. Écrivez-nous avec le journal : "
            "nous vous aiderons à retrouver votre base. Vos fichiers ne sont pas concernés."
        )

    def _start_index(self, s: profile.ProfileSecrets) -> None:
        self.progress("vectors", "Démarrage de la recherche")
        self.qdrant = Qdrant(self.resources.qdrant_exe, index_dir(self.data, from_store()), s.qdrant_api_key,
                             self.data / "logs" / "qdrant.log")  # fmt: skip
        if self.qdrant.release():
            log.warning("index resté en marche après un arrêt forcé : arrêté")
        try:
            try:
                self.qdrant.start()
            except RuntimeError:  # port pris entre-temps, antivirus : un second essai suffit
                self.qdrant.start()
        except RuntimeError:  # il s'arrête deux fois de suite : ses fichiers ne se relisent plus
            if shutil.disk_usage(self.data).free < DISK_FLOOR:
                raise OSError(errno.ENOSPC, "disque plein") from None  # rien n'est abîmé : il manque de la place
            log.exception("index illisible : mis de côté, il sera reconstruit à partir du texte en base")
            self.progress("vectors", "L'ordinateur s'est éteint brutalement : Ragoria remet la recherche en état")
            put_aside(self.qdrant.storage, "abime")
            self.qdrant.start()
            self._rebuild = True

    WATCH_S = 10.0
    RESCUES = 5  # par heure : au-delà, quelque chose les arrête exprès, inutile d'insister

    def _watch(self, s: profile.ProfileSecrets) -> None:
        """Relance l'index ou la base arrêtés pendant l'utilisation (antivirus, mémoire pleine), à la même adresse :
        sans lui, la recherche resterait en panne jusqu'au prochain lancement de Ragoria (ADR-0122)."""
        rescues: list[float] = []
        silent = 0
        while not self.stopping.wait(self.WATCH_S):
            silent = 0 if self.pg.answers() else silent + 1
            index_down = self.qdrant is not None and not self.qdrant.running
            if not index_down and silent < 2:
                continue
            rescues = [t for t in rescues if t > time.monotonic() - 3600]
            if len(rescues) >= self.RESCUES or self.stopping.is_set():
                continue
            rescues.append(time.monotonic())
            try:
                if index_down:
                    log.warning("index arrêté pendant l'utilisation : relancé")
                    self.qdrant.start(port=self.qdrant.port)
                if silent >= 2:
                    log.warning("base arrêtée pendant l'utilisation : relancée")
                    self.pg.release(s.pg_superuser_password)
                    self.pg.start(port=self.pg.port)
                    silent = 0
            except Exception:  # noqa: BLE001 - nouvel essai au tour suivant
                log.exception("relance impossible pour l'instant")
            if self.stopping.is_set():  # Ragoria s'est fermé pendant la relance : rien ne doit rester en marche
                if self.qdrant is not None:
                    self.qdrant.stop()
                self.pg.stop()

    def _rebuild_index(self, superuser: str) -> None:
        """Remet dans l'index ce qui lui manque, en arrière-plan : Ragoria reste utilisable pendant ce temps."""
        from sqlalchemy import create_engine, text
        from urag_core.jobs import enqueue

        assert self.state is not None
        engine = create_engine(superuser)
        try:
            with engine.connect() as conn:
                orgs = conn.execute(text("SELECT id FROM organizations")).scalars().all()
            for org_id in orgs:
                log.info("index à compléter", extra=self.state.ingestion.repair(org_id))
                if not self._restored:
                    continue
                with self.state.db.org(org_id) as conn:  # ce qui a changé depuis la sauvegarde est relu
                    for source in conn.execute(text("SELECT id FROM sources WHERE enabled")).scalars().all():
                        enqueue(conn, org_id, "sync_source", {"source_id": str(source), "mode": "full"},
                                dedup_key=f"sync:{source}", priority=30)  # fmt: skip
        except Exception:  # noqa: BLE001 - « Réparer » reste possible depuis l'application
            log.exception("reconstruction de l'index impossible")
        finally:
            engine.dispose()

    def _profile(self) -> profile.ProfileSecrets:
        path = self.data / "profile.json"
        value = profile.load(path)
        if value is None:
            if self.pg.initialized:
                raise StartupError(
                    "Le fichier qui ouvre votre base (profile.json) a disparu du dossier de Ragoria. Remettez-le "
                    "depuis la corbeille ou une copie de ce dossier, puis réessayez. Vos fichiers ne sont pas "
                    "concernés."
                )
            value = profile.ProfileSecrets.new()
            profile.save(path, value)
        return value

    def _create_database(self, superuser: str, again: bool = False) -> None:
        from sqlalchemy import create_engine, text

        engine = create_engine(superuser.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT")
        try:
            with engine.connect() as conn:
                if again:
                    conn.exec_driver_sql("DROP DATABASE IF EXISTS urag WITH (FORCE)")
                if not conn.execute(text("SELECT 1 FROM pg_database WHERE datname = 'urag'")).first():
                    conn.exec_driver_sql("CREATE DATABASE urag ENCODING 'UTF8' TEMPLATE template0")
        finally:
            engine.dispose()

    def _prepare_database(self, s: profile.ProfileSecrets, superuser: str) -> None:
        from sqlalchemy import create_engine, text

        self._create_database(superuser)
        current, head = self._revisions(superuser)
        if current != head:
            if current is not None:
                self.progress("backup", "Sauvegarde avant la mise à jour")
                self._backup(s)
            self.progress("migrate", "Mise à jour de Ragoria")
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

    def _follow_folders(self, superuser: str) -> None:
        """Dossiers ajoutés avant que Ragoria sache les relire tout seul : même rythme que les nouveaux."""
        if self.bind_port is not None:
            return
        from sqlalchemy import create_engine, text
        from urag_core.sources import DESKTOP_SYNC_MINUTES

        engine = create_engine(superuser)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("""UPDATE sources
                            SET config = config || jsonb_build_object('sync_minutes', CAST(:m AS integer))
                            WHERE kind = 'local_files' AND NOT config ? 'sync_minutes'"""),
                    {"m": DESKTOP_SYNC_MINUTES},
                )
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
        part = target.with_suffix(".part")  # une sauvegarde interrompue ne doit jamais passer pour bonne
        try:
            self.pg.dump(s.pg_superuser_password, part)
            part.replace(target)
        finally:
            part.unlink(missing_ok=True)
        for old in dumps(target.parent)[:-KEPT]:
            old.unlink()
        return target

    def _models(self) -> None:
        dest = self.data / "models"
        todo = models.missing(dest)
        if not todo:
            return
        if all(m.folder in models.OPTIONAL for m in todo):  # mise à jour : on n'attend pas pour ouvrir Ragoria
            threading.Thread(target=self._optional_models, name="modeles", daemon=True).start()
            return
        self.progress("models", f"{models.Track.LABEL}\nEnviron 1,3 Go, une seule fois.", 0)
        track = models.Track(lambda message, pct: self.emit("progress", step="models", message=message, pct=pct))

        def waiting(seconds: int) -> None:
            log.warning("téléchargement coupé : nouvel essai dans %d s", seconds)
            track.waiting(seconds)

        try:
            models.ensure(dest, track.step, source=self.models_from or self.resources.bundled_models, waiting=waiting)
        except (OSError, httpx.HTTPError, ValueError) as e:
            if all(m.folder in models.OPTIONAL for m in models.missing(dest)):
                log.warning("modèle des tableaux pas encore téléchargé : %s", e)  # repris au prochain démarrage
                return
            if isinstance(e, ValueError):
                raise
            if isinstance(e, httpx.HTTPError):
                raise RuntimeError(
                    "Ragoria n'a pas pu télécharger ce qui lui sert à lire vos documents. Il lui faut une connexion "
                    "Internet le premier jour. Vérifiez-la, puis réessayez : il reprendra où il en était.\n\n"
                    f"Pour votre informaticien : accès à huggingface.co. Détail : {e}"
                ) from e
            if e.errno == errno.ENOSPC:
                raise RuntimeError(
                    "Il n'y a plus assez de place sur le disque : Ragoria a besoin d'environ 1,3 Go. "
                    "Libérez de la place puis réessayez."
                ) from e
            raise RuntimeError(f"Ragoria n'a pas pu préparer la lecture des documents : {e}") from e

    def _optional_models(self) -> None:
        """Ce qui améliore la lecture sans être indispensable : téléchargé pendant que Ragoria est déjà ouvert,
        utilisé dès qu'il est là. Un échec (pas de connexion) ne se voit pas ; le démarrage suivant reprend."""
        try:
            models.ensure(self.data / "models", source=self.models_from or self.resources.bundled_models)
            log.info("modèle des tableaux prêt")
        except (OSError, httpx.HTTPError, ValueError) as e:
            log.warning("modèle des tableaux pas encore téléchargé : %s", e)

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
            pdf_tables_model_dir=md / models.TABLES_DIR,
            tmp_dir=self.data / "tmp",
            cookie_secure=False,  # http://127.0.0.1 seulement
            api_host="127.0.0.1",
            api_port=port,
            api_workers=1,
            desktop_secret=self.desktop_secret,
            web_dir=self.resources.web_dir,
            refresh_token_ttl_hours=24 * 30,
            store=from_store(),
        )

    def _serve(self, s: profile.ProfileSecrets) -> None:
        import uvicorn
        from urag_api.main import create_app
        from urag_api.state import AppState
        from urag_core.security import SecretBox, TokenService
        from urag_core.storage import Database, VectorStore
        from urag_worker.main import build

        # Tous les disques de la personne, sauf Windows, les logiciels et Ragoria lui-même (ADR-0095).
        os.environ.setdefault("URAG_LOCAL_FILES_ALLOWED_ROOTS", os.pathsep.join(map(str, drives())))
        os.environ.setdefault("URAG_LOCAL_FILES_EXCLUDED", os.pathsep.join(map(str, private_folders(self.data))))
        # Fichiers joints et « Mes documents » (ADR-0038, ADR-0090) : gardés dans le profil, sur ce poste.
        os.environ.setdefault("URAG_UPLOADS_DIR", str(self.data / "depots"))
        port = self.bind_port or kept_port(self.data / "port")
        settings = self.settings(s, port)
        box = SecretBox(bytes.fromhex(s.master_key))
        from datetime import timedelta

        tokens = TokenService(box.derive("access-token-signing"), timedelta(minutes=settings.access_token_ttl_minutes),
                              timedelta(hours=settings.refresh_token_ttl_hours))  # fmt: skip
        state = AppState(settings, Database(settings.database_url), VectorStore(settings.qdrant_url, s.qdrant_api_key),
                         tokens, secrets=box, encoder_override=self.encoder_override,
                         local_ai=self.local_ai,
                         poste=Poste(self.data) if self.bind_port is None else None,
                         courant=Courant() if self.bind_port is None else None)  # fmt: skip
        self.state = state
        app = create_app(state, warm=self.encoder_override is None)
        discretion = Discretion()
        config = uvicorn.Config(
            Egalite(app, discretion), host=self.bind_host, port=port, access_log=False, log_config=None, lifespan="on",
            proxy_headers=settings.forwarded_allow_ips != "127.0.0.1", forwarded_allow_ips=settings.forwarded_allow_ips,
        )  # fmt: skip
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
        if self.worker.surroundings is not None:  # l'assistance sait aussi dire comment va l'IA de cet ordinateur
            self.worker.surroundings = replace(self.worker.surroundings, local_ai=self.local_ai)
        self.worker.around = discretion.lecture
        self.worker.alone = True
        if state.courant is not None:
            self.worker.saving = state.courant.a_garder
        w = threading.Thread(target=self.worker.run_forever, name="worker", daemon=True)
        w.start()
        self.threads.append(w)

    # ------------------------------------------------------------ arrêt

    def stop(self) -> None:
        if self.stopping.is_set():
            return
        self.stopping.set()
        log.info("arrêt demandé")
        if self.maintenance is not None:
            self.maintenance.stopping.set()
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
