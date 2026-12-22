"""Export d'une discussion WhatsApp (ADR-0093) : formats de téléphone, fichiers joints, archives piégées."""

from __future__ import annotations

import zipfile
from datetime import datetime

import pytest
from urag_core.chunking import chunk_document
from urag_core.extraction import extract
from urag_core.whatsapp import looks_like_chat, parse, read_export

ANDROID = """03/03/2026, 10:12 - Les messages et les appels sont chiffrés de bout en bout.
03/03/2026, 10:12 - Marie Dossou: Bonjour, le devis est à 85 000 FCFA
03/03/2026, 10:15 - Ama: Pouvez-vous faire 80 000 ?
Je paie comptant.
03/03/2026, 10:20 - Marie Dossou: <Médias omis>
04/03/2026, 08:01 - Marie Dossou: D'accord pour 80 000, livraison le 12 mars
"""
IPHONE = (
    "\u200e[03/03/2026, 10:12:45] Équipe chantier: \u200eMessages chiffrés de bout en bout.\n"
    "[03/03/2026, 10:13:02] Koffi A.: On commence lundi\n"
    "\u200e[15/03/2026, 18:40:00] +229 97 00 00 00: \u200e<pièce jointe : 00000042-Devis final.pdf>\n"
    "[15/03/2026, 18:41:00] Koffi A.: Reçu\n"
)


def test_android_messages_sur_plusieurs_lignes():
    m = parse(ANDROID)
    assert [x.author for x in m] == [None, "Marie Dossou", "Ama", "Marie Dossou", "Marie Dossou"]
    assert m[2].text == "Pouvez-vous faire 80 000 ?\nJe paie comptant."
    assert m[4].at == datetime(2026, 3, 4, 8, 1)


@pytest.mark.parametrize(
    ("line", "at"),
    [
        ("3/14/26, 9:05 PM - Bob: hi", datetime(2026, 3, 14, 21, 5)),
        ("3/14/26, 12:05\u202fAM - Bob: hi", datetime(2026, 3, 14, 0, 5)),
        ("14.03.26, 21:05 - Bob: hi", datetime(2026, 3, 14, 21, 5)),
        ("[2026-03-14, 21:05:07] Bob: hi", datetime(2026, 3, 14, 21, 5, 7)),
        ("14/03/2026 à 21:05 - Bob: hi", datetime(2026, 3, 14, 21, 5)),
        ("14/03/2026, 9:05 p.m. - Bob: hi", datetime(2026, 3, 14, 21, 5)),
    ],
)
def test_dates_de_tous_les_telephones(line, at):
    (m,) = parse(line)
    assert (m.at, m.author, m.text) == (at, "Bob", "hi")


def test_ordre_jour_mois_deduit_de_la_progression():
    us = "\n".join(f"{d}, 10:00 - Bob: x" for d in ("1/2/26", "1/5/26", "2/1/26", "2/3/26"))
    assert [m.at.month for m in parse(us)] == [1, 1, 2, 2]
    fr = "\n".join(f"{d}, 10:00 - Bob: x" for d in ("1/2/26", "5/2/26", "2/3/26"))
    assert [(m.at.day, m.at.month) for m in parse(fr)] == [(1, 2), (5, 2), (2, 3)]


def test_document_lisible_et_date_dans_chaque_passage(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text(ANDROID, "utf-8")
    chat = read_export(f, "Discussion WhatsApp avec Marie Dossou.txt")
    assert chat.title == "WhatsApp — Marie Dossou" and chat.messages == 4
    assert chat.people == ["Marie Dossou", "Ama"]
    assert "**Marie Dossou** (08:01) : D'accord pour 80 000" in chat.markdown
    assert "[photo, vidéo ou message vocal non exporté]" in chat.markdown and "chiffrés" not in chat.markdown
    out = tmp_path / "chat.md"
    out.write_text(chat.markdown, "utf-8")
    drafts = chunk_document(extract(out))
    assert any("3 au 4 mars 2026" in d.section_path for d in drafts if "80 000" in d.text)


def _zip(path, files: dict[str, bytes]):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items():
            z.writestr(n, d)
    return path


def test_archive_iphone_et_fichiers_echanges(tmp_path):
    z = _zip(tmp_path / "a.zip", {"_chat.txt": IPHONE.encode(), "00000042-Devis final.pdf": b"%PDF",
                                  "00000043-PHOTO.jpg": b"J", "../../evasion.pdf": b"%PDF-2"})  # fmt: skip
    chat = read_export(z, "WhatsApp Chat - Équipe chantier.zip")
    assert chat.title == "WhatsApp — Équipe chantier"
    names = [a.name for a in chat.attachments]
    assert names[0] == "Devis final — +229 97 00 00 00, 15 mars 2026.pdf"
    assert not any("/" in n or ".." in n for n in names) and chat.left_out == 1
    assert "[fichier : 00000042-Devis final.pdf]" in chat.markdown


def test_ce_qui_n_est_pas_une_discussion(tmp_path):
    journal = "2026-03-14 10:00:00 INFO démarrage\n2026-03-14 10:00:01 INFO prêt\n2026-03-14 10:00:02 INFO ok\n"
    notes = "Réunion du 03/03/2026, 10:12 - à préparer\nPoint 1 : budget\nPoint 2 : devis\n"
    assert not looks_like_chat(journal) and not looks_like_chat(notes) and not looks_like_chat("")
    f = tmp_path / "n.txt"
    f.write_text(notes, "utf-8")
    assert read_export(f, "notes.txt") is None
    assert read_export(_zip(tmp_path / "b.zip", {"a.pdf": b"x"}), "b.zip") is None
    faux = tmp_path / "c.zip"
    faux.write_bytes(b"pas une archive")
    assert read_export(faux, "c.zip") is None


def test_archive_piegee_taille_bornee(tmp_path, monkeypatch):
    monkeypatch.setattr("urag_core.whatsapp.MAX_TEXT", 1000)
    z = _zip(tmp_path / "d.zip", {"_chat.txt": (IPHONE * 100).encode()})
    assert read_export(z, "d.zip") is None


def test_nom_par_les_participants_sinon(tmp_path):
    z = _zip(tmp_path / "e.zip", {"_chat.txt": ANDROID.encode()})
    assert read_export(z, "_chat.zip").title == "WhatsApp — Marie Dossou et Ama"
