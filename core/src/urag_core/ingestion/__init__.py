# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Ingestion : synchronisation d'une source et indexation d'un document (docs/ARCHITECTURE.md §4.1).

- ``sync_source`` : liste la source, met à jour les documents (idempotent par
  ``(source_id, external_id)``), calcule les droits, marque les disparus comme
  supprimés et crée une tâche ``ingest_document`` par document nouveau ou modifié.
- ``ingest_document`` : télécharge, calcule l'empreinte, extrait, découpe, encode,
  écrit la version et les fragments, publie les vecteurs, puis bascule la version
  courante de façon atomique. Un échec ne concerne que ce document.

Confiée au travailleur, la première lecture se fait en deux temps (ADR-0145) : les mots d'abord, et le document répond
aussitôt ; le sens de chaque passage ensuite (tâche ``jobs.UNDERSTAND``), quand plus aucun document n'attend ses mots.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, text
from urag_connectors_base import (
    AccessDeniedError,
    BaseConnector,
    ConnectorError,
    NotFoundError,
    TransientError,
    UnsupportedError,
)

from .. import library_vectors, page_words, premieres_questions
from ..chunking import ChunkDraft, ChunkingProfile, chunk_document
from ..embeddings import Encoder, collection_name
from ..extraction import (
    FAITHFUL,
    WITH_TABLES,
    ExtractionError,
    UnsupportedFormatError,
    detect_language,
    extract,
    scanned_pages,
)
from ..injection import suspicious_reason
from ..jobs import (
    ASKED,
    ASKED_MEANING,
    BETTER,
    DEEP,
    NEW,
    Later,
    Paused,
    enqueue,
    meaning_coming,
    understand_later,
)
from ..ocr import LocalRereadEngine, OcrEngine, OnlineVisionEngine
from ..permissions import document_keys
from ..storage import Database, VectorPoint, VectorStore
from .rythme import Gone, Pace, ScannedPages

log = logging.getLogger(__name__)


# Version du traitement d'indexation : à augmenter quand l'extraction, le découpage ou le texte
# encodé changent ; les documents indexés avec une version antérieure sont réindexés.
# 1 : phases 1 et 2 ; 2 : contexte du document en tête des passages (ADR-0021) ;
# 3 : sommaires et index reconnus (fragments « navigation »).
PIPELINE_VERSION = 3
# Dossiers de fichiers sans droits par document : seule la liste compte pour savoir si quelque chose a changé.
FILE_SHARES = ("local_files", "webdav")
PICTURES = ("png", "jpg", "jpeg", "tif", "tiff")
SLICE = 16  # passages compris d'un trait : un arrêt ne fait perdre que la tranche en cours
LONG_SCAN = 3  # pages à reconnaître à partir desquelles un document laisse passer les plus courts


@dataclass
class SyncReport:
    seen: int = 0
    queued: int = 0
    unchanged: int = 0
    deleted: int = 0
    access_changed: int = 0
    mode: str = "full"
    batches: int = 0  # lots de changements appliqués (synchronisation incrémentale)
    principals: int = 0  # identités externes (utilisateurs et groupes) synchronisées
    remaining: int = 0  # conversations anciennes pas encore lues : la suite arrive au passage suivant
    deferred: int = 0  # restés chez un service en ligne, jamais lus : ignorés tant qu'ils n'ont pas été téléchargés
    waiting: str | None = None  # emplacement absent ou vide : rien n'a été retiré ; ou limite atteinte
    outdated: bool = False  # réglages changés pendant la lecture : à refaire aussitôt avec les nouveaux
    link_proposals: int = 0  # correspondances proposées, à confirmer par un administrateur
    errors: list[str] = field(default_factory=list)


@dataclass
class IngestReport:
    document_id: uuid.UUID
    status: str
    chunks: int = 0
    detail: str | None = None


@dataclass(frozen=True)
class EmbeddingProfile:
    id: uuid.UUID
    collection: str
    dimension: int


HANDWRITING_KEY = "handwriting_online"  # réglage de la source (ADR-0046), faux par défaut


def _without_tables(extractor: str | None, ocr_engine: str | None) -> bool:
    """PDF lu ligne par ligne, sans chercher ses tableaux. Un PDF passé par l'OCR n'est pas relu pour cela : ses
    pages scannées repartiraient à l'OCR, voire à la lecture en ligne, sans rien y gagner."""
    name = extractor or ""
    return ocr_engine is None and name.startswith("pypdfium2/") and not name.endswith(WITH_TABLES)


READERS = ("python-docx", "csv", "text", "openpyxl/", "python-pptx/", "html.parser")


def _partly_read(extractor: str | None) -> bool:
    """Document bureautique lu avant la lecture fidèle (ADR-0121) : montants coupés, textes oubliés."""
    name = extractor or ""
    return name.startswith(READERS) and not name.endswith(FAITHFUL)


class IngestionService:
    def __init__(
        self,
        db: Database,
        vectors: VectorStore,
        encoder: Encoder,
        tmp_dir: Path,
        chunking: ChunkingProfile | None = None,
        ocr: OcrEngine | None = None,
        tika_url: str | None = None,
        vision_for=None,
        tables=None,
    ) -> None:
        self.ocr = ocr
        self.tables = tables  # lecture des tableaux des PDF (extraction.tableaux.TableReader, ADR-0116), ou None
        # Manuscrit (ADR-0046) : (conn, org_id) -> lecteur de page en ligne, ou None si non autorisé.
        self.vision_for = vision_for
        self.tika_url = tika_url  # formats anciens (DOC, XLS, PPT, RTF, ODT), facultatif
        self.db = db
        self.vectors = vectors
        self.encoder = encoder
        self.tmp_dir = tmp_dir
        self.chunking = chunking or ChunkingProfile()
        self._profile: EmbeddingProfile | None = None

    # -------------------------------------------------------------- profil

    def profile(self, conn: Connection) -> EmbeddingProfile:
        """Profil d'embedding de l'encodeur ; créé et activé s'il n'existe aucun profil actif."""
        if self._profile is not None:
            return self._profile
        name = collection_name(self.encoder.model_name, self.encoder.model_revision)
        row = conn.execute(
            text("""
            SELECT id, collection_name, dimension FROM embedding_profiles
            WHERE model_name = :m AND model_revision = :r"""),
            {"m": self.encoder.model_name, "r": self.encoder.model_revision},
        ).first()
        if row is None:
            has_active = conn.execute(
                text("SELECT EXISTS (SELECT 1 FROM embedding_profiles WHERE state = 'active')")
            ).scalar_one()
            row = conn.execute(
                text("""
                INSERT INTO embedding_profiles (model_name, model_revision, dimension, collection_name, state)
                VALUES (:m, :r, :d, :c, CAST(:s AS embedding_state))
                ON CONFLICT (model_name, model_revision) DO UPDATE SET model_name = EXCLUDED.model_name
                RETURNING id, collection_name, dimension"""),
                {
                    "m": self.encoder.model_name,
                    "r": self.encoder.model_revision,
                    "d": self.encoder.dimension,
                    "c": name,
                    "s": "building" if has_active else "active",
                },
            ).first()
        self.vectors.ensure_collection(row.collection_name, row.dimension)
        self._profile = EmbeddingProfile(row.id, row.collection_name, row.dimension)
        return self._profile

    # -------------------------------------------------------------- source

    @staticmethod
    def _source(conn: Connection, source_id: uuid.UUID) -> Any:
        row = conn.execute(
            text("""
            SELECT id, org_id, space_id, kind::text AS kind, config, inherit_space_access, enabled, secret_id
            FROM sources WHERE id = :s"""),
            {"s": source_id},
        ).first()
        if row is None:
            raise LookupError(f"source introuvable : {source_id}")
        return row

    @staticmethod
    def connector_for(conn: Connection, source: Any) -> BaseConnector:
        from ..sources import open_connector

        return open_connector(conn, source.org_id, source.id, source.kind, source.config, source.secret_id)

    def _external_ids(self, conn: Connection, source_id: uuid.UUID) -> dict:
        from urag_connectors_base import ExternalPrincipalRef

        rows = conn.execute(
            text("SELECT id, kind::text, external_id FROM external_principals WHERE source_id = :s"), {"s": source_id}
        )
        return {ExternalPrincipalRef(r.kind, r.external_id): r.id for r in rows}

    @staticmethod
    def _sync_principals(conn: Connection, org_id: uuid.UUID, source_id: uuid.UUID, snapshot: Any) -> tuple[int, int]:
        """Recopie utilisateurs, groupes et appartenances de la source (ADR-0016).

        Une identité disparue de la source est supprimée, avec ses correspondances : l'accès
        tombe immédiatement. Une correspondance n'est que *proposée* (identifiant ou courriel
        identique, un seul compte possible) ; elle ne donne aucun droit avant confirmation.
        """
        for ref in snapshot.principals:
            info = snapshot.info.get(ref)
            conn.execute(
                text("""
                INSERT INTO external_principals (org_id, source_id, kind, external_id, display_name, login, email)
                VALUES (:o, :s, CAST(:k AS principal_kind), :x, :n, :l, :e)
                ON CONFLICT (source_id, kind, external_id) DO UPDATE SET display_name = EXCLUDED.display_name,
                    login = EXCLUDED.login, email = EXCLUDED.email, synced_at = now()"""),
                {
                    "o": org_id,
                    "s": source_id,
                    "k": ref.kind,
                    "x": ref.external_id,
                    "n": info.display_name if info else None,
                    "l": info.login if info else None,
                    "e": info.email if info else None,
                },
            )
        conn.execute(
            text("""
            DELETE FROM external_principals WHERE source_id = :s
              AND NOT (kind::text || ':' || external_id = ANY(CAST(:keep AS text[])))"""),
            {"s": source_id, "keep": [f"{r.kind}:{r.external_id}" for r in snapshot.principals]},
        )
        conn.execute(
            text("""DELETE FROM external_group_members WHERE external_group_id IN
                    (SELECT id FROM external_principals WHERE source_id = :s)"""),
            {"s": source_id},
        )
        if snapshot.memberships:
            conn.execute(
                text("""
                INSERT INTO external_group_members (org_id, external_group_id, external_user_id)
                SELECT :o, g.id, u.id
                FROM unnest(CAST(:groups AS text[]), CAST(:users AS text[])) AS m(gx, ux)
                JOIN external_principals g ON g.source_id = :s AND g.kind = 'group' AND g.external_id = m.gx
                JOIN external_principals u ON u.source_id = :s AND u.kind = 'user' AND u.external_id = m.ux
                ON CONFLICT DO NOTHING"""),
                {
                    "o": org_id,
                    "s": source_id,
                    "groups": [g.external_id for g, _ in snapshot.memberships],
                    "users": [u.external_id for _, u in snapshot.memberships],
                },
            )
        proposals = conn.execute(
            text("""
            INSERT INTO principal_links (org_id, user_id, external_principal_id, verified)
            SELECT :o, (array_agg(u.id))[1], ep.id, false
            FROM external_principals ep
            JOIN users u ON u.status = 'active' AND (
                 (ep.login IS NOT NULL AND lower(u.login) = lower(ep.login))
              OR (ep.email IS NOT NULL AND lower(u.email) = lower(ep.email)))
            WHERE ep.source_id = :s AND ep.kind = 'user'
              AND NOT EXISTS (SELECT 1 FROM principal_links pl WHERE pl.external_principal_id = ep.id)
            GROUP BY ep.id
            HAVING count(DISTINCT u.id) = 1  -- ambigu : aucune proposition
            ON CONFLICT DO NOTHING"""),
            {"o": org_id, "s": source_id},
        ).rowcount
        return len(snapshot.principals), proposals

    def sync_source(self, org_id: uuid.UUID, source_id: uuid.UUID, mode: str = "auto") -> SyncReport:
        """Synchronise une source.

        - ``full`` : liste complète, disparus retirés de l'index ; pour une source incrémentale,
          le curseur est relevé *avant* la liste, pour ne perdre aucun changement survenu pendant.
        - ``auto`` : incrémental si la source le permet et qu'un curseur existe, sinon complet.
        - ``quick`` : comme ``auto``, mais rien n'est refait si la liste est exactement celle de la dernière
          fois (dossier relu toutes les quelques minutes, ADR-0095).

        En incrémental, chaque lot est appliqué dans une transaction qui enregistre aussi le
        curseur : une synchronisation interrompue reprend au dernier lot terminé, sans perte ni
        doublon (scénario de recette 16).
        """
        with self.db.org(org_id) as conn:
            source = self._source(conn, source_id)
            if not source.enabled:
                raise UnsupportedError("source désactivée")
            cursor = conn.execute(text("SELECT sync_cursor FROM sources WHERE id = :s"), {"s": source_id}).scalar()
            connector = self.connector_for(conn, source)
        incremental = connector.capabilities.incremental
        if mode != "full" and incremental and cursor is not None:
            report = self._sync_incremental(org_id, source, connector, cursor)
        else:
            known = cursor.get("empreinte") if mode == "quick" and not incremental and cursor else None
            report = self._sync_full(org_id, source, connector, incremental, known)
        # Une première lecture peut durer des heures. Droits de l'espace retirés ou dossiers changés entre-temps :
        # la demande de synchronisation faite à ce moment-là a été confondue avec celle qui tournait (ADR-0120).
        with self.db.org(org_id) as conn:
            now = self._source(conn, source_id)
        report.outdated = now.enabled and any(
            getattr(now, k) != getattr(source, k) for k in ("config", "inherit_space_access", "space_id")
        )
        return report

    def _finder(self):
        """Modèle des tableaux, s'il est activé et déjà téléchargé."""
        return self.tables.finder() if self.tables is not None else None

    def _listing(self, source: Any, documents: list[Any]) -> str:
        """Empreinte d'une liste : ce que contient la source, et ce que Ragoria sait en faire."""
        abilities = [PIPELINE_VERSION, self.ocr is not None, str(source.space_id), source.inherit_space_access,
                     bool((source.config or {}).get(HANDWRITING_KEY)), FAITHFUL]  # fmt: skip
        if self._finder() is not None:
            abilities.append(WITH_TABLES)
        lines = sorted(f"{d.ref.external_id}|{d.ref.version}|{d.deferred}" for d in documents)
        return hashlib.sha256("\n".join([json.dumps(abilities), *lines]).encode()).hexdigest()

    def _known(self, conn: Connection, source_id: uuid.UUID) -> dict[str, Any]:
        """Documents présents de la source. ``healthy`` : lu, écarté, ou lecture déjà en file ; un document en échec
        ou d'un traitement dépassé est redonné en entier par le connecteur, pour être repris."""
        from urag_connectors_base import Known

        rows = conn.execute(
            text("""
            SELECT d.external_id, d.source_version, d.source_metadata, (
                d.excluded OR d.status = 'excluded'
                OR (d.status IN ('indexed', 'indexed_with_warning') AND coalesce(v.pipeline_version >= :p, false)
                    AND NOT (d.status = 'indexed_with_warning' AND v.ocr_engine IS NULL AND :ocr)
                    AND NOT (:tables AND v.ocr_engine IS NULL AND coalesce(v.extractor, '') LIKE 'pypdfium2/%'
                             AND v.extractor NOT LIKE '%' || :with)
                    AND NOT (coalesce(v.extractor, '') LIKE ANY(CAST(:readers AS text[]))
                             AND v.extractor NOT LIKE '%' || :faithful))
                OR EXISTS (SELECT 1 FROM jobs j WHERE j.dedup_key = 'ingest:' || d.id
                           AND j.status IN ('queued', 'running'))) AS healthy
            FROM documents d LEFT JOIN document_versions v ON v.id = d.current_version_id
            WHERE d.source_id = :s AND d.deleted_at IS NULL"""),
            {"s": source_id, "p": PIPELINE_VERSION, "ocr": self.ocr is not None, "with": WITH_TABLES,
             "tables": self._finder() is not None, "readers": [f"{x}%" for x in READERS], "faithful": FAITHFUL},
        )  # fmt: skip
        return {r.external_id: Known(r.source_version, dict(r.source_metadata or {}), r.healthy) for r in rows}

    EMPTY_GRACE = timedelta(hours=24)

    def _emptied(self, conn: Connection, source: Any) -> str | None:
        """Dossier soudain vide alors qu'il contenait des documents : souvent un disque ou un partage qui n'est
        plus monté. On attend un jour avant de croire que tout a été supprimé."""
        if source.kind not in FILE_SHARES:
            return None
        row = conn.execute(
            text("""SELECT last_sync_status AS last, now() AS now,
                           EXISTS (SELECT 1 FROM documents WHERE source_id = :s AND deleted_at IS NULL) AS had
                    FROM sources WHERE id = :s"""),
            {"s": source.id},
        ).one()
        if not row.had:
            return None
        try:
            since = json.loads(row.last or "{}").get("empty_since")
        except ValueError:
            since = None
        if since and row.now - datetime.fromisoformat(since) >= self.EMPTY_GRACE:
            return None
        return since or row.now.isoformat()

    def _sync_full(
        self, org_id: uuid.UUID, source: Any, connector: BaseConnector, incremental: bool, known: str | None = None
    ) -> SyncReport:
        report = SyncReport(mode="full")
        source_id = source.id
        with self.db.org(org_id) as conn:
            profile = self.profile(conn)
        with connector:
            head = connector.current_cursor() if incremental else None
            principals = connector.list_principals() if connector.capabilities.access else None
            if connector.economical:
                with self.db.org(org_id) as conn:
                    connector.known = self._known(conn, source_id)
                    memory = conn.execute(text("SELECT sync_cursor FROM sources WHERE id = :s"), {"s": source_id})
                    connector.memory = dict(memory.scalar() or {})
            documents = list(connector.list_documents())
            report.remaining = connector.remaining
            if connector.truncated:
                report.waiting = f"Limite atteinte : {len(documents)} documents sont lus, les suivants ne le sont pas."
            listing = self._listing(source, documents) if source.kind in FILE_SHARES else None
            if listing is not None and listing == known:
                report.mode, report.seen, report.unchanged = "quick", len(documents), len(documents)
                with self.db.org(org_id) as conn:
                    self._finish_sync(conn, source_id, report, None)
                return report
            accesses = {a.ref.external_id: a for a in connector.get_access([d.ref for d in documents])}

        with self.db.org(org_id) as conn:
            if not documents and (since := self._emptied(conn, source)):
                report.waiting = "Le dossier est vide. Par prudence, ses documents restent dans Ragoria pendant 24 h."
                self._finish_sync(conn, source_id, report, None, empty_since=since)
                return report
            if any(d.deferred for d in documents):
                read = set(
                    conn.execute(
                        text("SELECT external_id FROM documents WHERE source_id = :s AND deleted_at IS NULL"),
                        {"s": source_id},
                    ).scalars()
                )
                kept = [d for d in documents if not d.deferred or d.ref.external_id in read]
                report.deferred, documents = len(documents) - len(kept), kept
            if principals is not None:
                report.principals, report.link_proposals = self._sync_principals(conn, org_id, source_id, principals)
            external_ids = self._external_ids(conn, source_id)
            seen: list[str] = []
            if source.kind in FILE_SHARES:  # les petits d'abord : la première question n'attend pas
                documents = sorted(documents, key=lambda d: d.size_bytes or 0)
            for doc in documents:
                report.seen += 1
                seen.append(doc.ref.external_id)
                if doc.same:
                    report.unchanged += 1
                    continue
                self._upsert(conn, org_id, source, profile, doc, accesses[doc.ref.external_id], external_ids, report)

            # Disparus de la source : retirés de l'index (jamais supprimés de la source).
            gone = (
                conn.execute(
                    text("""
                UPDATE documents SET deleted_at = now(), status = 'deleted', updated_at = now()
                WHERE source_id = :s AND deleted_at IS NULL AND NOT (external_id = ANY(CAST(:seen AS text[])))
                RETURNING id"""),
                    {"s": source_id, "seen": seen},
                )
                .scalars()
                .all()
            )
            self._forget_pages(conn, gone)
            page_words.forget(conn, gone)
            for doc_id in gone:
                self.vectors.delete_where(profile.collection, org_id, "document_id", doc_id)
            report.deleted = len(gone)
            mark = head if incremental else {"empreinte": listing} if listing else None
            if connector.economical:
                mark = connector.memory
            self._finish_sync(conn, source_id, report, mark)
        return report

    def _sync_incremental(self, org_id: uuid.UUID, source: Any, connector: BaseConnector, cursor: Any) -> SyncReport:
        from urag_connectors_base import Change

        report = SyncReport(mode="incremental")
        source_id = source.id
        with self.db.org(org_id) as conn:
            profile = self.profile(conn)
        with connector:
            principals = connector.list_principals() if connector.capabilities.access else None
            if principals is not None:
                with self.db.org(org_id) as conn:
                    report.principals, report.link_proposals = self._sync_principals(
                        conn, org_id, source_id, principals
                    )
            while True:
                batch = connector.list_changes(cursor)
                upserts = [c for c in batch.changes if c.kind != "delete" and c.document is not None]
                accesses = {a.ref.external_id: a for a in connector.get_access([c.ref for c in upserts])}
                with self.db.org(org_id) as conn:  # un lot = une transaction, curseur compris
                    external_ids = self._external_ids(conn, source_id)
                    for change in batch.changes:
                        report.seen += 1
                        if change in upserts:
                            assert isinstance(change, Change) and change.document is not None
                            self._upsert(
                                conn,
                                org_id,
                                source,
                                profile,
                                change.document,
                                accesses[change.ref.external_id],
                                external_ids,
                                report,
                            )
                            continue
                        gone = conn.execute(
                            text("""
                            UPDATE documents SET deleted_at = now(), status = 'deleted', updated_at = now()
                            WHERE source_id = :s AND external_id = :x AND deleted_at IS NULL RETURNING id"""),
                            {"s": source_id, "x": change.ref.external_id},
                        ).scalar()
                        if gone is not None:
                            self._forget_pages(conn, [gone])
                            page_words.forget(conn, [gone])
                            self.vectors.delete_where(profile.collection, org_id, "document_id", gone)
                            report.deleted += 1
                    conn.execute(
                        text("UPDATE sources SET sync_cursor = CAST(:c AS jsonb) WHERE id = :s"),
                        {"s": source_id, "c": json.dumps(batch.cursor)},
                    )
                    report.batches += 1
                cursor = batch.cursor
                if batch.complete:
                    break
        with self.db.org(org_id) as conn:
            self._finish_sync(conn, source_id, report, cursor)
        return report

    @staticmethod
    def _finish_sync(
        conn: Connection, source_id: uuid.UUID, report: SyncReport, cursor: Any, empty_since: str | None = None
    ) -> None:
        status = {k: v for k, v in {**report.__dict__, "empty_since": empty_since}.items() if v is not None}
        conn.execute(
            text("""UPDATE sources SET last_sync_at = now(), last_sync_status = :st, status = 'active',
                     last_full_sync_at = CASE WHEN :full THEN now() ELSE last_full_sync_at END,
                     sync_cursor = CASE WHEN CAST(:c AS text) IS NULL THEN sync_cursor ELSE CAST(:c AS jsonb) END,
                     updated_at = now() WHERE id = :s"""),
            {
                "s": source_id,
                "st": json.dumps(status, default=str),
                "full": report.mode == "full",
                "c": json.dumps(cursor) if cursor is not None else None,
            },
        )

    def _upsert(
        self,
        conn: Connection,
        org_id: uuid.UUID,
        source: Any,
        profile: Any,
        doc: Any,
        access: Any,
        external_ids: dict,
        report: SyncReport,
    ) -> None:
        """Enregistre un document de la source ; met en file son indexation s'il a changé."""
        source_id = source.id
        keys = document_keys(access, source.space_id, source.inherit_space_access, external_ids)
        row = conn.execute(
            text("""
            INSERT INTO documents (org_id, source_id, external_id, title, filename, extension, mime_type,
                size_bytes, source_created_at, source_modified_at, source_version, author, doc_class,
                location, metadata, source_metadata, access_keys, deny_keys, acl_status, acl_snapshot, acl_synced_at)
            VALUES (:o, :s, :x, :t, :fn, :ext, :mime, :size, :cr, :mo, :v, :au, :dc, :loc,
                CAST(:md AS jsonb), CAST(:smd AS jsonb), CAST(:keys AS text[]), CAST(:deny AS text[]),
                CAST(:acl AS acl_status),
                CAST(:snap AS jsonb), now())
            ON CONFLICT (source_id, external_id) DO UPDATE SET
                title = EXCLUDED.title, filename = EXCLUDED.filename, extension = EXCLUDED.extension,
                mime_type = EXCLUDED.mime_type, size_bytes = EXCLUDED.size_bytes,
                source_modified_at = EXCLUDED.source_modified_at, author = EXCLUDED.author,
                doc_class = EXCLUDED.doc_class, location = EXCLUDED.location,
                metadata = EXCLUDED.metadata, source_metadata = EXCLUDED.source_metadata,
                access_keys = EXCLUDED.access_keys, deny_keys = EXCLUDED.deny_keys, acl_status = EXCLUDED.acl_status,
                acl_snapshot = EXCLUDED.acl_snapshot, acl_synced_at = now(), deleted_at = NULL,
                source_version = EXCLUDED.source_version, updated_at = now()
            RETURNING id, status::text AS status, current_version_id, excluded,
                (xmax = 0) AS inserted,
                (SELECT d.source_version FROM documents d WHERE d.id = documents.id) AS old_version,
                (SELECT d.access_keys FROM documents d WHERE d.id = documents.id) AS old_keys,
                (SELECT d.deny_keys FROM documents d WHERE d.id = documents.id) AS old_deny,
                (SELECT d.deleted_at FROM documents d WHERE d.id = documents.id) AS old_deleted,
                (SELECT v.ocr_engine FROM document_versions v WHERE v.id = documents.current_version_id)
                    AS current_ocr,
                (SELECT v.pipeline_version FROM document_versions v WHERE v.id = documents.current_version_id)
                    AS current_pipeline,
                (SELECT v.extractor FROM document_versions v WHERE v.id = documents.current_version_id)
                    AS current_extractor"""),
            {
                "o": org_id,
                "s": source_id,
                "x": doc.ref.external_id,
                "t": doc.title[:500],
                "fn": doc.filename,
                "ext": doc.extension,
                "mime": doc.mime_type,
                "size": doc.size_bytes,
                "cr": doc.created_at,
                "mo": doc.modified_at,
                "v": doc.ref.version,
                "au": doc.author,
                "dc": doc.doc_class,
                "loc": doc.location,
                "md": json.dumps(doc.metadata, default=str),
                "smd": json.dumps(doc.source_metadata, default=str),
                "keys": list(keys.keys),
                "deny": list(keys.deny),
                "acl": "complete" if keys.complete else "uncertain",
                "snap": json.dumps({"reason": keys.reason, **access.raw}, default=str),
            },
        ).first()
        changed = (
            row.inserted
            or row.old_version != doc.ref.version
            or row.old_deleted is not None
            or row.status not in ("indexed", "indexed_with_warning")
            # pages scannées laissées sans texte, alors qu'un moteur OCR est maintenant disponible
            or (self.ocr is not None and row.status == "indexed_with_warning" and row.current_ocr is None)
            # lecture du manuscrit par l'IA en ligne accordée depuis pour cette source (ADR-0046)
            or (
                self.vision_for is not None
                and (getattr(source, "config", None) or {}).get(HANDWRITING_KEY)
                and row.status == "indexed_with_warning"
                and row.current_ocr is not None
                and "+vision" not in row.current_ocr
            )
            # PDF lu avant que les tableaux ne gardent leurs colonnes (ADR-0116)
            or (self._finder() is not None and _without_tables(row.current_extractor, row.current_ocr))
            or _partly_read(row.current_extractor)
            # traitement d'indexation amélioré depuis (découpage, contexte…) : réindexation
            or (row.current_pipeline is not None and row.current_pipeline < PIPELINE_VERSION)
        )
        changed_keys = list(row.old_keys or []) != list(keys.keys) or list(row.old_deny or []) != list(keys.deny)
        if changed_keys and row.current_version_id:
            # Même si le document est aussi à relire : une GED crée souvent une version en changeant les droits, et un
            # contenu identique n'est pas réindexé.
            report.access_changed += 1
            self.vectors.set_access_keys(profile.collection, org_id, row.id, keys.keys, keys.deny)
        if changed and not row.excluded:  # exclu par un administrateur : jamais réindexé automatiquement
            # Un document déjà lu, seulement à mieux lire, passe après les nouveaux : il répond déjà.
            answers = row.old_deleted is None and row.status in ("indexed", "indexed_with_warning")
            if (
                enqueue(
                    conn,
                    org_id,
                    "ingest_document",
                    {"document_id": str(row.id)},
                    dedup_key=f"ingest:{row.id}",
                    priority=BETTER
                    if answers and row.old_version == doc.ref.version
                    else ASKED
                    if source.kind == "user_upload"  # une personne attend ce document : il passe devant le reste
                    else NEW,
                )
                is not None
            ):
                report.queued += 1
        else:
            report.unchanged += 1

    # -------------------------------------------------------------- document

    def _set_status(self, org_id: uuid.UUID, document_id: uuid.UUID, status: str, detail: str | None) -> None:
        with self.db.org(org_id) as conn:
            conn.execute(
                text(
                    "UPDATE documents SET status = CAST(:st AS index_status), status_detail = :d, "
                    "updated_at = now() WHERE id = :i"
                ),
                {"st": status, "d": detail, "i": document_id},
            )

    def _not_read(self, org_id: uuid.UUID, document_id: uuid.UUID, status: str, detail: str | None) -> bool:
        """Lecture manquée. Faux si le document avait déjà été lu et n'a pas changé : sa lecture d'avant est encore
        juste, et continue de répondre."""
        with self.db.org(org_id) as conn:
            return bool(
                conn.execute(
                    text("""
                    UPDATE documents SET status = CAST(:st AS index_status), status_detail = :d, updated_at = now()
                    WHERE id = :i AND status NOT IN ('indexed', 'indexed_with_warning')"""),
                    {"st": status, "d": detail, "i": document_id},
                ).rowcount
            )

    @staticmethod
    def _still_good(conn: Connection, document_id: uuid.UUID) -> None:
        """Rien de nouveau dans le document : il reprend l'état de sa version courante, et répond de nouveau."""
        conn.execute(
            text("""
            UPDATE documents d SET status = v.status, sha256 = v.sha256, updated_at = now(), status_detail =
                (SELECT string_agg(w, '; ') FROM jsonb_array_elements_text(v.warnings) w)
            FROM document_versions v WHERE d.id = :i AND d.status = 'processing' AND v.id = d.current_version_id"""),
            {"i": document_id},
        )

    def _nothing_better(
        self, org_id: uuid.UUID, document_id: uuid.UUID, same: Any, extractor: str, pace: Pace | None
    ) -> IngestReport:
        """Relu sans rien y gagner : la lecture d'avant reste, et c'est noté pour ne pas recommencer."""
        with self.db.org(org_id) as conn:
            conn.execute(
                text("UPDATE document_versions SET extractor = :x WHERE id = :v"), {"x": extractor, "v": same.id}
            )
        return self._unchanged(org_id, document_id, same, pace)

    def _unchanged(self, org_id: uuid.UUID, document_id: uuid.UUID, same: Any, pace: Pace | None) -> IngestReport:
        """Rien à refaire, sauf si l'index a perdu ses passages : ceux d'un document retiré puis remis à sa place."""
        with self.db.org(org_id) as conn:
            profile = self.profile(conn)
        if self.vectors.version_count(profile.collection, org_id, same.id) < same.chunk_count:
            if pace is None:
                self.restore_vectors(org_id, document_id)
            else:  # ses mots répondent déjà
                with self.db.org(org_id) as conn:
                    understand_later(conn, org_id, document_id, same.id, DEEP)
        return IngestReport(document_id, "unchanged", same.chunk_count)

    def _same_passages(self, org_id: uuid.UUID, version_id: uuid.UUID, drafts: list[Any]) -> bool:
        with self.db.org(org_id) as conn:
            rows = conn.execute(
                text("SELECT kind, text FROM chunks WHERE version_id = :v ORDER BY ordinal"), {"v": version_id}
            )
            return [(r.kind, r.text) for r in rows] == [(d.kind, d.text) for d in drafts]

    def ingest_document(self, org_id: uuid.UUID, document_id: uuid.UUID, pace: Pace | None = None) -> IngestReport:
        """Lit un document. Avec ``pace`` (donné par le travailleur), la première lecture se fait en deux temps et une
        longue lecture peut être interrompue : ``Paused`` et ``Later`` remontent alors au travailleur."""
        report = self._read(org_id, document_id, pace)
        with self.db.org(org_id) as conn:  # lu, ou illisible : il n'y a plus rien à reprendre
            self._forget_pages(conn, [document_id])
            page_words.keep_current(conn, document_id)
        return report

    @staticmethod
    def _forget_pages(conn: Connection, document_ids: list[uuid.UUID]) -> None:
        conn.execute(
            text("DELETE FROM page_readings WHERE document_id = ANY(CAST(:ids AS uuid[]))"),
            {"ids": [str(i) for i in document_ids]},
        )

    def _read(self, org_id: uuid.UUID, document_id: uuid.UUID, pace: Pace | None) -> IngestReport:
        work_dir = self.tmp_dir / f"ingest-{uuid.uuid4().hex}"
        try:
            return self._ingest(org_id, document_id, work_dir, pace)
        except (Paused, Later):
            self._not_read(org_id, document_id, "pending", None)
            raise
        except Gone:
            return IngestReport(document_id, "deleted", detail="retiré pendant sa lecture")
        except (UnsupportedError, UnsupportedFormatError, AccessDeniedError) as e:
            self._set_status(org_id, document_id, "excluded", str(e))
            return IngestReport(document_id, "excluded", detail=str(e))
        except NotFoundError as e:
            self._set_status(org_id, document_id, "deleted", "introuvable dans la source")
            return IngestReport(document_id, "deleted", detail=str(e))
        except TransientError as e:  # réseau, service occupé : la tâche est reprise un peu plus tard (ADR-0120)
            self._not_read(org_id, document_id, "pending", f"nouvel essai dans un instant : {e}"[:500])
            raise
        except (ExtractionError, ConnectorError) as e:
            lost = self._not_read(org_id, document_id, "failed", str(e))
            return IngestReport(document_id, "failed" if lost else "unchanged", detail=str(e))
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)  # fichiers temporaires toujours supprimés

    def _ingest(
        self, org_id: uuid.UUID, document_id: uuid.UUID, work_dir: Path, pace: Pace | None = None
    ) -> IngestReport:
        with self.db.org(org_id) as conn:
            doc = conn.execute(
                text("""
                SELECT d.id, d.external_id, d.source_version, d.title, d.doc_class, d.access_keys, d.deny_keys,
                       lower(ltrim(d.extension, '.')) AS extension,
                       d.current_version_id, d.deleted_at, s.id AS source_id, s.space_id, s.kind::text AS kind,
                       s.config, s.secret_id
                FROM documents d JOIN sources s ON s.id = d.source_id WHERE d.id = :i"""),
                {"i": document_id},
            ).first()
            if doc is None or doc.deleted_at is not None:
                return IngestReport(document_id, "deleted")
            profile = self.profile(conn)
            # Relu sans avoir changé à la source (Ragoria lit mieux qu'avant) : il répond pendant ce temps-là.
            conn.execute(
                text("""
                UPDATE documents d SET status = 'processing', updated_at = now() WHERE d.id = :i AND NOT (
                    d.status IN ('indexed', 'indexed_with_warning') AND EXISTS (
                        SELECT 1 FROM document_versions v
                        WHERE v.id = d.current_version_id AND v.source_version = d.source_version))"""),
                {"i": document_id},
            )
            from ..sources import open_connector

            connector = open_connector(conn, org_id, doc.source_id, doc.kind, doc.config, doc.secret_id)
            ocr = self.ocr
            if ocr is not None and self.vision_for is not None and (doc.config or {}).get(HANDWRITING_KEY):
                reader = self.vision_for(conn, org_id)
                if reader is not None:
                    # Manuscrit : l'IA de vision relit les pages mal lues, à la place de RapidOCR (ADR-0074).
                    base = self.ocr.primary if isinstance(self.ocr, LocalRereadEngine) else self.ocr
                    ocr = OnlineVisionEngine(base, reader)

        from urag_connectors_base import DocumentRef

        with connector:
            fetched = connector.fetch_content(DocumentRef(doc.external_id, doc.source_version), work_dir)
        with fetched.path.open("rb") as content:  # par morceaux : un gros fichier ne remplit pas la mémoire
            digest = hashlib.file_digest(content, "sha256").digest()

        with self.db.org(org_id) as conn:
            same = conn.execute(
                text("""
                SELECT id, chunk_count, status::text AS status, ocr_engine, extractor, pipeline_version
                FROM document_versions
                WHERE id = :cur AND sha256 = :h AND embedding_profile_id = :p
                AND status IN ('indexed', 'indexed_with_warning')"""),
                {"cur": doc.current_version_id, "h": digest, "p": profile.id},
            ).first()
            answers = same is not None
            if same is not None:  # même contenu : la lecture d'avant répond jusqu'à ce qu'une meilleure soit prête
                self._still_good(conn, document_id)
                if same.pipeline_version != PIPELINE_VERSION:
                    same = None
            # Même contenu déjà indexé : rien à faire, sauf si des pages sans texte peuvent
            # maintenant être lues par un moteur OCR qui n'avait pas été utilisé.
            # (ou par l'IA de vision en ligne, activée depuis la dernière lecture : ADR-0046).
            ocr_now_possible = (
                same is not None
                and ocr is not None
                and same.status == "indexed_with_warning"
                and (
                    same.ocr_engine is None
                    or (isinstance(ocr, OnlineVisionEngine) and "+vision" not in same.ocr_engine)
                    # relecture locale ajoutée depuis la dernière lecture (ADR-0074)
                    or (isinstance(ocr, LocalRereadEngine) and "+relecture" not in same.ocr_engine)
                )
            )
            finder = self._finder()
            better_read_possible = (
                same is not None and finder is not None and _without_tables(same.extractor, same.ocr_engine)
            )
            better_read_possible = better_read_possible or (same is not None and _partly_read(same.extractor))
        if same is not None and not ocr_now_possible and not better_read_possible:
            return self._unchanged(org_id, document_id, same, pace)

        only_better = better_read_possible and not ocr_now_possible
        pages = None
        if pace is not None and ocr is not None:
            if not answers and not pace.deep and pace.others() and self._long(doc, fetched.path):
                raise Later
            pages = ScannedPages(self.db, org_id, document_id, digest, ocr.name, pace)
        try:
            extracted = extract(fetched.path, ocr, self.tika_url, finder, pages)
        except (TransientError, Paused, Gone):
            raise
        except Exception as e:
            if not only_better:
                raise
            log.warning("document %s : relecture sans succès, la lecture d'avant est gardée (%s)", document_id, e)
            read_by = FAITHFUL if _partly_read(same.extractor) else WITH_TABLES
            return self._nothing_better(org_id, document_id, same, f"{same.extractor}{read_by}", pace)
        finally:
            if isinstance(ocr, OnlineVisionEngine) and (ocr.sent or ocr.failed):
                # Pages envoyées à l'IA de vision en ligne : tracées, jamais leur contenu (ADR-0046), même si la
                # lecture s'arrête ensuite.
                from ..audit import record

                details = {"pages_lues": ocr.sent, "pages_en_echec": ocr.failed, "moteur": "IA en ligne Archivexa"}
                with self.db.org(org_id) as conn:
                    record(
                        conn,
                        org_id,
                        "ai.external_ocr",
                        target_type="document",
                        target_id=str(document_id),
                        details=details,
                    )
        if extracted.context and suspicious_reason(extracted.context):
            extracted.context = None  # contexte piégé (consignes adressées à une IA) : jamais transmis
        drafts = chunk_document(extracted, self.chunking)
        reader = (extracted.extractor, extracted.ocr_engine)
        as_before = same is not None and reader == (same.extractor, same.ocr_engine)
        if as_before or (only_better and (not drafts or self._same_passages(org_id, same.id, drafts))):
            # Ni tableau, ni texte oublié : rien à recalculer.
            return self._nothing_better(org_id, document_id, same, extracted.extractor, pace)
        if not drafts and self.ocr is not None and doc.kind != "user_upload" and doc.extension in PICTURES:
            # Logo ou photo rangé dans la GED : lu, sans texte. Ce n'est pas une panne à signaler ; une photo déposée
            # par une personne, elle, reste signalée (elle attend une réponse dessus).
            detail = "image sans texte lisible (photo, logo ou écriture à la main)"
            self._set_status(org_id, document_id, "excluded", detail)
            return IngestReport(document_id, "excluded", detail=detail)
        if not drafts:
            detail = "aucun texte extractible" + (
                " (document scanné, OCR désactivé)"
                if extracted.pages_without_text and self.ocr is None
                else " (aucun texte reconnu par l'OCR)"
                if extracted.pages_without_text
                else ""
            )
            lost = self._not_read(org_id, document_id, "failed", detail)
            return IngestReport(document_id, "failed" if lost else "unchanged", detail=detail)
        language = detect_language(extracted.text)
        texts = [d.embedding_text(doc.title, extracted.context) for d in drafts]
        # Première lecture : les mots répondent dès maintenant, le sens suit (ADR-0145). Une relecture attend d'avoir
        # les deux, puisque la lecture d'avant répond encore.
        reading = library_vectors.encode if pace is None or answers else library_vectors.ready
        vectors = reading(self.encoder, texts)
        low_ocr = any("qualité OCR insuffisante" in w for w in extracted.warnings)
        status = "indexed_with_warning" if extracted.pages_without_text or low_ocr else "indexed"
        asked = premieres_questions.to_keep(doc.title, drafts)

        # 1. Version et fragments écrits, version pas encore courante (invisible à la recherche).
        with self.db.org(org_id) as conn:
            conn.execute(
                text(
                    "DELETE FROM document_versions WHERE document_id = :d AND sha256 = :h "
                    "AND embedding_profile_id = :p AND pipeline_version = :pv AND id IS DISTINCT FROM :cur"
                ),
                {"d": document_id, "h": digest, "p": profile.id, "pv": PIPELINE_VERSION, "cur": doc.current_version_id},
            )
            version_id = conn.execute(
                text("""
                INSERT INTO document_versions (org_id, document_id, source_version, sha256, embedding_profile_id,
                    extractor, ocr_engine, ocr_min_confidence, page_count, chunk_count, language, status, warnings,
                    context, pipeline_version, questions)
                VALUES (:o, :d, :sv, :h, :p, :ex, :ocr, :ocrc, :pc, :cc, :lang, 'processing', CAST(:w AS jsonb),
                    :ctx, :pv, CAST(:q AS jsonb))
                RETURNING id"""),
                {
                    "o": org_id,
                    "d": document_id,
                    "sv": doc.source_version,
                    "h": digest,
                    "p": profile.id,
                    "ex": extracted.extractor,
                    "ocr": extracted.ocr_engine,
                    "ocrc": extracted.ocr_min_confidence,
                    "pc": extracted.page_count,
                    "cc": len(drafts),
                    "lang": language,
                    "w": json.dumps(extracted.warnings),
                    "ctx": extracted.context,
                    "pv": PIPELINE_VERSION,
                    "q": asked,
                },
            ).scalar_one()
            # Identifiants choisis ici (comme gen_random_uuid) : tous les fragments partent en un
            # seul envoi groupé au lieu d'un aller-retour par fragment.
            chunk_ids = [uuid.uuid4() for _ in drafts]
            conn.execute(
                text("""
                INSERT INTO chunks (id, org_id, document_id, version_id, ordinal, text, page_start, page_end,
                    section_path, kind, language, token_count, suspicious, suspicious_reason)
                VALUES (:id, :o, :d, :v, :n, :t, :ps, :pe, CAST(:sp AS text[]), :k, :lang, :tc,
                    CAST(:sus AS text) IS NOT NULL, CAST(:sus AS text))"""),
                [
                    {
                        "id": cid,
                        "o": org_id,
                        "d": document_id,
                        "v": version_id,
                        "n": d.ordinal,
                        "t": d.text,
                        "ps": d.page_start,
                        "pe": d.page_end,
                        "sp": list(d.section_path) or None,
                        "k": d.kind,
                        "lang": language,
                        "tc": len(d.text) // 4,
                        "sus": suspicious_reason(d.text),
                    }
                    for cid, d in zip(chunk_ids, drafts, strict=True)
                ],
            )

        # 2. Vecteurs publiés (encore filtrés par la version courante côté PostgreSQL).
        payload_base = {
            "org_id": str(org_id),
            "document_id": str(document_id),
            "version_id": str(version_id),
            "source_id": str(doc.source_id),
            "space_id": str(doc.space_id),
            "doc_class": doc.doc_class or "",
            "language": language,
            "access_keys": list(doc.access_keys or []),
            "deny_keys": list(doc.deny_keys or []),
        }
        try:
            if vectors is not None:
                self.vectors.upsert(
                    profile.collection,
                    org_id,
                    [VectorPoint(cid, vec, payload_base) for cid, vec in zip(chunk_ids, vectors, strict=True)],
                )
        except Exception as e:
            with self.db.org(org_id) as conn:
                conn.execute(
                    text("UPDATE document_versions SET status = 'failed', error = :e WHERE id = :v"),
                    {"e": str(e)[:2000], "v": version_id},
                )
            self.vectors.delete_where(profile.collection, org_id, "version_id", version_id)
            raise TransientError(f"index momentanément indisponible ({type(e).__name__})") from e

        # 3. Bascule atomique : la nouvelle version devient courante, l'ancienne est invalidée.
        with self.db.org(org_id) as conn:
            conn.execute(
                text(
                    "UPDATE document_versions SET status = CAST(:st AS index_status), indexed_at = now() WHERE id = :v"
                ),
                {"st": status, "v": version_id},
            )
            conn.execute(
                text(
                    "UPDATE document_versions SET superseded_at = now() "
                    "WHERE document_id = :d AND id <> :v AND superseded_at IS NULL"
                ),
                {"d": document_id, "v": version_id},
            )
            now = conn.execute(
                text("""UPDATE documents SET current_version_id = :v, status = CAST(:st AS index_status),
                                 status_detail = :det, sha256 = :h, updated_at = now() WHERE id = :d
                        RETURNING access_keys, deny_keys"""),
                {
                    "v": version_id,
                    "st": status,
                    "h": digest,
                    "d": document_id,
                    "det": "; ".join(extracted.warnings) or None,
                },
            ).one()
            if vectors is None:  # avec la bascule : un document lu par ses mots a toujours la suite en route
                priority = ASKED_MEANING if doc.kind == "user_upload" else DEEP
                understand_later(conn, org_id, document_id, version_id, priority)
            granted = (list(now.access_keys or []), list(now.deny_keys or []))
            if vectors is not None and granted != (payload_base["access_keys"], payload_base["deny_keys"]):
                # Droits changés par une synchronisation pendant la lecture du document.
                self.vectors.set_access_keys(profile.collection, org_id, document_id, *granted)
        if doc.current_version_id is not None:
            self.vectors.delete_where(profile.collection, org_id, "version_id", doc.current_version_id)
        return IngestReport(document_id, status, len(drafts))

    @staticmethod
    def _long(doc: Any, path: Path) -> bool:
        """Document long à reconnaître, et qu'il ne coûte rien de rouvrir : un fichier de l'ordinateur. Celui d'un
        service en ligne serait téléchargé deux fois."""
        if doc.kind != "local_files" or doc.extension not in ("pdf", *PICTURES):
            return False
        return doc.extension in PICTURES or scanned_pages(path) >= LONG_SCAN

    # -------------------------------------------------------------- remise en état de l'index (ADR-0095)

    def index_gaps(self, org_id: uuid.UUID) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
        """Compare la base et l'index : arrêt brutal, disque abîmé, base remise depuis une sauvegarde.

        Renvoie les documents lus dont des passages manquent à l'index, et les versions que l'index garde alors
        que la base ne les connaît plus. Le texte est toujours en base : rien n'est à relire, tout se reconstruit."""
        with self.db.org(org_id) as conn:
            profile = self.profile(conn)
        self.vectors.ensure_collection(profile.collection, self.encoder.dimension)
        # L'index d'abord, la base ensuite : une version indexée entre les deux est déjà en base (elle y est
        # écrite avant ses vecteurs), elle n'est donc jamais prise pour un reste.
        present = self.vectors.version_counts(profile.collection, org_id)
        with self.db.org(org_id) as conn:
            rows = conn.execute(
                text(
                    """SELECT d.id, v.id AS version_id, count(c.id) AS n
                        FROM documents d JOIN document_versions v ON v.id = d.current_version_id
                        JOIN chunks c ON c.version_id = v.id
                        WHERE d.deleted_at IS NULL AND v.embedding_profile_id = :p
                          AND d.status IN ('indexed', 'indexed_with_warning')
                          AND NOT """
                    + meaning_coming("v.id")
                    + """
                        GROUP BY d.id, v.id"""
                ),
                {"p": profile.id},
            ).all()
            known = {str(v) for v in conn.execute(text("SELECT id FROM document_versions")).scalars()}
        lost = [r.id for r in rows if present.get(str(r.version_id), 0) < r.n]
        return lost, [uuid.UUID(v) for v in present if v not in known]

    def restore_vectors(
        self,
        org_id: uuid.UUID,
        document_id: uuid.UUID,
        version_id: uuid.UUID | None = None,
        pace: Pace | None = None,
    ) -> int:
        """Calcule les vecteurs qui manquent à un document, à partir de ses passages en base : même version, mêmes
        passages, mêmes droits. Par tranches, gardées une à une : un arrêt ne fait perdre que la dernière.
        ``version_id`` : rien à faire si le document en a changé depuis. Renvoie le nombre de passages remis."""
        with self.db.org(org_id) as conn:
            profile = self.profile(conn)
            doc = conn.execute(
                text("""SELECT d.title, d.source_id, d.doc_class, s.space_id, v.id AS version_id, v.context, v.language
                        FROM documents d JOIN document_versions v ON v.id = d.current_version_id
                        JOIN sources s ON s.id = d.source_id
                        WHERE d.id = :d AND d.deleted_at IS NULL AND v.embedding_profile_id = :p
                          AND v.id = coalesce(CAST(:v AS uuid), v.id)"""),
                {"d": document_id, "p": profile.id, "v": version_id},
            ).first()
            if doc is None:
                return 0
            chunks = conn.execute(
                text("SELECT id, ordinal, text, kind, section_path FROM chunks WHERE version_id = :v ORDER BY ordinal"),
                {"v": doc.version_id},
            ).all()
        there = self.vectors.version_points(profile.collection, org_id, doc.version_id)
        missing = [c for c in chunks if c.id not in there]
        payload = {
            "org_id": str(org_id),
            "document_id": str(document_id),
            "version_id": str(doc.version_id),
            "source_id": str(doc.source_id),
            "space_id": str(doc.space_id),
            "doc_class": doc.doc_class or "",
            "language": doc.language,
        }
        written: list[dict[str, list[str]]] = []  # droits écrits avec chaque tranche
        for start in range(0, len(missing), SLICE):
            part = missing[start : start + SLICE]
            drafts = [ChunkDraft(c.ordinal, c.text, c.kind, tuple(c.section_path or ()), None, None) for c in part]
            vectors = library_vectors.encode(self.encoder, [d.embedding_text(doc.title, doc.context) for d in drafts])
            rights = self._rights(org_id, document_id, doc.version_id)
            if rights is None:  # retiré ou remplacé pendant le calcul
                break
            written.append(rights)
            points = [VectorPoint(c.id, v, {**payload, **rights}) for c, v in zip(part, vectors, strict=True)]
            self.vectors.upsert(profile.collection, org_id, points)
            if pace is not None:
                pace.step((len(there) + start + len(part)) / len(chunks), True)
        now = self._rights(org_id, document_id, doc.version_id, settled=True)
        if now is None:
            self.vectors.delete_where(profile.collection, org_id, "version_id", doc.version_id)
            return 0
        if there or any(rights != now for rights in written):  # droits changés en cours de route, ou pendant un arrêt
            self.vectors.set_access_keys(profile.collection, org_id, document_id, now["access_keys"], now["deny_keys"])
        return len(missing)

    def _rights(
        self, org_id: uuid.UUID, document_id: uuid.UUID, version_id: uuid.UUID, settled: bool = False
    ) -> dict[str, list[str]] | None:
        """Droits du document à cet instant ; ``None`` s'il a été retiré, ou si cette version n'est plus la sienne.
        ``settled`` : attend la fin d'un changement de droits commencé ailleurs et pas encore enregistré."""
        with self.db.org(org_id) as conn:
            row = conn.execute(
                text(f"""SELECT access_keys, deny_keys FROM documents
                         WHERE id = :d AND deleted_at IS NULL AND current_version_id = :v
                         {"FOR SHARE" if settled else ""}"""),  # noqa: S608 - aucun texte extérieur
                {"d": document_id, "v": version_id},
            ).first()
        return row and {"access_keys": list(row.access_keys or []), "deny_keys": list(row.deny_keys or [])}

    def repair(self, org_id: uuid.UUID) -> dict[str, int]:
        """Met en file ce qui manque : passages absents de l'index, documents dont la lecture a échoué.
        Retire aussi de l'index les restes de documents que la base ne connaît plus."""
        lost, strays = self.index_gaps(org_id)
        with self.db.org(org_id) as conn:
            collection = self.profile(conn).collection
            for version_id in strays:
                self.vectors.delete_where(collection, org_id, "version_id", version_id)
            failed = conn.execute(
                text("SELECT id FROM documents WHERE status = 'failed' AND deleted_at IS NULL LIMIT 5000")
            ).scalars().all()  # fmt: skip
            for document_id in lost:
                enqueue(
                    conn, org_id, "restore_vectors", {"document_id": str(document_id)},
                    dedup_key=f"restore:{document_id}", priority=20,
                )  # fmt: skip
            for document_id in failed:
                enqueue(
                    conn, org_id, "ingest_document", {"document_id": str(document_id)},
                    dedup_key=f"ingest:{document_id}", priority=60,
                )  # fmt: skip
        return {"restored": len(lost), "retried": len(failed), "removed": len(strays)}
