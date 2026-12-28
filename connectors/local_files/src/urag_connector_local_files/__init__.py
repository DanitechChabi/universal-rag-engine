# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur de fichiers locaux (docs/CONNECTORS.md §3).

Configuration (non secrète) :
    roots              liste de dossiers (locaux, partages réseau, montages)
    include_extensions extensions acceptées (défaut : formats prioritaires)
    exclude_globs      motifs de chemins relatifs à exclure (ex. "archives/**")
    only_names         seuls noms de fichiers acceptés (bibliothèque publique, ADR-0106)
    max_size_bytes     taille maximale (défaut 200 Mo)

Dossiers autorisés : fixés par l'installation dans la variable d'environnement
``URAG_LOCAL_FILES_ALLOWED_ROOTS`` (dossiers séparés par « : », « ; » sous Windows), jamais
par la configuration de la source. Une racine hors de ces dossiers est refusée ; sans la
variable, aucune source locale n'est acceptée (fermé par défaut). Sans cette règle, un
administrateur documentaire pourrait faire indexer n'importe quel fichier lisible par le
service (clé maîtresse, configuration, dossiers d'une autre organisation).

Pas de droits propres : chaque document reçoit l'entrée « space ». Le cœur la
traduit en clé ``sp:<espace>`` seulement si la source est configurée pour hériter
de l'espace ; sinon le document n'est visible par personne (fermé par défaut).
"""

from __future__ import annotations

import fnmatch
import mimetypes
import os
import shutil
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

from urag_connectors_base import (
    AccessDeniedError,
    AccessEntry,
    AwayError,
    BaseConnector,
    Capabilities,
    ChangeBatch,
    ConnectionReport,
    DocumentAccess,
    DocumentRef,
    FetchedFile,
    NotFoundError,
    SourceDocument,
    UnsupportedError,
)
from urag_connectors_base.bibliotheque import library_dir

DEFAULT_EXTENSIONS = (
    ".pdf",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".pptx",
    ".ppt",
    ".txt",
    ".csv",
    ".rtf",
    ".html",
    ".htm",
    ".png",
    ".jpg",
    ".jpeg",
    ".tif",
    ".tiff",
    ".odt",
    ".ods",
    ".odp",
    ".eml",
    ".md",
)
ALLOWED_ROOTS_ENV = "URAG_LOCAL_FILES_ALLOWED_ROOTS"


def allowed_roots() -> list[Path]:
    raw = os.environ.get(ALLOWED_ROOTS_ENV, "")
    return [Path(r).expanduser().resolve() for r in raw.split(os.pathsep) if r.strip()]


EXCLUDED_ENV = "URAG_LOCAL_FILES_EXCLUDED"


def excluded_folders() -> set[Path]:
    """Dossiers jamais lus, même à l'intérieur d'un dossier autorisé (ADR-0095) : sur un ordinateur personnel,
    ceux de Windows, des logiciels et de Ragoria lui-même."""
    raw = os.environ.get(EXCLUDED_ENV, "")
    return {Path(r).expanduser().resolve() for r in raw.split(os.pathsep) if r.strip()}


# Fichier OneDrive ou iCloud « en ligne seulement » : le lire le téléchargerait (documentation Microsoft,
# FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS). Lire un dossier entier viderait un forfait internet.
RECALL_ON_DATA_ACCESS = 0x400000


def online_only(st: os.stat_result) -> bool:
    return bool(getattr(st, "st_file_attributes", 0) & RECALL_ON_DATA_ACCESS)


IGNORED_NAMES = {"thumbs.db", "desktop.ini", ".ds_store"}
IGNORED_PREFIXES = ("~$", ".~lock.", "._")
IGNORED_SUFFIXES = (".tmp", ".temp", ".swp", ".part", ".crdownload")
IGNORED_DIRS = {"$recycle.bin", "system volume information", "__pycache__", ".git"}
SEPARATOR = "|"


def is_ignored_name(name: str) -> bool:
    low = name.lower()
    return (
        low in IGNORED_NAMES
        or low.startswith(".")
        or any(low.startswith(p) for p in IGNORED_PREFIXES)
        or any(low.endswith(s) for s in IGNORED_SUFFIXES)
    )


class LocalFilesConnector(BaseConnector):
    kind: ClassVar[str] = "local_files"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=False, access=True, browse=True)
    only_names: frozenset[str] = frozenset()  # vide : tous les noms (cas des dépôts personnels)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        roots = config.get("roots") or []
        if not roots:
            raise UnsupportedError("au moins un dossier racine est requis")
        self.roots = [Path(r).expanduser().resolve() for r in roots]
        self.only_names = frozenset(config.get("only_names") or ())
        library = library_dir()
        # La bibliothèque n'est ouverte qu'avec la liste de ses fichiers : un autre document rangé là par erreur
        # ne serait jamais lu.
        public = [r for r in self.roots if r == library and self.only_names]
        permitted = allowed_roots() + public
        depots = uploads_dir()
        self.never = excluded_folders()
        aside = depots is not None and any(depots.is_relative_to(e) for e in self.never)  # jamais parcouru
        outside = [
            str(r)
            for r in self.roots
            if not any(r.is_relative_to(a) for a in permitted)
            # Le dossier de dépôt « Mes documents » n'est jamais indexable par une source ordinaire
            # (ADR-0038), même si un dossier autorisé le contient.
            or (depots is not None and (r.is_relative_to(depots) or (depots.is_relative_to(r) and not aside)))
        ]
        if outside:
            raise AccessDeniedError(
                f"dossier non autorisé par l'installation : {', '.join(outside)} "
                f"(dossiers autorisés : {', '.join(map(str, permitted)) or 'aucun'} ; {ALLOWED_ROOTS_ENV})"
            )
        system = [str(r) for r in self.roots if r not in public and any(r.is_relative_to(e) for e in self.never)]
        if system:
            raise AccessDeniedError(f"dossier du système ou d'un logiciel, jamais lu : {', '.join(system)}")
        self.extensions = tuple(e.lower() for e in config.get("include_extensions") or DEFAULT_EXTENSIONS)
        self.exclude_globs = tuple(config.get("exclude_globs") or ())
        self.max_size = int(config.get("max_size_bytes") or 200 * 1024 * 1024)

    # ------------------------------------------------------------ identité

    def _external_id(self, root: Path, path: Path) -> str:
        return f"{root.as_posix()}{SEPARATOR}{path.relative_to(root).as_posix()}"

    def _resolve(self, external_id: str) -> Path:
        root_str, _, rel = external_id.partition(SEPARATOR)
        root = Path(root_str)
        if root not in self.roots:
            raise NotFoundError(f"racine inconnue : {root_str}")
        path = (root / rel).resolve()
        if not path.is_relative_to(root):  # jamais en dehors de la racine
            raise AccessDeniedError("chemin hors de la racine")
        return path

    # ------------------------------------------------------------ opérations

    def test_connection(self) -> ConnectionReport:
        missing = [str(r) for r in self.roots if not r.is_dir()]
        unreadable = [str(r) for r in self.roots if r.is_dir() and not os.access(r, os.R_OK | os.X_OK)]
        if missing or unreadable:
            return ConnectionReport(
                False, "dossier introuvable ou illisible", {"missing": missing, "unreadable": unreadable}
            )
        return ConnectionReport(True, f"{len(self.roots)} dossier(s) accessible(s)")

    def _excluded(self, rel: str) -> bool:
        return any(fnmatch.fnmatch(rel, g) for g in self.exclude_globs)

    def _present(self, root: Path) -> None:
        """Clé USB retirée, partage éteint, dossier déplacé : une liste vide ferait oublier tous ses documents."""
        try:
            with os.scandir(root):
                return
        except PermissionError:
            raise AwayError(f"Ragoria n'a plus le droit d'ouvrir « {root} ».") from None
        except OSError:
            raise AwayError(
                f"« {root} » est introuvable : disque débranché, partage éteint ou dossier déplacé."
            ) from None

    def _walk(self) -> Iterator[tuple[Path, Path]]:
        def interrupted(error: OSError) -> None:
            if not isinstance(error, (PermissionError, FileNotFoundError, NotADirectoryError)):
                raise AwayError(f"La lecture du dossier s'est interrompue : {error.strerror or error}") from None

        for root in self.roots:
            self._present(root)
            for dirpath, dirnames, filenames in os.walk(root, followlinks=False, onerror=interrupted):
                current = Path(dirpath)
                dirnames[:] = sorted(
                    d
                    for d in dirnames
                    if d.lower() not in IGNORED_DIRS
                    and not d.startswith(".")
                    and (current / d) not in self.never
                    and not self._excluded((current / d).relative_to(root).as_posix() + "/")
                )
                for name in sorted(filenames):
                    path = current / name
                    if is_ignored_name(name) or path.is_symlink():
                        continue
                    if path.suffix.lower() not in self.extensions:
                        continue
                    if self.only_names and name not in self.only_names:
                        continue
                    if self._excluded(path.relative_to(root).as_posix()):
                        continue
                    yield root, path
            self._present(root)  # disparu pendant la lecture : la liste serait incomplète

    def list_documents(self) -> Iterator[SourceDocument]:
        for root, path in self._walk():
            try:
                st = path.stat()
            except (PermissionError, FileNotFoundError):
                continue
            except OSError as e:
                raise AwayError(f"La lecture du dossier s'est interrompue : {e.strerror or e}") from None
            if st.st_size > self.max_size or st.st_size == 0:
                continue
            modified = datetime.fromtimestamp(st.st_mtime, tz=UTC)
            ext = path.suffix.lower()
            yield SourceDocument(
                ref=DocumentRef(self._external_id(root, path), version=f"{st.st_size}:{st.st_mtime_ns}"),
                title=path.stem,
                filename=path.name,
                extension=ext.lstrip("."),
                mime_type=mimetypes.guess_type(path.name)[0],
                size_bytes=st.st_size,
                modified_at=modified,
                location=path.relative_to(root).parent.as_posix(),
                deferred=online_only(st),
            )

    def list_changes(self, cursor) -> ChangeBatch:
        raise UnsupportedError("synchronisation par comparaison complète (pas de curseur)")

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        path = self._resolve(ref.external_id)
        if not path.is_file():
            raise NotFoundError(ref.external_id)
        if not os.access(path, os.R_OK):
            raise AccessDeniedError(ref.external_id)
        if online_only(path.stat()):
            raise UnsupportedError(
                "ce fichier est resté dans le cloud : dans l'Explorateur, clic droit puis « Toujours conserver sur "
                "cet appareil ». Ragoria ne le télécharge pas à votre place."
            )
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"content{path.suffix.lower()}"
        shutil.copyfile(path, dest)
        return FetchedFile(dest, mimetypes.guess_type(path.name)[0], dest.stat().st_size)

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        return [DocumentAccess(ref=r, entries=(AccessEntry("space"),), complete=True) for r in refs]

    # ------------------------------------------------------------ renommage (ADR-0040)

    def current_version(self, external_id: str) -> str | None:
        """Version du fichier telle que la synchronisation la calcule ; ``None`` s'il a disparu."""
        try:
            st = self._resolve(external_id).stat()
        except (OSError, NotFoundError):
            return None
        return f"{st.st_size}:{st.st_mtime_ns}"

    def sibling_names(self, external_id: str) -> list[str]:
        """Noms déjà pris dans le dossier du fichier (pour ne jamais proposer un doublon)."""
        try:
            return [p.name for p in self._resolve(external_id).parent.iterdir()]
        except (OSError, NotFoundError):
            return []

    def rename(self, external_id: str, new_name: str) -> str:
        """Renomme le fichier **dans son dossier**, sans jamais écraser un autre fichier ; renvoie
        le nouvel identifiant. Le contenu et la date de modification sont inchangés : la
        synchronisation suivante reconnaît le document sans le réindexer."""
        path = self._resolve(external_id)
        if not path.is_file() or path.is_symlink():
            raise NotFoundError(external_id)
        if not new_name or new_name in (".", "..") or Path(new_name).name != new_name or "\\" in new_name:
            raise AccessDeniedError("nom de fichier invalide")
        root = Path(external_id.partition(SEPARATOR)[0])
        target = path.with_name(new_name)
        if not target.parent.resolve().is_relative_to(root):
            raise AccessDeniedError("chemin hors de la racine")
        if target.exists() and not os.path.samefile(path, target):
            raise FileExistsError(new_name)
        _rename_no_replace(path, target)
        return self._external_id(root, target)


def _rename_no_replace(path: Path, target: Path) -> None:
    """Renommage qui échoue plutôt que d'écraser : lien puis suppression (POSIX, atomique), et
    ``os.rename`` sous Windows (qui refuse déjà d'écraser) ou pour un simple changement de casse."""
    if os.name == "nt" or (target.exists() and os.path.samefile(path, target)):
        os.rename(path, target)
        return
    try:
        os.link(path, target)  # FileExistsError si un fichier est apparu entre-temps
    except FileExistsError:
        raise
    except OSError:  # système de fichiers sans liens (certains partages) : contrôle puis renommage
        if target.exists():
            raise FileExistsError(target.name) from None
        os.rename(path, target)
        return
    os.unlink(path)


__all__ = ["LocalFilesConnector", "is_ignored_name"]


# ------------------------------------------------------------------ « Mes documents » (ADR-0038)

UPLOADS_DIR_ENV = "URAG_UPLOADS_DIR"
# Photo d'un papier comprise (ADR-0090) : elle est lue par la reconnaissance de texte.
UPLOAD_EXTENSIONS = (
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".docx",
    ".xlsx",
    ".pptx",
    ".odt",
    ".ods",
    ".odp",
    ".txt",
    ".md",
    ".csv",
    ".eml",
)


def uploads_dir() -> Path | None:
    """Dossier de dépôt de l'installation, ou None : la fonction « Mes documents » n'existe pas."""
    raw = os.environ.get(UPLOADS_DIR_ENV, "").strip()
    return Path(raw).expanduser().resolve() if raw else None


def user_upload_root(org_id: str, user_id: str) -> Path:
    """Dossier d'une personne : <dépôt>/<organisation>/<utilisateur>, identifiants UUID seulement."""
    import uuid

    base = uploads_dir()
    if base is None:
        raise UnsupportedError(f"dépôt de documents non configuré ({UPLOADS_DIR_ENV})")
    try:
        org, user = str(uuid.UUID(str(org_id))), str(uuid.UUID(str(user_id)))
    except ValueError:
        raise UnsupportedError("identifiants du dépôt invalides") from None
    return base / org / user


class UserUploadConnector(LocalFilesConnector):
    """Dépôt personnel : la racine est imposée par l'installation et le propriétaire, jamais par
    une liste de dossiers de la configuration (ADR-0038). Le dossier peut ne pas encore exister."""

    kind: ClassVar[str] = "user_upload"

    def __init__(self, config, secrets=None) -> None:
        root = user_upload_root(config.get("org_id", ""), config.get("owner_user_id", ""))
        BaseConnector.__init__(self, config, secrets)
        self.roots = [root]
        self.extensions = UPLOAD_EXTENSIONS
        self.exclude_globs = ()
        self.max_size = 50 * 1024 * 1024

    def test_connection(self) -> ConnectionReport:
        return ConnectionReport(True, "dépôt personnel")
