# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Site sur mesure (ADR-0111), pièce par pièce : description, photos, textes, page, finitions, contrôle."""

from __future__ import annotations

import io
import json
import re

import pytest
from PIL import Image
from urag_core import (
    phototheque,
    site_controle,
    site_finitions,
    site_images,
    site_page,
    site_redaction,
    site_un_fichier,
)
from urag_core.atelier import PLACEHOLDER, CodeFile, prove
from urag_core.site_brief import Brief, completed, describes, from_words, opening, read
from urag_core.site_socle import contrast
from urag_core.site_styles import COLORS, FONT_FOLDER, FONTS, STYLES, choose, named, stylesheet

FICHE = """Crée un site web sur mesure :
- Nom : Les Épis d'Akpakpa
- Activité : boulangerie et pâtisserie
- Présentation : Pains préparés sur place depuis 2014.
Une seconde ligne de présentation.
- Prestations : Baguette 150 FCFA ; Gâteau : sur commande ; Pain spécial à partir de 1 200 FCFA
- Ville : Cotonou
- Adresse : 12 rue des Manguiers
- Téléphone : +229 01 97 00 00 00
- Courriel : epis@epis.example
- Horaires : lundi à samedi 6h30-20h ; dimanche fermé
- Mes photos : la devanture (image p-0123456789ab) ; (image p-ffffffffffff)
- Logo : (image p-aaaaaaaaaaaa)"""


def _pictures(brief: Brief) -> dict[str, site_page.Picture]:
    return {p.id: site_page.Picture.of(p, brief.lang) for p in phototheque.catalogue().values()}


def _site(brief: Brief, raw: dict, style: str = "moderne") -> dict[str, str]:
    pictures = _pictures(brief)
    content = site_page.tidy(raw, brief, pictures)
    files = site_page.write(site_page.Sheet(brief, content, STYLES[style], pictures, 2026))
    return {f.name: f.text for f in files}


# --- Photothèque -------------------------------------------------------------------------------------------------


def test_chaque_photo_est_libre_decrite_et_presente():
    photos = phototheque.catalogue()
    assert len(photos) >= 120
    for p in photos.values():
        assert p.licence.startswith("CC0") and p.author and p.page.startswith("https://"), p.id
        assert p.path.is_file() and len(p.alt) > 8 and len(p.alt_en) > 8, p.id
    files = {f.stem for f in phototheque.FOLDER.glob("*.webp")}
    assert files == set(photos)  # ni photo oubliée au catalogue, ni description sans photo


@pytest.mark.parametrize(
    ("subject", "expected"),
    [("boulangerie, pain et gâteaux", r"pain|g[âa]teau|four|p[âa]te|farine"),
     ("salon de coiffure", r"coiff|ciseaux|cheveux"),
     ("cabinet comptable", r"calcul|compt|bureau|chiffre|dossier|papier")],
)  # fmt: skip
def test_photos_du_metier_par_les_mots_seuls(subject, expected):
    found = phototheque.search(subject, 6)
    assert any(re.search(expected, p.described, re.I) for p in found[:3]), [p.alt for p in found]
    assert len({p.id for p in found}) == len(found) == 6


@pytest.mark.parametrize(
    ("subject", "first", "never"),
    [("cabinet comptable. Tenue de comptabilité ; Création d'entreprise ; Tableau de bord mensuel",
      {"bureau-a-plat", "courbes", "reunion"}, {"registres", "pelotes", "tension", "paniers-de-peche"}),
     ("atelier de couture. Robes sur mesure ; Création de tenues",
      {"machine-a-coudre", "tissus-imprimes", "rouleaux-de-tissu", "robes-etal"}, {"pate-a-pain", "poterie"}),
     ("salon de coiffure. Tresses ; Coupe", {"tresses", "fauteuil-barbier"}, {"gateau-fraises"})],
)  # fmt: skip
def test_mots_passe_partout_sans_effet_sur_les_photos(subject, first, never):
    """« Création d'entreprise » amenait des pelotes de laine (« loisirs créatifs ») sur le site d'un comptable."""
    found = [p.id for p in phototheque.search(subject, 7)]
    assert set(found[: len(first)]) == first
    assert not never & set(found)


def test_lieu_equipe_et_services_jamais_inventes():
    """Vu sur un vrai site : « un bureau calme », « en temps réel », et une galerie « Notre environnement » faite de
    photos de la photothèque."""
    b = Brief(name="Cabinet Clairval", activity="cabinet comptable", offers="Bulletins de paie ; Bilan", city="Cotonou")
    pictures = site_images.pictures(b, {})
    raw = {
        "accroche": {"titre": "Vos comptes à jour"},
        "sections": [
            {"type": "cartes", "titre": "Prestations", "elements": [
                {"titre": f"Prestation {x}", "texte": "Nous préparons ce document avec vous."} for x in "ABCD"]},
            {"type": "recit", "titre": "Notre approche", "paragraphes": [
                "Nous travaillons dans un bureau calme. Nous suivons vos comptes en temps réel. "
                "Notre équipe vous écoute. Prenez rendez\u2011vous par téléphone."]},
            {"type": "galerie", "titre": "Notre environnement", "photos": ["bureau-blanc", "immeubles", "plantes"]},
        ],
    }  # fmt: skip
    c, removed = site_redaction.faithful(
        site_page.tidy(site_page.place_own(raw, b, pictures), b, pictures), b.facts, b.hours
    )
    assert [s["type"] for s in c.sections] == ["cartes", "recit"]
    assert c.sections[1]["paragraphes"] == ["Nous suivons vos comptes. Prenez rendez-vous par téléphone."]
    assert len(removed) == 2
    files = site_page.write(site_page.Sheet(b, c, STYLES["classique"], pictures, 2026))
    page = next(f.text for f in files if f.name == "index.html")
    assert 'class="cartes par-deux"' in page  # quatre cartes : jamais une seule sur la dernière rangée
    points = {p.id: p for p in site_controle.review(files, b, lambda _: 1000, set())}
    assert points["prestations"].state == site_controle.LOOK
    # Dits par la personne, les mêmes mots restent.
    assert site_redaction.grounded("Notre équipe livre à domicile", "une équipe de quartier, livraison à domicile")


@pytest.mark.parametrize(
    ("said", "left", "shown"),  # « shown » : la phrase figure dans la liste de ce que Ragoria a retiré
    [
        ("Nous vous guidons dans l'immatriculation, la rédaction des statuts et obtention des licences.",
         "Nous vous guidons dans l'immatriculation, la rédaction des statuts.", True),
        ("Appelez ou remplissez le formulaire en ligne pour fixer un entretien.",
         "Appelez ou remplissez le formulaire en ligne pour fixer un entretien.", False),
        ("Vous pouvez aussi prendre rendez-vous en ligne.", "", True),
        ("Nous tenons vos livres à jour chaque jour.", "Nous tenons vos livres à jour.", False),
        ("Nous envoyons vos déclarations dans les délais légaux.", "Nous envoyons vos déclarations.", False),
        ("Nous répondons dans les délais que fixe la loi.", "", True),
        ("Du pain de tous les jours.", "", True),
        ("Si vous avez des salariés et un parking, nous préparons les bulletins.", "", True),  # jamais une demi-phrase
        ("Nous recevons nos clients entre 8 h et 23 h.", "", True),
    ],
)  # fmt: skip
def test_seule_la_partie_inventee_d_une_phrase_disparait(said, left, shown):
    known = "cabinet comptable, bulletins de paie, rendez-vous au bureau"
    raw = {"accroche": {"titre": "Vos comptes"}, "sections": [
        {"type": "recit", "titre": "Méthode", "paragraphes": [said, "Nous classons vos pièces."]}]}  # fmt: skip
    c, removed = site_redaction.faithful(site_page.tidy(raw, Brief(name="X"), {}), known, "8 h - 12 h")
    assert " ".join(c.sections[0]["paragraphes"]).replace("\u00a0", " ") == f"{left} Nous classons vos pièces.".strip()
    assert bool(removed) is shown


def test_un_menu_qui_se_lit():
    """Vu sur un vrai site : « offres, process, qui, venir »."""
    raw = {"sections": [
        {"menu": "process", "titre": "Comment ça se passe"}, {"menu": "qui", "titre": "Qui nous sommes"},
        {"menu": "offres", "titre": "Tout ce que le cabinet fait pour vous"}, {"menu": "FAQ", "titre": "Questions"},
        {"menu": "Tarifs", "titre": "Combien ça coûte"}, {"titre": "Sans menu"}]}  # fmt: skip
    assert [s.get("menu") for s in site_page.name_menu(raw)["sections"]] == [
        "Comment ça se passe", "Qui nous sommes", "Offres", "FAQ", "Tarifs", None]  # fmt: skip


def test_chaque_prestation_donnee_figure_sur_la_page():
    """Vu sur un vrai site : six prestations données, quatre montrées."""
    b = Brief(
        name="Cabinet Clairval", activity="cabinet comptable",
        offers="Tenue de comptabilité ; Bulletins de paie ; Création d'entreprise ; Bilan et comptes annuels ; "
        "Tableau de bord mensuel 15 000 FCFA",
    )  # fmt: skip
    cards = [
        {"titre": "Tenue de comptabilité", "texte": "Nous classons vos pièces."},
        {"titre": "Paie", "texte": "Les bulletins de paie de vos salariés, chaque mois."},
        {"titre": "Création d'entreprise", "texte": "Nous préparons le dossier."},
    ]
    steps = {"type": "etapes", "elements": [{"titre": "Suivi", "texte": "Le tableau de bord mensuel arrive."}] * 2}
    raw = {
        "sections": [{"type": "cartes", "titre": "Nos services", "intro": "Six services.", "elements": cards}, steps]
    }
    out = site_page.place_offers(raw, b)
    assert out["sections"][0]["intro"] == (
        "Six services. Également\u00a0: Bilan et comptes annuels, Tableau de bord mensuel (15 000 FCFA)."
    )
    c, removed = site_redaction.faithful(site_page.tidy(out, b, {}), b.facts)
    assert not removed and "15\u00a0000\u00a0FCFA" in c.sections[0]["intro"]
    assert site_page.place_offers(out, b) is out  # déjà complet : rien ne bouge
    # Une liste de prix reçoit les lignes qui manquent ; sans aucune section de prestations, elle est créée.
    prices = {"sections": [{"type": "tarifs", "elements": [{"titre": "Tenue de comptabilité", "prix": ""}]}]}
    assert len(site_page.place_offers(prices, b)["sections"][0]["elements"]) == 5
    assert [s["type"] for s in site_page.place_offers({"sections": [steps]}, b)["sections"]] == ["tarifs", "etapes"]


def test_site_construit_sans_l_ia_pour_un_cabinet_comptable():
    """L'IA n'a rien rendu : le site reste illustré, avec des photos du métier et des phrases entières."""
    b = Brief(
        name="Cabinet Clairval", activity="cabinet comptable", city="Cotonou",
        about="Nous tenons la comptabilité des petites entreprises et des commerçants de la ville. Chaque client a un "
        "seul interlocuteur, qui connaît son dossier et répond à ses questions.",
        offers="Tenue de comptabilité ; Création d'entreprise ; Tableau de bord mensuel",
        strengths="premier rendez-vous gratuit ; des explications sans jargon",
    )  # fmt: skip
    pictures = site_images.pictures(b, {})
    c = site_page.tidy(site_page.fallback(b, pictures), b, pictures)
    assert c.hero["titre"] == "Cabinet comptable" and c.title == "Cabinet Clairval · Cabinet comptable"
    assert c.description == "Nous tenons la comptabilité des petites entreprises et des commerçants de la ville."
    shown = [c.hero["photo"]] + [s["photo"] for s in c.sections if s["type"] == "recit"]
    assert set(shown) == {"reunion", "bureau-a-plat", "courbes"}
    assert c.sections[-1]["points"] == ["Premier rendez-vous gratuit", "Des explications sans jargon"]


# --- Description --------------------------------------------------------------------------------------------------


def test_description_du_formulaire():
    b = read(FICHE)
    assert (b.name, b.city, b.phone) == ("Les Épis d'Akpakpa", "Cotonou", "+229 01 97 00 00 00")
    assert b.about.endswith("Une seconde ligne de présentation.")
    assert b.own_photos == [("p-0123456789ab", "la devanture"), ("p-ffffffffffff", "")]
    assert b.own_logo == "p-aaaaaaaaaaaa" and "p-0123" not in b.own_words
    assert Brief(**b.data()) == b
    assert read("Crée un site web sur les congés") is None


@pytest.mark.parametrize(
    ("question", "own"),
    [("Crée un site pour ma boulangerie", True), ("Build a website for our school", True),
     ("Crée un site sur nos procédures d'achat", False),
     ("Un site à partir de mes documents pour mon entreprise", False)],
)  # fmt: skip
def test_demande_qui_decrit_une_activite(question, own):
    assert describes(question) is own


def test_demande_libre_ne_retient_que_ce_qui_est_ecrit():
    b = from_words("Un site pour mon garage à Parakou, 01 97 11 22 33, garage@exemple.bj")
    assert (b.phone, b.email) == ("01 97 11 22 33", "garage@exemple.bj")
    raw = {"coordonnees": {"nom": "Garage du Nord", "activite": "garage", "ville": "Parakou", "horaires": "8h-18h"}}
    b = site_redaction.complete(b, raw)
    assert (b.name, b.activity, b.city, b.hours) == ("", "Garage", "Parakou", "")


def test_horaires():
    week = opening("lundi à vendredi 8h-12h et 14h-18h ; samedi 9h-13h")
    assert week[0] == [("08:00", "12:00"), ("14:00", "18:00")] and week[5] == [("09:00", "13:00")] and week[6] == []
    assert opening("Monday to Friday 9am-5pm")[4] == [("09:00", "17:00")]
    assert opening("sur rendez-vous") is None


def test_champs_completes_un_par_un():
    said = "Complète le site :\n- numéro d'immatriculation : RB/COT/26 B 1\n- adresse du site : epis.example"
    assert completed(said) == {"registration": "RB/COT/26 B 1", "domain": "epis.example"}
    assert completed("Complète le site :\n- style : Élégant") == {} == completed("Complète le site avec des photos")


# --- Demande à l'IA et fidélité -----------------------------------------------------------------------------------


def test_les_coordonnees_ne_partent_pas_vers_l_ia():
    asked = site_redaction.request(read(FICHE), list(_pictures(read(FICHE)).values())[:3])
    assert "Baguette 150 FCFA" in asked and "97 00" not in asked and "epis@" not in asked


@pytest.mark.parametrize(
    ("said", "ok"),
    [("Baguette à 150 FCFA", True), ("Baguette à 200 FCFA", False), ("Depuis vingt ans", False),
     ("Des gâteaux certifiés", False), ("Une équipe de 12 personnes", False), ("Le pain sort du four le matin", True),
     ("Pain spécial, 1200 FCFA", True), ("Ouvert dès 6 h 30", True),
     ("Ouvert dès 5 h", False), ("Livraison gratuite", False)],
)  # fmt: skip
def test_un_fait_vient_de_la_personne_ou_disparait(said, ok):
    assert site_redaction.grounded(said, read(FICHE).facts, read(FICHE).hours) is ok


def test_retouches_dites_simplement():
    assert site_redaction.looks("Mets le site en bleu nuit")["color"] == "Bleu nuit"
    assert site_redaction.looks("Passe au style élégant")["style"] == "Élégant"
    for other in ("Mets les titres en bleu", "Ajoute une section sur le pain noir", "Écris un texte sur le vert"):
        assert site_redaction.looks(other) == {}, other
    asked = site_redaction.adjustments("Règle le site :\n- Photo : a > b\n- Texte : « Un » > « Deux »")
    assert asked == {"photos": {"a": "b"}, "texts": [("Un", "Deux")]}
    assert site_redaction.adjustments("Règle le site :\n- Photo : a > b\n- Autre : c") == {}


def test_deux_photos_echangees():
    raw = {"accroche": {"photo": "a"}, "sections": [{"photos": ["b", "c"]}, {"elements": [{"photo": "d"}]}]}
    assert site_redaction.swap_photos(raw, {"a": "b", "b": "a"}) == {
        "accroche": {"photo": "b"}, "sections": [{"photos": ["a", "c"]}, {"elements": [{"photo": "d"}]}]}  # fmt: skip


@pytest.mark.parametrize(
    "answer",
    ['```json\n{"accroche": {"titre": "A"}, "sections": []}\n```', 'Voici : {"accroche": {"titre": "A"}} Voilà.',
     '{"accroche": {"titre": "A"}, "sections": [{"type": "recit", "paragraphes": ["un"]}, {"type": "eta'],
)  # fmt: skip
def test_reponse_entouree_ou_coupee(answer):
    assert site_page.parse(answer)["accroche"]["titre"] == "A"


# --- Page ---------------------------------------------------------------------------------------------------------


def test_site_sans_ia_exact_et_complet():
    b = read(FICHE.replace("- Logo : (image p-aaaaaaaaaaaa)", ""))
    files = _site(b, site_page.fallback(b))
    page = files["index.html"]
    assert list(files) == ["index.html", "style.css", "script.js", "mentions-legales.html", "confidentialite.html"]
    for said in ("Les Épis d&#x27;Akpakpa", "+2290197000000", "mailto:epis@epis.example", "150\u00a0FCFA"):
        assert said in page, said
    assert not PLACEHOLDER.findall(page)  # les horaires codés dans la page ne passent pas pour un champ vide
    assert set(PLACEHOLDER.findall(files["mentions-legales.html"])) == {
        "forme juridique", "numéro d'immatriculation", "responsable de la publication",
        "nom et adresse de l’hébergeur"}  # fmt: skip
    marked, origin = prove(page, [], (), b.own_words)
    assert origin.unsure == 0 and "data-origine" not in marked


def test_rien_de_la_personne_ne_devient_du_code():
    b = read(FICHE.replace("Les Épis d'Akpakpa", "<script>alert(1)</script>").replace("Cotonou", '" onclick="x'))
    files = _site(b, {"accroche": {"titre": "<img src=x onerror=1>Bonjour"}, "sections": []})
    for page in (files["index.html"], files["mentions-legales.html"]):
        assert "<script>alert" not in page and 'onclick="x' not in page and "onerror" not in page


def test_photo_inconnue_ou_repetee_ecartee():
    raw = {"accroche": {"titre": "A", "photo": "inconnue"}, "sections": [
        {"type": "galerie", "titre": "G", "photos": ["four-a-bois", "four-a-bois", "oeufs", "glace"]}]}  # fmt: skip
    page = _site(read(FICHE), raw)["index.html"]
    names = re.findall(r"images/([\w-]+)\.webp", page)
    assert "inconnue" not in names and names.count("four-a-bois") == 1


# --- Styles -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("style", STYLES.values(), ids=lambda s: s.id)
def test_chaque_style_reste_lisible_dans_chaque_couleur(style):
    from urag_core.atelier import rgb

    for color in ("", *(c for _, c in COLORS)):
        root = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", stylesheet(style, color)))
        ground = rgb(root["--fond"])
        assert contrast(rgb(root["--texte"]), ground) >= 7 and contrast(rgb(root["--discret"]), ground) >= 4.5
        assert contrast(rgb(root["--sur-accent"]), rgb(root["--accent"])) >= 4.5, (style.id, color)


def test_polices_livrees_et_style_du_metier():
    for f in FONTS.values():
        assert not f.file or (FONT_FOLDER / f.file).is_file()
    assert (FONT_FOLDER / "LICENCES.txt").read_text("utf-8").count("Open Font License") >= 1
    assert choose("Élégant", "boulangerie").id == "elegant" and choose("", "boulangerie").id == "chaleureux"
    assert named("bordeaux") == "rgb(122, 32, 52)" and named("#102030") == "rgb(16, 32, 48)" and named("joli") == ""


# --- Finitions, page unique, contrôle ------------------------------------------------------------------------------


def _finished(domain: str = ""):
    b = read(FICHE)
    b.logo, b.domain = "", domain
    files = _site(b, site_page.fallback(b))
    return b, files, site_finitions.finish(files, b, site_images.bundled)


def test_finitions():
    b, _, out = _finished("https://www.epis.example/")
    home = out["index.html"].decode()
    assert "https://www.epis.example/partage.jpg" in home and home.count("</head>") == 1
    data = json.loads(re.search(r"ld\+json\">(.*?)</script>", home).group(1))
    assert data["telephone"] == "+2290197000000" and data["address"]["addressLocality"] == "Cotonou"
    assert Image.open(io.BytesIO(out["partage.jpg"])).size == (1200, 630)
    assert Image.open(io.BytesIO(out["icone-512.png"])).size == (512, 512)
    assert '<base href="https://www.epis.example/">' in out["404.html"].decode()
    assert "mentions-legales" not in out["sitemap.xml"].decode() and "Sitemap:" in out["robots.txt"].decode()
    _, _, bare = _finished()
    assert "sitemap.xml" not in bare and "canonical" not in bare["index.html"].decode()


def test_page_unique_autonome_et_legere():
    b, files, _ = _finished()
    one = site_un_fichier.joined(files)
    assert "mentions-legales.html" not in one and 'id="volet-mentions-legales"' in one["index.html"]
    page = one["index.html"] + files["style.css"]
    whole = site_un_fichier.embedded(page, site_images.bundled)
    assert "images/" not in whole.replace("data:image/", "") and "polices/" not in whole
    small = site_un_fichier.embedded(page, site_images.bundled, room=int(len(whole) * 0.8))
    assert len(small) <= len(whole) * 0.8
    assert "data:image/gif" in site_un_fichier.embedded(page, lambda _: None)  # photo supprimée : pas d'image cassée


def test_controle_avant_ouverture():
    b, files, _ = _finished()
    listed = [CodeFile(n, "", t) for n, t in files.items()]
    found = {c.id: c for c in site_controle.review(listed, b, lambda _: 60_000, set())}
    assert found["a_completer"].state == found["horaires"].state == found["contraste"].state == site_controle.GOOD
    assert found["mentions"].state == site_controle.TODO and len(found["mentions"].items) == 4
    broken = [CodeFile(f.name, "", f.text.replace('href="#contact"', 'href="#nulle-part"')) for f in listed]
    assert next(c for c in site_controle.review(broken, b, lambda _: 1, set()) if c.id == "liens").state == "a_faire"


# --- Images envoyées ------------------------------------------------------------------------------------------------


def _bytes(im: Image.Image, kind: str, **more) -> bytes:
    out = io.BytesIO()
    im.save(out, kind, **more)
    return out.getvalue()


def test_photo_redressee_reduite_sans_position():
    exif = Image.Exif()
    exif[0x0112] = 6
    exif.get_ifd(0x8825)[1] = "N"
    content, w, h, tint = site_images.prepare(_bytes(Image.new("RGB", (4000, 3000), (200, 10, 10)), "JPEG", exif=exif))
    assert (w, h) == (1200, 1600) and tint.startswith("rgb(")
    kept = Image.open(io.BytesIO(content))
    assert kept.format == "WEBP" and not dict(kept.getexif())


def test_logo_garde_sa_transparence():
    raw = _bytes(Image.new("RGBA", (900, 300), (0, 0, 0, 0)), "PNG")
    assert Image.open(io.BytesIO(site_images.prepare(raw, logo=True)[0])).mode == "RGBA"
    assert Image.open(io.BytesIO(site_images.prepare(raw)[0])).convert("RGB").getpixel((5, 5)) == (255, 255, 255)


@pytest.mark.parametrize(
    "raw", [b"", b"%PDF-1.7", b"<svg xmlns='x'><script/></svg>", b"\x00\x00\x00\x18ftypheic" + b"0" * 40]
)
def test_fichier_refuse_avec_une_raison(raw):
    with pytest.raises(site_images.ImageRefused) as e:
        site_images.prepare(raw)
    assert str(e.value).endswith(".")


def test_images_d_une_page_ecrite_par_un_modele():
    page = (
        '<main><section class="accroche photo"><img class="fond" src="images/inventee.webp"><h1>A</h1></section>'
        '<section><figure><img src="https://ailleurs.example/x.jpg"></figure><p>B</p>'
        '<figure><img src="images/four-a-bois.webp" alt="Le four de la maison"></figure></section></main>'
    )
    out = site_images.mend(page)
    assert "inventee" not in out and "ailleurs" not in out and out.count("<figure") == 1
    assert '<section class="accroche">' in out and 'alt="Le four de la maison" width="' in out


def test_photos_de_la_personne_toujours_reprises():
    """Ce que l'IA laisse de côté est placé : haut de page, récit, puis galerie complétée par la photothèque."""
    brief = read("Crée un site web sur mesure :\n- Nom : Atelier Kora\n- Activité : menuiserie")
    own = {
        f"p-{n:012x}": site_page.Picture(f"p-{n:012x}", "Photo", 1600, 1067 if n else 2400, "rgb(1, 2, 3)", own=True)
        for n in range(4)
    }
    free = {p.id: site_page.Picture.of(p, "fr") for p in list(phototheque.catalogue().values())[:3]}
    first = next(iter(free))
    raw = {
        "accroche": {"titre": "Du bois", "photo": first},
        "sections": [
            {"type": "recit", "titre": "L'atelier", "paragraphes": ["Une menuiserie."]},
            {"type": "bandeau", "titre": "Un projet ?"},
        ],
    }
    placed = site_page.place_own(raw, brief, {**own, **free})
    shown = [placed["accroche"]["photo"], placed["sections"][0]["photo"], *placed["sections"][1]["photos"]]
    assert set(own) <= set(shown) and len(shown) == len(set(shown))
    assert own[placed["accroche"]["photo"]].wide  # le haut de page demande une photo large
    assert [s["type"] for s in placed["sections"]] == ["recit", "galerie", "bandeau"]
    assert len(placed["sections"][1]["photos"]) == 3
    assert raw["accroche"]["photo"] == first  # le contenu reçu n'est pas modifié
    content = site_page.tidy(placed, brief, {**own, **free})
    assert len(content.sections) == 3
