# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Une raison d'échec devient un code (ADR-0136) ; l'appareil d'une session se lit dans ce que dit le navigateur."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest
from urag_core import assistance, extraction
from urag_core.extraction import ExtractionError, extract
from urag_core.jobs import INTERRUPTED
from urag_core.memoire import free_memory, total_memory
from urag_core.motifs import _REASONS, reason


@pytest.mark.parametrize(
    ("said", "code"),
    [
        ("PDF illisible : Failed to load document (PDFium: Incorrect password error).", "mot_de_passe"),
        ("fichier Office protégé par un mot de passe, ou ancien format renommé", "mot_de_passe"),
        ("document LibreOffice illisible (abîmé ou protégé par un mot de passe) : x", "abime_ou_protege"),
        ("document refusé par Tika (chiffré ou corrompu)", "abime_ou_protege"),
        ("PDF illisible : Failed to load document (PDFium: Data format error).", "abime"),
        ("DOCX illisible : File is not a zip file", "abime"),
        ("aucun texte extractible (aucun texte reconnu par l'OCR)", "sans_texte"),
        ("aucun texte extractible (document scanné, OCR désactivé)", "ocr_absent"),
        (INTERRUPTED, "interrompue"),
        ("authentification refusée : 535", "acces_refuse"),
        ("service Tika injoignable : [Errno 111] Connection refused", "injoignable"),
        ("ConnectTimeout: _ssl.c:983: The handshake operation timed out", "injoignable"),
        ("Quota du jour atteint (100 questions). L'IA en ligne revient demain.", "quota"),
        ("L'essai de l'IA en ligne est terminé. Pour la garder, activez une licence.", "essai_termine"),
        ("La licence est arrivée à sa date de fin. L'IA en ligne reprend dès son renouvellement.", "licence_finie"),
        ("archive trop volumineuse une fois décompressée (900 Mo)", "trop_gros"),
        ("OSError: [Errno 28] No space left on device", "disque_plein"),
        ("/home/koffi/Contrat Agbodjan.pdf", "autre"),
        (None, "autre"),
    ],
)
def test_chaque_phrase_a_son_code(said, code):
    assert reason(said) == code


def test_les_phrases_du_programme_ont_toutes_un_code():
    """Une nouvelle raison d'échec de lecture sans code rendrait l'équipe aveugle : ce test le dit tout de suite."""
    source = Path(extraction.__file__).read_text("utf-8")
    phrases = re.findall(r'raise ExtractionError\(f?"([^"]+)"', source)
    assert len(phrases) >= 8
    assert [p for p in phrases if reason(p) == "autre"] == []


def test_un_code_est_toujours_recevable_par_la_passerelle():
    attendu = re.compile(r"^[a-z][a-z0-9_]{1,30}(?:\.[a-z0-9_]{1,40}){0,3}$")  # api/_lib/postes.js
    for code, _ in _REASONS:
        assert attendu.match(f"lecture.{code}"), code


def test_fichier_office_protege(tmp_path):
    protege = tmp_path / "salaires.xlsx"
    protege.write_bytes(extraction.OLE + b"\0" * 600)
    with pytest.raises(ExtractionError, match="protégé par un mot de passe"):
        extract(protege)
    abime = tmp_path / "abime.docx"
    abime.write_bytes(b"PK\x03\x04 coupe")
    with pytest.raises(ExtractionError, match="illisible"):
        extract(abime)
    bon = io.BytesIO()
    with zipfile.ZipFile(bon, "w") as z:
        z.writestr("x", "y")
    (tmp_path / "vide.docx").write_bytes(bon.getvalue())
    with pytest.raises(ExtractionError, match="DOCX illisible"):
        extract(tmp_path / "vide.docx")


AGENTS = {
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 "
    "Edg/131.0.0.0": ("ordinateur", "Windows, Edge"),
    "Mozilla/5.0 (Linux; Android 14; SM-A145F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile "
    "Safari/537.36": ("telephone", "Android 14, Chrome"),
    "Mozilla/5.0 (Linux; Android 15; Pixel 8; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0 "
    "Mobile Safari/537.36 RagoriaAndroid/0.9.1": ("telephone", "Android 15, Ragoria 0.9.1"),
    "Mozilla/5.0 (Linux; Android 13; SM-T500) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36": (
        "tablette",
        "Android 13, Chrome",
    ),
    "Mozilla/5.0 (Android 13; Mobile; rv:133.0) Gecko/133.0 Firefox/133.0": ("telephone", "Android 13, Firefox"),
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 "
    "Mobile/15E148 Safari/604.1": ("telephone", "iPhone, Safari"),
    "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1": (
        "tablette",
        "iPad, Safari",
    ),
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15": (
        "ordinateur",
        "macOS, Safari",
    ),
    "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0": ("ordinateur", "Linux, Firefox"),
    "testclient": ("ordinateur", ""),
    "": ("ordinateur", ""),
}


@pytest.mark.parametrize("agent", AGENTS)
def test_l_appareil_d_une_session(agent):
    assert assistance.device(agent) == AGENTS[agent]


def test_un_navigateur_bavard_ne_dit_rien_de_plus():
    kind, system = assistance.device("Mozilla/5.0 (Windows NT 10.0; Koffi Agbodjan, poste 12) Chrome/130 " + "x" * 300)
    assert (kind, system) == ("ordinateur", "Windows, Chrome")


def test_l_ordinateur_se_decrit(tmp_path):
    assert assistance.system_name()
    assert 0 < (free_memory() or 1) <= total_memory()
    assert assistance.free_disk(tmp_path / "pas" / "encore" / "là") > 0
