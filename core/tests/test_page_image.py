# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""La page montrée avec sa preuve (ADR-0133) : l'image, la place des mots, et ce qui arrive aux mauvais fichiers."""

import io
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pypdfium2 as pdfium
import pytest
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from urag_core import memoire
from urag_core import page_image as p
from urag_core.ocr import LocalRereadEngine, OcrPage, RapidOcrEngine, words_in

SENTENCE = "Le loyer mensuel est fixé à 450 000 FCFA."


def _pdf(path: Path, pages: list[str] = (SENTENCE,), size=A4, **options) -> Path:  # type: ignore[assignment]
    c = canvas.Canvas(str(path), pagesize=size, **options)
    for text in pages:
        c.setFont("Helvetica", 11)
        c.drawString(60, size[1] - 140, text)
        c.showPage()
    c.save()
    return path


def _opened(drawn: p.PageImage) -> Image.Image:
    return Image.open(io.BytesIO(drawn.image))


def _ink_outside(drawn: p.PageImage) -> bool:
    """De l'encre hors des mots annoncés ? Chaque trait de la page doit être dans la place d'un mot."""
    picture = _opened(drawn).convert("L")
    for _, x0, y0, x1, y1 in drawn.words:
        box = [round(v * side / p.GRID) for v, side in zip((x0, y0, x1, y1), picture.size * 2, strict=True)]
        picture.paste(255, (box[0] - 3, box[1] - 3, box[2] + 3, box[3] + 3))
    return picture.getextrema()[0] < 128


def _reason(path: Path, number: int = 1, **options) -> str:
    with pytest.raises(p.PageImageError) as e:
        p.page_image(path, number, **options)
    return e.value.reason


def test_la_page_et_la_place_de_ses_mots(tmp_path):
    drawn = p.page_image(_pdf(tmp_path / "bail.pdf", ["Objet du bail", SENTENCE]), 2)
    assert (drawn.page, drawn.pages) == (2, 2)
    assert " ".join(w[0] for w in drawn.words) == SENTENCE
    assert _opened(drawn).format == "WEBP" and _opened(drawn).size == (drawn.width, drawn.height) == (1241, 1754)
    assert not _ink_outside(drawn)
    assert all(0 <= v <= p.GRID for w in drawn.words for v in w[1:])


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_page_tournee_ou_recadree(tmp_path, rotation):
    """Un scanner enregistre souvent une page tournée, ou plus grande que ce qu'elle montre."""
    source = pdfium.PdfDocument(str(_pdf(tmp_path / "droite.pdf")))
    source[0].set_rotation(rotation)
    source[0].set_cropbox(40, 80, 500, 760)
    source.save(tmp_path / "tournee.pdf")
    drawn = p.page_image(tmp_path / "tournee.pdf", 1)
    assert "".join(w[0] for w in drawn.words) == SENTENCE.replace(" ", "")
    assert (drawn.width > drawn.height) == (rotation in (90, 270))
    assert not _ink_outside(drawn)


def test_un_formulaire_montre_ses_reponses(tmp_path):
    c = canvas.Canvas(str(tmp_path / "formulaire.pdf"), pagesize=A4)
    c.acroForm.textfield(name="nom", value="HOUNSOU Clarisse", x=110, y=692, width=200, height=20)
    c.showPage()
    c.save()
    assert _opened(p.page_image(tmp_path / "formulaire.pdf", 1)).convert("L").getextrema()[0] < 128


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract absent")
def test_une_page_scannee_se_relit_et_dit_ou_sont_ses_mots(tmp_path):
    """Une page sortie d'un scanner n'a pas de mots ; relue, elle donne leur place, la même que dans l'original."""
    pdf = pdfium.PdfDocument(str(_pdf(tmp_path / "bail.pdf", ["Objet du bail", SENTENCE])))
    page = pdf[1].render(scale=200 / 72).to_pil().convert("L")
    page.save(tmp_path / "scan.pdf", "PDF", resolution=200)
    page.save(tmp_path / "scan.png")
    original = {w[0]: w[1:] for w in p.page_image(tmp_path / "bail.pdf", 2).words}
    for name in ("scan.pdf", "scan.png"):
        assert p.page_image(tmp_path / name, 1).words == []
        words = {w[0]: w[1:] for w in p.scanned_words(tmp_path / name, 1, "tesseract")}
        for word in ("loyer", "mensuel"):
            assert all(abs(a - b) < 100 for a, b in zip(words[word], original[word], strict=True)), (word, words[word])
    with pytest.raises(p.PageImageError) as e:
        p.scanned_words(tmp_path / "scan.pdf", 1, "none")
    assert e.value.reason == "format"


def test_la_relecture_ne_met_jamais_la_machine_en_difficulte(tmp_path, monkeypatch):
    """RapidOCR prend 600 Mo : sans place, la page reste montrée sans surlignage, et Tesseract travaille seul."""
    asked = []
    monkeypatch.setattr(p, "_apart", lambda arguments, timeout, more: asked.append(more) or ({"words": []}, b""))
    monkeypatch.setattr(p, "free_memory", lambda: 500 * 2**20)
    with pytest.raises(p.PageImageError) as e:
        p.scanned_words(tmp_path / "x.pdf", 1, "rapidocr")
    assert e.value.reason == "busy" and asked == []
    p.scanned_words(tmp_path / "x.pdf", 1, "tesseract")
    monkeypatch.setattr(p, "free_memory", lambda: 4 * 2**30)
    p.scanned_words(tmp_path / "x.pdf", 1, "rapidocr")
    monkeypatch.setattr(p, "free_memory", lambda: None)  # système muet : on essaie, le délai protège
    p.scanned_words(tmp_path / "x.pdf", 1, "tesseract")
    assert asked == [{"URAG_OCR_RELECTURE": "0"}, {}, {}]


def test_memoire_libre_du_conteneur_ou_de_la_machine(tmp_path, monkeypatch):
    monkeypatch.setattr(memoire, "CGROUP", tmp_path)
    monkeypatch.setattr(memoire, "PROC", tmp_path / "meminfo")
    assert memoire.free_memory() is None
    (tmp_path / "meminfo").write_text("MemTotal:  8000000 kB\nMemAvailable:    5000000 kB\n")
    assert memoire.free_memory() == 5_000_000 * 1024
    (tmp_path / "memory.max").write_text("max\n")
    assert memoire.free_memory() == 5_000_000 * 1024
    (tmp_path / "memory.max").write_text("1000000000\n")
    (tmp_path / "memory.current").write_text("900000000\n")
    (tmp_path / "memory.stat").write_text("anon 5\ninactive_file 300000000\n")
    assert memoire.free_memory() == 400_000_000  # le conteneur a moins que la machine


def test_la_place_des_mots_d_une_ligne_et_du_texte_garde():
    """RapidOCR donne la place d'une ligne : chaque mot y prend la sienne. Une page relue garde celles du bon texte."""
    assert words_in("Le  loyer", 0.1, 0.5, 1.0, 0.6) == [
        ("Le", 0.1, 0.5, pytest.approx(0.3), 0.6),
        ("loyer", 0.5, 0.5, 1.0, 0.6),
    ]
    rapid = RapidOcrEngine.__new__(RapidOcrEngine)  # sans ses modèles
    corners = [[[10, 20], [110, 22], [110, 42], [10, 40]]]
    rapid._engine = lambda _: SimpleNamespace(txts=("fixé à",), scores=(0.9,), boxes=corners)
    read, places = rapid.locate(Image.new("RGB", (200, 100)))
    assert read == OcrPage("fixé à", 0.9) == rapid.recognize(Image.new("RGB", (200, 100)))
    assert [w[0] for w in places] == ["fixé", "à"] and places[0][1:3] == (0.05, 0.2) and places[1][3:] == (0.55, 0.42)

    def engine(text, confidence):
        return SimpleNamespace(name="x", locate=lambda _: (OcrPage(text, confidence), [(text, 0, 0, 1, 1)]))

    image = Image.new("RGB", (10, 10))
    assert LocalRereadEngine(engine("net", 0.9), lambda: engine("autre", 0.99), "y").locate(image)[1][0][0] == "net"
    assert LocalRereadEngine(engine("flou", 0.3), lambda: engine("relu", 0.8), "y").locate(image)[1][0][0] == "relu"
    assert LocalRereadEngine(engine("flou", 0.3), lambda: engine("pire", 0.2), "y").locate(image)[1][0][0] == "flou"
    assert LocalRereadEngine(engine("flou", 0.3), lambda: 1 / 0, "y").locate(image)[1][0][0] == "flou"


def test_la_taille_reste_bornee(tmp_path):
    plan = p.page_image(_pdf(tmp_path / "plan.pdf", size=(3370, 2384)), 1)
    assert max(plan.width, plan.height) == p.LARGE_SIDE
    ticket = p.page_image(_pdf(tmp_path / "ticket.pdf", size=(160, 300)), 1)
    assert max(ticket.width, ticket.height) == p.SIDE


def test_photo_remise_a_l_endroit_et_numerisation_de_plusieurs_pages(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # l'appareil note qu'il était tourné
    Image.new("RGB", (400, 300), "white").save(tmp_path / "photo.jpg", exif=exif)
    photo = p.page_image(tmp_path / "photo.jpg", 1)
    assert (photo.width, photo.height, photo.pages, photo.words) == (300, 400, 1, [])
    first, *more = [Image.new("L", (200, 300), shade) for shade in (255, 120, 0)]
    first.save(tmp_path / "dossier.tiff", save_all=True, append_images=more)
    last = p.page_image(tmp_path / "dossier.tiff", 3)
    assert last.pages == 3 and _opened(last).convert("L").getextrema()[1] < 20
    assert _reason(tmp_path / "dossier.tiff", 4) == "absent"
    assert _reason(tmp_path / "photo.jpg", 2) == "absent"


def test_ce_qui_ne_peut_pas_etre_montre(tmp_path):
    assert _reason(_pdf(tmp_path / "bail.pdf"), 2) == "absent"
    assert _reason(_pdf(tmp_path / "secret.pdf", encrypt="motdepasse")) == "protected"
    (tmp_path / "casse.pdf").write_bytes(b"%PDF-1.7\n" + b"\x00" * 400)
    (tmp_path / "faux.png").write_bytes(b"ceci n'est pas une image")
    (tmp_path / "note.txt").write_text("Bonjour", encoding="utf-8")
    assert [_reason(tmp_path / n) for n in ("casse.pdf", "faux.png", "note.txt")] == [
        "unreadable",
        "unreadable",
        "format",
    ]
    assert _reason(tmp_path / "absent.pdf") == "unreadable"


def test_trop_long_ou_arrete_en_route(tmp_path, monkeypatch):
    path = _pdf(tmp_path / "bail.pdf")
    assert _reason(path, timeout=0.001) == "slow"
    monkeypatch.setattr(p.sys, "executable", "/bin/false")  # programme mort sans un mot
    assert _reason(path) == "unreadable"


def test_au_bout_du_delai_rien_ne_continue_derriere(tmp_path, monkeypatch):
    """Tesseract est lancé par le programme à part : l'arrêt doit l'emporter aussi."""
    fake = tmp_path / "python"
    fake.write_text('#!/bin/sh\nsleep 60 &\necho $! > "$(dirname "$0")/pid"\nwait\n')
    fake.chmod(0o755)
    monkeypatch.setattr(p.sys, "executable", str(fake))
    assert _reason(_pdf(tmp_path / "bail.pdf"), timeout=0.5) == "slow"
    child = Path(f"/proc/{(tmp_path / 'pid').read_text().strip()}/stat")
    deadline = time.monotonic() + 3
    while child.exists() and child.read_text().split(") ")[1][0] != "Z" and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not child.exists() or child.read_text().split(") ")[1][0] == "Z"


def test_le_programme_a_part_ne_recoit_aucun_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("URAG_DATABASE_URL", "postgresql://secret")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    seen = {}
    start = subprocess.Popen

    def watched(command, **options):
        seen.update(options["env"], command=command)
        return start(command, **options)

    monkeypatch.setattr(p.subprocess, "Popen", watched)
    p.page_image(_pdf(tmp_path / "bail.pdf"), 1)
    assert set(seen) <= {*p.KEPT, "command"}
    assert seen["command"][1] == "-I"  # ni dossier courant, ni variables de Python
