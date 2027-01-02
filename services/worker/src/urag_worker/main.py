# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Worker : prend les tâches prêtes, organisation par organisation, et les exécute.

Chaque tâche tourne hors transaction ; seules la prise et la clôture sont
transactionnelles. Une tâche en échec est reprise avec attente croissante ; un
échec n'arrête jamais le worker.
"""

from __future__ import annotations

import json
import logging
import signal
import tempfile
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import replace
from functools import partial
from pathlib import Path

from sqlalchemy import text
from urag_connectors_base import AuthenticationError, AwayError, ConnectorError, TransientError, relais
from urag_core import assistance, library, page_words, sharing
from urag_core.audit import record
from urag_core.config import Settings, get_settings
from urag_core.embeddings import Encoder, build_encoder
from urag_core.ingestion import LONG_SCAN, IngestionService
from urag_core.jobs import (
    DEEP,
    NEW,
    REGULAR,
    UNDERSTAND,
    Job,
    Later,
    Paused,
    advance,
    beat,
    complete,
    enqueue,
    fail,
    new_worker_name,
    put_back,
    requeue_stale,
    take,
    understand_again,
)
from urag_core.storage import Database, VectorStore

log = logging.getLogger("urag.worker")


class Pace:
    """Le rythme d'une longue lecture (ADR-0145), donné à la tâche en cours : l'avancement, qui attend, et l'arrêt."""

    EVERY_S = 2.0

    def __init__(self, worker: Worker, job: Job) -> None:
        self.worker, self.job = worker, job
        self.deep = bool(job.payload.get("deep"))
        self._last = time.monotonic()
        self._gained = 0  # pages reconnues ou tranches calculées pendant cet essai, toutes gardées

    def step(self, share: float, gained: bool) -> None:
        if self.worker._stop:  # Ragoria se ferme : ce qui est gardé reprendra à la prochaine ouverture
            raise Paused
        self._gained += gained
        if time.monotonic() - self._last < self.EVERY_S:
            return
        self._last = time.monotonic()
        with self.worker.db.org(self.job.org_id) as conn:
            waiting = advance(conn, self.job, share, self._gained > 0)
        if waiting and self._gained:  # jamais sans avoir avancé : une longue lecture finit toujours
            raise Paused
        # Le courant vient de couper (ADR-0151) : une longue lecture l'attend, même partie parmi les courtes.
        long = 1 if self.job.priority >= DEEP else LONG_SCAN
        if self.job.priority >= NEW and self._gained >= long and self.worker.saving():
            raise Later

    def others(self) -> bool:
        """Une longue lecture doit-elle laisser passer ? Oui si des documents courts attendent, ou sur batterie."""
        if self.job.priority >= NEW and self.worker.saving():
            return True
        with self.worker.db.org(self.job.org_id) as conn:
            return conn.execute(
                text("""SELECT EXISTS (SELECT 1 FROM jobs WHERE status = 'queued' AND run_after <= now()
                                       AND kind = 'ingest_document' AND priority <= :new AND NOT payload ? 'deep')"""),
                {"new": NEW},
            ).scalar_one()


class Worker:
    def __init__(
        self, db: Database, ingestion: IngestionService, name: str | None = None, box=None, share_site: str = ""
    ) -> None:
        self.db = db
        self.box = box
        self.share_site = share_site
        self.ingestion = ingestion
        self.surroundings: assistance.Surroundings | None = None  # assistance (ADR-0136) ; ``None`` : fonction éteinte
        self.name = name or new_worker_name()
        self.around: Callable[[], AbstractContextManager] = nullcontext  # autour de chaque tâche (ADR-0144)
        self.alone = False  # aucun autre travailleur sur cette base : l'application de bureau (ADR-0145)
        self.saving: Callable[[], bool] = lambda: False  # sur batterie, les longues lectures attendent (ADR-0151)
        self._stop = False
        self._last_org: uuid.UUID | None = None

    def handle(self, job: Job) -> object | None:
        """Exécute une tâche ; rend le compte rendu d'une synchronisation."""
        payload = job.payload
        if job.kind == "sync_source":
            with self.db.org(job.org_id) as conn:
                if library.lost(conn, job.org_id, payload["source_id"]):
                    library.request(conn, job.org_id, payload["source_id"])
                    log.info("bibliothèque : fichiers disparus, redemandés avant toute lecture")
                    return None
            report = self.ingestion.sync_source(
                job.org_id, uuid.UUID(payload["source_id"]), payload.get("mode", "auto")
            )
            log.info("synchronisation %s : %s", payload["source_id"], report)
            return report
        elif job.kind == "ingest_document":
            report = self.ingestion.ingest_document(job.org_id, uuid.UUID(payload["document_id"]), Pace(self, job))
            log.info("document %s : %s", payload["document_id"], report.status)
        elif job.kind == library.JOB:
            try:
                library.fetch()
            finally:  # ce qui est arrivé se lit déjà ; le reste revient au prochain essai
                with self.db.org(job.org_id) as conn:
                    if library.installed(conn, job.org_id):  # retirée entre-temps : rien à lire
                        enqueue(conn, job.org_id, "sync_source", {"source_id": payload["source_id"], "mode": "full"},
                                dedup_key=f"sync:{payload['source_id']}", priority=20)  # fmt: skip
        elif job.kind in ("restore_vectors", UNDERSTAND):
            version = payload.get("version_id")
            n = self.ingestion.restore_vectors(
                job.org_id, uuid.UUID(payload["document_id"]), version and uuid.UUID(version), Pace(self, job)
            )
            log.info("document %s : %s passage(s) compris", payload["document_id"], n)
        else:
            raise ValueError(f"type de tâche inconnu : {job.kind}")
        return None

    def stop(self) -> None:
        self._stop = True

    BEAT_EVERY_S = 60.0
    LONGEST_JOB_S = 6 * 3600  # au-delà, la tâche est tenue pour bloquée et peut être reprise

    @contextmanager
    def _alive(self, job: Job) -> Iterator[None]:
        """Signe de vie régulier pendant une tâche longue (grosse synchronisation, reconnaissance de texte)."""
        done = threading.Event()

        def beat_on() -> None:
            until = time.monotonic() + self.LONGEST_JOB_S
            while not done.wait(self.BEAT_EVERY_S) and time.monotonic() < until:
                self._heartbeat()
                try:
                    with self.db.org(job.org_id) as conn:
                        beat(conn, job.id, self.name)
                except Exception:  # noqa: BLE001 - base momentanément absente : le prochain signe suffira
                    log.warning("signe de vie de la tâche %s non enregistré", job.id)

        thread = threading.Thread(target=beat_on, name=f"signe-de-vie-{job.id}", daemon=True)
        thread.start()
        try:
            yield
        finally:
            done.set()
            thread.join(timeout=5)

    def run_once(self, max_seconds: float | None = None) -> int:
        """Traite les tâches prêtes, une par organisation à tour de rôle ; renvoie le nombre de tâches traitées.
        ``max_seconds`` : rend la main entre deux tâches, pour que le reste du service ne soit jamais bloqué."""
        done = 0
        with self.db.anonymous() as conn:
            orgs = deque(conn.execute(text("SELECT * FROM urag_orgs_with_ready_jobs()")).scalars().all())
        if self._last_org in orgs:  # reprend après la dernière organisation servie
            orgs.rotate(-orgs.index(self._last_org) - 1)
        started = time.monotonic()
        while orgs and not self._stop:
            if max_seconds is not None and done and time.monotonic() - started >= max_seconds:
                break
            org_id = orgs.popleft()
            with self.db.org(org_id) as conn:
                job = take(conn, self.name, spare=self.saving())
            if job is None:
                continue
            orgs.append(org_id)
            self._last_org = org_id
            self._run(job)
            done += 1
        return done

    def _run(self, job: Job) -> None:
        org_id = job.org_id
        try:
            with self.around(), self._alive(job):
                report = self.handle(job)
        except (Paused, Later) as e:  # a rendu la place : rien n'est perdu, et l'essai n'est pas compté
            with self.db.org(org_id) as conn:
                put_back(conn, job, later=isinstance(e, Later))
        except AuthenticationError as e:
            with self.db.org(org_id) as conn:
                fail(conn, job, f"authentification refusée : {e}", retryable=False)
                if job.kind == "sync_source":
                    # Plus aucun essai avant de nouveaux identifiants : un mot de passe refusé toutes
                    # les minutes ferait bloquer le compte par son fournisseur (ADR-0092).
                    conn.execute(
                        text("""UPDATE sources SET status = 'error', last_sync_status = :e WHERE id = :s
                                AND status = 'active'"""),
                        {"e": json.dumps({"error": str(e)[:500]}), "s": job.payload["source_id"]},
                    )
        except TransientError as e:
            with self.db.org(org_id) as conn:
                if isinstance(e, AwayError) and job.kind == "sync_source":
                    # Disque débranché, partage éteint : ce n'est pas une panne.
                    complete(conn, job.id)
                    conn.execute(
                        text("UPDATE sources SET last_sync_at = now(), last_sync_status = :e WHERE id = :s"),
                        {"e": json.dumps({"waiting": str(e)[:500]}), "s": job.payload["source_id"]},
                    )
                    return
                fail(conn, job, str(e))
                self._say_trouble(conn, job, str(e))
                self._give_up(conn, job, str(e))
        except Exception as e:  # noqa: BLE001 - une tâche ne doit jamais arrêter le worker
            log.exception("tâche %s en échec", job.id)
            with self.db.org(org_id) as conn:
                fail(conn, job, f"{type(e).__name__}: {e}")
                self._say_trouble(conn, job, str(e) if isinstance(e, ConnectorError) else "lecture interrompue")
                self._give_up(conn, job, "Ragoria n'a pas pu lire ce fichier : il est peut-être abîmé")
        else:
            with self.db.org(org_id) as conn:
                complete(conn, job.id)
                if getattr(report, "outdated", False):
                    enqueue(conn, org_id, "sync_source", {**job.payload, "mode": "full"},
                            dedup_key=f"sync:{job.payload['source_id']}", priority=20)  # fmt: skip
                elif getattr(report, "remaining", 0):
                    # Boîte en ligne lue par passages (ADR-0096) : ce qui vient d'être trouvé est d'abord
                    # indexé (priorité 50), puis les messages plus anciens sont demandés.
                    enqueue(conn, org_id, "sync_source", {**job.payload, "mode": "full"},
                            dedup_key=f"sync:{job.payload['source_id']}", priority=60)  # fmt: skip

    @staticmethod
    def _give_up(conn, job: Job, reason: str) -> None:
        """Dernier essai manqué : le document le dit, au lieu de rester « en cours » pour toujours."""
        if job.kind == "ingest_document" and job.attempts >= job.max_attempts:
            conn.execute(
                text("""UPDATE documents SET status = 'failed', status_detail = :e, updated_at = now()
                        WHERE id = :d AND status IN ('pending', 'processing')"""),
                {"e": reason[:500], "d": job.payload["document_id"]},
            )

    @staticmethod
    def _say_trouble(conn, job: Job, reason: str) -> None:
        """L'écran « Connecteurs » dit pourquoi une source n'est plus lue ; la prochaine lecture réussie l'efface."""
        if job.kind != "sync_source":
            return
        last = conn.execute(
            text("SELECT last_sync_status FROM sources WHERE id = :s"), {"s": job.payload["source_id"]}
        ).scalar_one_or_none()
        try:
            kept = json.loads(last or "{}")
        except ValueError:
            kept = {}
        kept.pop("waiting", None)
        conn.execute(
            text("UPDATE sources SET last_sync_status = :e WHERE id = :s"),
            {"e": json.dumps({**kept, "trouble": reason[:500]}), "s": job.payload["source_id"]},
        )

    def run_until_idle(self, max_rounds: int = 100) -> int:
        total = 0
        for _ in range(max_rounds):
            n = self.run_once()
            total += n
            if n == 0:
                break
        return total

    def run_forever(self, idle_sleep: float = 2.0) -> None:
        if threading.current_thread() is threading.main_thread():  # en Desktop : fil du lanceur (ADR-0033)
            signal.signal(signal.SIGTERM, lambda *_: self.stop())
        if self.alone:  # une tâche « en cours » à l'ouverture ne l'est plus : rien n'attend dix minutes pour reprendre
            self._resume()
        last_stale_check = 0.0
        last_purge = -self.PURGE_EVERY_S  # première purge dès le démarrage
        last_review = -self.REVIEW_EVERY_S
        last_news = time.monotonic() - self.NEWS_EVERY_S + self.NEWS_FIRST_S  # le temps que tout soit démarré
        while not self._stop:
            self._heartbeat()
            if time.monotonic() - last_stale_check > 60:
                try:
                    self._requeue_stale()
                    self.schedule_syncs()
                except Exception:  # noqa: BLE001 - la planification ne doit jamais arrêter l'indexation
                    log.exception("planification des synchronisations en échec")
                last_stale_check = time.monotonic()
            if time.monotonic() - last_review > self.REVIEW_EVERY_S:
                try:
                    self.review_shares()
                except Exception:  # noqa: BLE001 - la revue des liens ne doit jamais arrêter l'indexation
                    log.exception("revue des pages partagées en échec")
                last_review = time.monotonic()
            if time.monotonic() - last_news > self.NEWS_EVERY_S:
                try:
                    self.tell_team()
                except Exception:  # noqa: BLE001 - l'assistance ne doit jamais arrêter l'indexation
                    log.exception("état de l'installation non envoyé")
                last_news = time.monotonic()
            if time.monotonic() - last_purge > self.PURGE_EVERY_S:
                try:
                    self.purge_retention()
                except Exception:  # noqa: BLE001 - la purge ne doit jamais arrêter l'indexation
                    log.exception("purge de conservation en échec ; nouvel essai dans une heure")
                    last_purge = time.monotonic() - self.PURGE_EVERY_S + 3600
                else:
                    last_purge = time.monotonic()
            pause = 0.0
            try:
                if self.run_once(self.SLICE_S) == 0:
                    pause = idle_sleep
            except Exception:  # noqa: BLE001 - base redémarrée ou injoignable : on attend son retour (ADR-0120)
                log.exception("base de données injoignable : nouvel essai dans quelques secondes")
                pause = self.RETRY_S
            for _ in range(int(pause * 10)):  # arrêt demandé : pris en compte en 0,1 s
                if self._stop:
                    break
                time.sleep(0.1)

    HEARTBEAT = Path(tempfile.gettempdir()) / "urag-worker-heartbeat"

    def _heartbeat(self) -> None:
        """Preuve de vie pour la sonde de santé du conteneur (fichier daté à chaque tour)."""
        try:
            self.HEARTBEAT.touch()
        except OSError:
            log.warning("battement de cœur impossible à écrire")

    STALE_AFTER_S = 600
    RETRY_S = 5.0
    SLICE_S = 30  # entre deux tours : planification, revue des liens partagés, signe de vie
    PURGE_EVERY_S = 24 * 3600
    REVIEW_EVERY_S = 300
    NEWS_EVERY_S = 1800
    NEWS_FIRST_S = 120

    def review_shares(self, transport=None) -> int:
        """Pages partagées par un lien (ADR-0101) : arrête celles que plus aucun droit ne permet."""
        if self.box is None:
            return 0
        with self.db.anonymous() as conn:
            orgs = conn.execute(text("SELECT * FROM urag_orgs_with_shared_pages()")).scalars().all()
        stopped = sum(sharing.review(self.db, self.box, o, bool(self.share_site), transport) for o in orgs)
        if stopped:
            log.info("%s page(s) partagée(s) arrêtée(s)", stopped)
        return stopped

    def tell_team(self, transport=None) -> int:
        """État technique pour l'équipe Ragoria (ADR-0136), des seules organisations qui l'ont accepté ; et
        effacement de ce qu'elle gardait de celles qui ont retiré leur accord."""
        around = self.surroundings
        if self.box is None or around is None:
            return 0
        with self.db.anonymous() as conn:
            orgs = conn.execute(text("SELECT * FROM urag_orgs_with_assistance()")).scalars().all()

        def seen(org_id: uuid.UUID) -> assistance.Surroundings:
            try:
                lost = len(self.ingestion.index_gaps(org_id)[0])
            except Exception:  # noqa: BLE001 - index injoignable : c'est justement ce qu'il faut dire
                lost = None
            return replace(around, lost=lost)

        done = [assistance.turn(self.db, self.box, o, partial(seen, o), transport) for o in orgs]
        if any(done):
            log.info("assistance : %s", ", ".join(x for x in done if x))
        return len([x for x in done if x and x != "echec"])

    def purge_retention(self) -> dict[str, int]:
        """Durées de conservation (décisions Q3, Q4) : conversations et audit au-delà de la durée de
        chaque organisation (12 mois par défaut) ; trace de la purge, sans contenu, dans l'audit."""
        with self.db.anonymous() as conn:
            rows = conn.execute(text("SELECT * FROM urag_retention_purge()")).all()
        total = {"conversations": 0, "audit": 0}
        for r in rows:
            total["conversations"] += r.purged_conversations
            total["audit"] += r.purged_audit
            if r.purged_conversations or r.purged_audit:
                with self.db.org(r.org) as conn:
                    record(
                        conn,
                        r.org,
                        "retention.purge",
                        details={"conversations": r.purged_conversations, "audit": r.purged_audit},
                    )
            with self.db.org(r.org) as conn:
                # Pages d'une lecture jamais finie, et documents dont le sens attend toujours (ADR-0145).
                conn.execute(text("DELETE FROM page_readings WHERE created_at < now() - interval '30 days'"))
                page_words.tidy(conn)
                if again := understand_again(conn):
                    log.info("%s document(s) à étudier de nouveau", again)
        log.info("purge de conservation", extra=total)
        return total

    def schedule_syncs(self) -> int:
        """Synchronisations planifiées (ADR-0032) : incrémentale à intervalle, contrôle complet quotidien."""
        with self.db.anonymous() as conn:
            due = conn.execute(text("SELECT * FROM urag_sources_due()")).all()
        queued = 0
        for row in due:
            with self.db.org(row.org_id) as conn:
                job = enqueue(
                    conn,
                    row.org_id,
                    "sync_source",
                    {"source_id": str(row.source_id), "mode": "full" if row.full_sync else "quick"},
                    dedup_key=f"sync:{row.source_id}",
                    priority=REGULAR,
                )
                queued += job is not None
        return queued

    def _resume(self) -> None:
        try:
            self._requeue_stale(0)
        except Exception:  # noqa: BLE001 - base pas encore prête : le contrôle régulier s'en chargera
            log.exception("tâches interrompues non reprises à l'ouverture")

    def _requeue_stale(self, after_s: int = STALE_AFTER_S) -> int:
        """Remet en file les tâches abandonnées (worker arrêté en pleine tâche), dans chaque organisation."""
        with self.db.anonymous() as conn:
            orgs = conn.execute(text("SELECT * FROM urag_orgs_with_stale_jobs(:s)"), {"s": after_s}).scalars().all()
        total = 0
        for org_id in orgs:
            with self.db.org(org_id) as conn:
                total += requeue_stale(conn, after_s)
        if total:
            log.warning("%s tâche(s) abandonnée(s) remise(s) en file", total)
        return total


def build(settings: Settings, encoder: Encoder | None = None) -> Worker:
    box = None
    relais.configure(settings.connect_relay)  # jetons des comptes reliés en un clic (ADR-0096)
    if settings.master_key_file is not None:
        from urag_core.security import SecretBox, load_master_key
        from urag_core.sources import configure_secrets

        box = SecretBox(load_master_key(settings.master_key_file))
        configure_secrets(box)  # identifiants des sources
    db = Database(settings.database_url, pool_size=4)
    api_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
    encoder = encoder or build_encoder(settings)
    from urag_core.ai.online import vision_reader
    from urag_core.extraction.tableaux import TableReader
    from urag_core.ocr import build_engine

    ingestion = IngestionService(
        db,
        VectorStore(settings.qdrant_url, api_key),
        encoder,
        settings.tmp_dir,
        ocr=build_engine(settings.ocr_engine),
        tika_url=settings.tika_url,
        vision_for=lambda conn, org_id: vision_reader(conn, org_id, box),  # manuscrit (ADR-0046)
        tables=TableReader(settings.pdf_tables_model_dir, settings.pdf_tables, settings.onnx_threads),
    )
    worker = Worker(db, ingestion, box=box, share_site=settings.share_site)
    if settings.assistance and not settings.demo:
        server_model = None if settings.mode == "desktop" else settings.chat_model
        worker.surroundings = assistance.Surroundings(settings.tmp_dir, None, server_model=server_model)
    return worker


def run() -> None:
    from urag_core.logs import configure

    configure()
    build(get_settings()).run_forever()
