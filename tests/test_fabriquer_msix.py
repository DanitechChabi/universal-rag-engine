"""Paquet du Microsoft Store (ADR-0118) : identité, version et manifeste, sans Windows."""

from __future__ import annotations

import importlib.util
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("fabriquer_msix", Path(__file__).parents[1] / "tools/fabriquer_msix.py")
msix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(msix)
ESSAI, assembler, identite, manifeste, version_store = (
    msix.ESSAI,
    msix.assembler,
    msix.identite,
    msix.manifeste,
    msix.version_store,
)

VRAIE = {
    "MSSTORE_IDENTITY_NAME": "12345Archivexa.Ragoria",
    "MSSTORE_PUBLISHER": "CN=ABCD-1234",
    "MSSTORE_PUBLISHER_DISPLAY_NAME": "Archivexa & Cie",
}
NS = {"f": "http://schemas.microsoft.com/appx/manifest/foundation/windows10"}


def test_version_jamais_nulle_et_toujours_croissante():
    suite = [version_store(v) for v in ("0.4.0", "0.4.1", "0.10.0", "1.0.0")]
    assert suite[0] == "1.4.0.0"
    nombres = [[int(n) for n in v.split(".")] for v in suite]
    assert nombres == sorted(nombres) and all(n[0] > 0 and n[3] == 0 for n in nombres)
    for refus in ("0.4", "0.4.0-beta", "0.70000.0"):
        with pytest.raises(ValueError):
            version_store(refus)


def test_identite_complete_ou_refusee():
    assert identite({}) == (ESSAI, True)
    valeurs, essai = identite(VRAIE)
    assert not essai and valeurs["TITRE"] == "Ragoria"
    with pytest.raises(ValueError, match="MSSTORE_PUBLISHER_DISPLAY_NAME"):
        identite({**VRAIE, "MSSTORE_PUBLISHER_DISPLAY_NAME": ""})
    with pytest.raises(ValueError, match="CN="):
        identite({**VRAIE, "MSSTORE_PUBLISHER": "Archivexa"})


def test_manifeste_bien_forme():
    racine = ET.fromstring(manifeste({**identite(VRAIE)[0], "VERSION": "1.4.0.0"}))  # noqa: S314 - notre fichier
    ident = racine.find("f:Identity", NS)
    assert ident.attrib["Name"] == "12345Archivexa.Ragoria" and ident.attrib["Version"] == "1.4.0.0"
    assert racine.find("f:Properties/f:PublisherDisplayName", NS).text == "Archivexa & Cie"
    with pytest.raises(ValueError, match="VERSION"):
        manifeste(identite(VRAIE)[0])


def test_memes_formats_que_le_connecteur():
    from urag_connector_local_files import DEFAULT_EXTENSIONS

    texte = manifeste({**ESSAI, "VERSION": "1.0.0.0"})
    assert re.findall(r"<uap:FileType>(\.\w+)<", texte) == list(DEFAULT_EXTENSIONS)


def test_contenu_du_paquet(tmp_path: Path):
    exe, res = tmp_path / "app.exe", tmp_path / "res"
    exe.write_bytes(b"MZ")
    (res / "python/__pycache__").mkdir(parents=True)
    (res / "python/python.exe").write_bytes(b"MZ")
    assembler(exe, res, tmp_path / "s", {**ESSAI, "VERSION": "1.0.0.0"})
    assert (tmp_path / "s/ragoria.exe").is_file() and (tmp_path / "s/backend/python/python.exe").is_file()
    assert not (tmp_path / "s/backend/python/__pycache__").exists()
    for image in re.findall(r"images\\(\w+\.png)", (tmp_path / "s/AppxManifest.xml").read_text(encoding="utf-8")):
        assert (tmp_path / "s/images" / image).is_file()
