# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Site sur mesure (ADR-0111), avec un modèle factice : la personne décrit, l'IA rédige, Ragoria construit.

Vérifié ici : un seul appel à l'IA, aucune recherche dans les documents sans demande, chiffre inventé retiré, photo
inconnue refusée, coordonnées et mentions légales justes, retouches sans IA (photo, couleur, style, phrase, champs),
réécriture par l'IA, retouche du code gardée ensuite, site complet même quand l'IA ne répond pas, photos de la
personne sans leur position GPS et visibles d'elle seule.
"""

from __future__ import annotations

import io
import json
import re
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from urag_api.main import create_app
from urag_core.ai import ProviderError

from tests.integration.test_atelier import PAGE, STYLE, _ask, _get, env, sans_attente  # noqa: F401 - préparation partagée

pytestmark = pytest.mark.integration

FICHE = """Crée un site web sur mesure :
- Nom : Les Épis d'Akpakpa
- Activité : boulangerie et pâtisserie
- Présentation : Pains et gâteaux préparés sur place depuis 2014.
- Prestations : Baguette 150 FCFA ; Gâteau d'anniversaire à partir de 9 000 FCFA
- Ville : Cotonou
- Adresse : 12 rue des Manguiers, Akpakpa
- Téléphone : +229 01 97 00 00 00
- Horaires : lundi à samedi 6h30-20h ; dimanche fermé
- Style : Chaleureux"""
CONTENU = {
    "titre": "Boulangerie à Cotonou",
    "description": "Pains et gâteaux préparés sur place chaque jour à Akpakpa, dans la ville de Cotonou, depuis 2014.",
    "accroche": {"surtitre": "Akpakpa, Cotonou", "titre": "Le pain du matin, cuit près de chez vous",
                 "chapeau": "Pains et gâteaux préparés sur place depuis 2014.", "photo": "petits-pains",
                 "bouton": "Commander un gâteau"},
    "sections": [
        {"type": "recit", "menu": "La maison", "titre": "Un fournil de quartier", "photo": "photo-inventee",
         "paragraphes": ["Le pain est cuit sur place. Déjà 12 000 clients nous font confiance."], "points": []},
        {"type": "tarifs", "menu": "Prix", "titre": "Quelques prix", "elements": [
            {"titre": "Baguette", "prix": "150 FCFA"}, {"titre": "Croissant", "prix": "400 FCFA"},
            {"titre": "Gâteau d'anniversaire", "prix": "à partir de 9 000 FCFA"}]},
        {"type": "bandeau", "titre": "Un anniversaire à préparer ?", "bouton": "Nous écrire", "photo": "pate-a-pain"},
    ],
    "contact": {"titre": "Venir nous voir", "texte": "Le magasin est à Akpakpa."},
}  # fmt: skip


def _files(answer: str) -> dict[str, str]:
    from urag_core.atelier import code_files

    return {f.name: f.text for f in code_files(answer)}


def _site(env, **contenu):  # noqa: F811
    env["coder"].play(contenu=json.dumps(CONTENU | contenu, ensure_ascii=False))
    data, events = _ask(env, FICHE)
    assert "error" not in data, data.get("error")
    return data, events


def _next(env, data, question):  # noqa: F811
    out, _ = _ask(env, question, conversation_id=data["meta"]["conversation_id"])
    assert "error" not in out, out.get("error")
    return out


def test_un_seul_appel_et_rien_d_invente(env):  # noqa: F811
    data, events = _site(env)
    assert env["coder"].stages() == ["contenu"]
    asked = env["coder"].calls[0][1]
    assert "EXTRAITS" not in asked and "contrat" not in asked.lower()  # les documents n'ont rien à y faire
    assert "+229" not in asked and "petits-pains" in asked  # l'IA n'a pas besoin du téléphone
    assert [d["etape"] for n, d in events if n == "progression"][-4:] == ["photos", "redaction", "page", "controle"]
    files = _files(data["done"]["answer"])
    page = files["index.html"]
    assert list(files) == ["index.html", "style.css", "script.js", "mentions-legales.html", "confidentialite.html"]
    assert 'src="images/petits-pains.webp"' in page and "photo-inventee" not in page
    assert "12 000" not in page.replace("\u00a0", " ") and "400" not in page  # ni clients ni prix inventés
    assert "Baguette" in page and "tel:+2290197000000" in page and 'data-semaine="06:30-20:00|' in page
    site = data["done"]["analyse"]["site"]
    assert site["style"] == "chaleureux" and site["description"]["name"] == "Les Épis d'Akpakpa"
    assert len(site["retires"]) == 2 and "a_verifier" in data["done"]["analyse"]["origine"]
    assert data["done"]["analyse"]["origine"]["a_verifier"] == 0
    assert "defauts" not in data["done"]["analyse"]
    assert data["citations"]["items"] == []


def test_retouches_sans_ia(env):  # noqa: F811
    data, _ = _site(env)
    env["coder"].play()
    out = _next(env, data, "Règle le site :\n- Photo : petits-pains > four-a-bois\n- Couleur : Bordeaux")
    files = _files(out["done"]["answer"])
    assert "images/four-a-bois.webp" in files["index.html"] and "petits-pains" not in files["index.html"]
    assert "--accent: rgb(122, 32, 52)" in files["style.css"]
    assert out["done"]["analyse"]["modifies"] == ["index.html", "style.css", "mentions-legales.html"]
    out = _next(env, out, "Règle le site :\n- Style : Élégant\n- Texte : « Quelques prix » > « Nos tarifs 2027 »")
    files = _files(out["done"]["answer"])
    assert "Nos tarifs 2027" in files["index.html"] and "Cormorant" in files["style.css"]
    assert "rgb(122, 32, 52)" in files["style.css"]  # la couleur choisie reste
    assert out["done"]["analyse"]["origine"]["a_verifier"] == 0  # « 2027 » vient de la personne
    out = _next(
        env, out, "Complète le site :\n- forme juridique : entreprise individuelle\n- adresse du site : epis.example"
    )
    files = _files(out["done"]["answer"])
    assert "entreprise individuelle" in files["mentions-legales.html"]
    assert out["done"]["analyse"]["site"]["description"]["domain"] == "epis.example"
    assert "Nos tarifs 2027" in files["index.html"] and "four-a-bois" in files["index.html"]
    out = _next(env, out, "Mets le site en vert")
    assert "rgb(38, 96, 62)" in _files(out["done"]["answer"])["style.css"]
    assert env["coder"].calls == []


def test_l_ia_reprend_les_textes_puis_le_code(env):  # noqa: F811
    data, _ = _site(env)
    more = json.loads(json.dumps(data["done"]["analyse"]["site"]["contenu"]))
    steps = [{"titre": "Vous appelez", "texte": "Au moins 48 heures avant."}, {"titre": "Vous passez", "texte": ""}]
    more["sections"].insert(
        1, {"type": "etapes", "menu": "Commander", "titre": "Commander un gâteau", "elements": steps}
    )
    env["coder"].play(retouche=json.dumps(more, ensure_ascii=False))
    out = _next(env, data, "Ajoute une section pour expliquer comment commander un gâteau 48 heures avant")
    assert env["coder"].stages() == ["retouche"]
    page = _files(out["done"]["answer"])["index.html"]
    assert "Commander un gâteau" in page and "48\u00a0heures" in page or "48 heures" in page
    assert out["done"]["analyse"]["origine"]["a_verifier"] == 0
    # Mise en forme : le code change, et la suite ne l'efface pas.
    env["coder"].play(change="C'est arrondi.\n\nfichier : style.css\n<<<<<<< AVANT\n.accroche.photo {\n=======\n"
                      ".tarifs { border-radius: 20px; }\n.accroche.photo {\n>>>>>>> APRÈS")  # fmt: skip
    out = _next(env, out, "Change les arrondis du tableau")
    assert env["coder"].stages() == ["change"]
    assert out["done"]["analyse"]["site"]["retouches"] == ["style.css"]
    env["coder"].play()
    out = _next(env, out, "Règle le site :\n- Photo : petits-pains > four-a-bois")
    files = _files(out["done"]["answer"])
    assert ".tarifs { border-radius: 20px; }" in files["style.css"] and "four-a-bois" in files["index.html"]


def test_site_complet_quand_l_ia_ne_repond_pas(env):  # noqa: F811
    env["coder"].play(contenu=ProviderError("panne"))
    env["usual"].play(question=ProviderError("panne"))
    data, _ = _ask(env, FICHE)
    assert "error" not in data, data.get("error")
    page = _files(data["done"]["answer"])["index.html"]
    assert "Baguette" in page and "150" in page and "depuis 2014" in page
    assert "L'IA n'a pas répondu" in data["done"]["answer"]


def test_demande_libre(env):  # noqa: F811
    env["coder"].play(contenu=json.dumps(CONTENU | {"coordonnees": {
        "nom": "Belle Allure", "activite": "salon de coiffure", "ville": "Porto-Novo", "horaires": "lundi à jeudi"}},
        ensure_ascii=False))  # fmt: skip
    data, _ = _ask(env, "Crée un site pour mon salon de coiffure Belle Allure à Porto-Novo, tél. 01 97 11 22 33")
    assert env["coder"].stages() == ["contenu"] and "01 97 11 22 33" not in env["coder"].calls[0][1]
    known = data["done"]["analyse"]["site"]["description"]
    assert known["name"] == "Belle Allure" and known["phone"] == "01 97 11 22 33"
    assert "hours" not in known  # la demande ne donne pas d'horaires : ceux du modèle sont écartés
    page = _files(data["done"]["answer"])["index.html"]
    assert "9 000" not in page.replace("\u00a0", " ") and "2014" not in page  # chiffres d'une autre entreprise


def _photo(size=(3000, 2000), color=(120, 90, 60)) -> bytes:
    im = Image.new("RGB", size, color)
    exif = Image.Exif()
    exif[0x0112] = 6  # prise de côté
    exif[0x010F] = "Telephone"
    buffer = io.BytesIO()
    im.save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


def test_photos_de_la_personne(env):  # noqa: F811
    c, h = env["client"], env["h"]
    r = c.post("/api/v1/sites/images", headers=h, content=_photo())
    assert r.status_code == 201, r.text
    ref, seen = r.json()["id"], c.get(f"/api/v1/sites/images/{r.json()['id']}", headers=h)
    assert (r.json()["largeur"], r.json()["hauteur"]) == (1067, 1600)  # redressée puis réduite
    assert seen.headers["content-type"] == "image/webp" and b"Telephone" not in seen.content
    assert c.get(f"/api/v1/sites/images/{ref}", headers=env["bob"]["h"]).status_code == 404
    bad = c.post(
        "/api/v1/sites/images", headers=h, files={"fichier": ("x.jpg", b"<svg onload=alert(1)>" * 9, "image/jpeg")}
    )
    assert bad.status_code == 422 and "image lisible" in bad.text
    env["coder"].play(
        contenu=json.dumps(CONTENU | {"accroche": CONTENU["accroche"] | {"photo": ref}}, ensure_ascii=False)
    )
    data, _ = _ask(env, f"{FICHE}\n- Mes photos : la devanture (image {ref})")
    assert f"- {ref} : La devanture [de la personne]" in env["coder"].calls[0][1]
    page = _files(data["done"]["answer"])["index.html"]
    assert f'src="images/{ref}.webp" alt="La devanture"' in page
    z = zipfile.ZipFile(io.BytesIO(_get(env, data["meta"], "fichier", format="zip").content))
    assert z.read(f"site/images/{ref}.webp") == seen.content
    assert c.delete(f"/api/v1/sites/images/{ref}", headers=h).status_code == 204
    assert c.get(f"/api/v1/sites/images/{ref}", headers=h).status_code == 404


def test_dossier_a_mettre_en_ligne(env):  # noqa: F811
    data, _ = _site(env)
    env["coder"].play()
    out = _next(env, data, "Complète le site :\n- adresse du site : www.epis.example\n- courriel : epis@epis.example")
    vue = _get(env, out["meta"], "apercu").json()
    assert [p["id"] for p in vue["photos"]][:1] == ["petits-pains"] and vue["site"]["style"] == "chaleureux"
    assert "Quelques prix" in vue["site"]["textes"] and vue["controle"]["a_faire"] >= 1
    # Aperçu et page partagée : tout est dedans, mentions légales comprises ; rien n'est chargé d'ailleurs.
    run = _get(env, out["meta"], "execution").text
    assert 'data-photo="petits-pains"' in run and 'id="volet-mentions-legales"' in run
    served = _get(env, out["meta"], "fichier", format="html")
    page = served.text
    # Sans « no-transform », un relais comme Cloudflare remplace le courriel par « [email protected] ».
    for r in (served, _get(env, out["meta"], "execution")):
        assert r.headers["cache-control"] == "no-store, no-transform"
    assert "images/" not in page and "polices/" not in page and "data-photo" not in page
    assert 'href="#volet-confidentialite"' in page and "data:font/woff2;base64," in page
    z = zipfile.ZipFile(io.BytesIO(_get(env, out["meta"], "fichier", format="zip").content))
    names = set(z.namelist())
    assert {f"site/{n}" for n in (
        "index.html", "style.css", "script.js", "mentions-legales.html", "confidentialite.html", "404.html",
        "robots.txt", "sitemap.xml", "favicon.ico", "icone-180.png", "site.webmanifest", "partage.jpg",
        "images/petits-pains.webp", "polices/LICENCES.txt")} | {"LISEZMOI.md", "SOURCES.md"} <= names  # fmt: skip
    home = z.read("site/index.html").decode()
    assert '<link rel="canonical" href="https://www.epis.example/">' in home and '"telephone":' in home
    called = {f"site/{x}" for x in re.findall(r'(?:src|href)="((?!https?:|#|tel:|mailto:|data:)[^"#]+)', home)}
    assert called <= names, called - names  # chaque fichier appelé est dans le dossier
    guide = z.read("LISEZMOI.md").decode()
    assert "https://www.epis.example" in guide and "Avant l'ouverture" in guide


def test_phototheque(env):  # noqa: F811
    c, h = env["client"], env["h"]
    options = c.get("/api/v1/sites/options", headers=h).json()
    assert len(options["styles"]) == 5 and options["photos"] >= 100
    found = c.get("/api/v1/sites/photos", params={"sujet": "boulangerie, pain", "limite": 6}, headers=h).json()[
        "photos"
    ]
    assert found and any("pain" in p["alt"].lower() for p in found[:3])
    small = c.get(f"/api/v1/sites/photos/{found[0]['id']}", params={"largeur": 360}, headers=h)
    assert small.headers["content-type"] == "image/webp" and len(small.content) < 40_000
    assert c.get("/api/v1/sites/photos/..%2Fcatalogue", headers=h).status_code == 404
    assert TestClient(create_app(env["state"])).get("/api/v1/sites/photos").status_code == 401


def test_adresse_d_un_site_tire_des_documents(env):  # noqa: F811
    """Le site vient des documents : son adresse, donnée ensuite, sert au téléchargement sans toucher à la page."""
    env["coder"].play(page=PAGE, style=STYLE, script="aucune")
    data, _ = _ask(env, "Crée un site web sur nos contrats de maintenance")
    env["coder"].play()
    out = _next(env, data, "Complète le site :\n- adresse du site : contrats.example")
    names = zipfile.ZipFile(io.BytesIO(_get(env, out["meta"], "fichier", format="zip").content)).namelist()
    assert "site/sitemap.xml" in names
    vue = _get(env, out["meta"], "apercu").json()
    points = {p["id"]: p["etat"] for p in vue["controle"]["points"]}
    assert "site" not in vue and points["adresse_site"] == "bon"


def test_titre_de_la_conversation(env):  # noqa: F811
    data, _ = _site(env)
    r = env["client"].get(f"/api/v1/conversations/{data['meta']['conversation_id']}", headers=env["h"]).json()
    assert r["title"] == "Site : Les Épis d'Akpakpa"
