# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Paquet du Microsoft Store (ADR-0118) : identité, version et manifeste, sans Windows."""

from __future__ import annotations

import hashlib
import importlib.util
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("fabriquer_msix", Path(__file__).parents[1] / "tools/fabriquer_msix.py")
msix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(msix)
assembler, identite, manifeste, version_store = msix.assembler, msix.identite, msix.manifeste, msix.version_store

NS = {"f": "http://schemas.microsoft.com/appx/manifest/foundation/windows10"}


def test_version_jamais_nulle_et_toujours_croissante():
    suite = [version_store(v) for v in ("0.4.0", "0.4.1", "0.10.0", "1.0.0")]
    assert suite[0] == "1.4.0.0"
    nombres = [[int(n) for n in v.split(".")] for v in suite]
    assert nombres == sorted(nombres) and all(n[0] > 0 and n[3] == 0 for n in nombres)
    for refus in ("0.4", "0.4.0-beta", "0.70000.0"):
        with pytest.raises(ValueError):
            version_store(refus)


def test_identite_de_partner_center():
    """Le nom de famille affiché par Partner Center se calcule à partir de l'éditeur : une lettre fausse se voit ici."""
    ident = identite()
    empreinte = hashlib.sha256(ident["EDITEUR"].encode("utf-16-le")).digest()[:8]
    bits = "".join(f"{o:08b}" for o in empreinte) + "0"
    suffixe = "".join("0123456789abcdefghjkmnpqrstvwxyz"[int(bits[i : i + 5], 2)] for i in range(0, 65, 5))
    assert f"{ident['NOM']}_{suffixe}" == "Archivexa.Ragoria_815srw57vmw3w"


def test_manifeste_bien_forme():
    racine = ET.fromstring(manifeste({**identite(), "EDITEUR_AFFICHE": "A & Cie", "VERSION": "1.4.0.0"}))  # noqa: S314 - notre fichier
    ident = racine.find("f:Identity", NS)
    assert ident.attrib["Name"] == "Archivexa.Ragoria" and ident.attrib["Version"] == "1.4.0.0"
    assert racine.find("f:Properties/f:PublisherDisplayName", NS).text == "A & Cie"
    with pytest.raises(ValueError, match="VERSION"):
        manifeste(identite())


def test_memes_formats_que_le_connecteur():
    from urag_connector_local_files import DEFAULT_EXTENSIONS

    texte = manifeste({**identite(), "VERSION": "1.0.0.0"})
    assert re.findall(r"<uap:FileType>(\.\w+)<", texte) == list(DEFAULT_EXTENSIONS)


def test_contenu_du_paquet(tmp_path: Path):
    exe, res = tmp_path / "app.exe", tmp_path / "res"
    exe.write_bytes(b"MZ")
    (res / "python/__pycache__").mkdir(parents=True)
    (res / "python/python.exe").write_bytes(b"MZ")
    modeles = res / "python/docx/templates"
    (modeles / "default-docx-template").mkdir(parents=True)
    (modeles / "default-docx-template/[Content_Types].xml").write_text("<x/>")
    (modeles / "default.docx").write_bytes(b"PK")
    assembler(exe, res, tmp_path / "s", {**identite(), "VERSION": "1.0.0.0"})
    assert (tmp_path / "s/ragoria.exe").is_file() and (tmp_path / "s/backend/python/python.exe").is_file()
    assert not (tmp_path / "s/backend/python/__pycache__").exists()
    assert not list((tmp_path / "s").rglob("*Content_Types*"))  # nom réservé dans un paquet
    assert (tmp_path / "s/backend/python/docx/templates/default.docx").is_file()
    for image in re.findall(r"images\\(\w+\.png)", (tmp_path / "s/AppxManifest.xml").read_text(encoding="utf-8")):
        assert (tmp_path / "s/images" / image).is_file()
