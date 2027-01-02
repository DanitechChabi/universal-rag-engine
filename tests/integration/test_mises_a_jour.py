# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Une version plus récente s'annonce, et ce qui a changé se lit une fois (ADR-0141)."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core import __version__
from urag_core import mises_a_jour as versions
from urag_core.ai import ModelRouter
from urag_core.embeddings import HashingEncoder

from tests.integration.conftest import login, make_state

MDP = "mot de passe admin 2026 assez long"
PROCHAINE = {"version": "9.1.0", "taille": 268_000_000, "sha256": "0" * 64, "date": "2027-06-01",
             "nouveautes": ["Une chose utile.", "  Une\nautre.  ", "", 7]}  # fmt: skip


@pytest.fixture
def poste(database, tmp_path):
    """Un ordinateur sous Windows, et un faux site dont on règle la réponse (``site.dit``)."""
    slug = f"maj-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], slug, slug, f"admin.{slug}", MDP, "Afi", online_ai=False)
    state = make_state(database, tmp_path, HashingEncoder(256), ModelRouter({}, []))
    state.settings = state.settings.model_copy(update={"mode": "desktop"})
    site = SimpleNamespace(dit={"windows": PROCHAINE, "android": {"version": "0.3.2"}}, demandes=[])

    def repond(request: httpx.Request) -> httpx.Response:
        site.demandes.append(request)
        if site.dit is None:
            raise httpx.ConnectError("hors ligne")
        return httpx.Response(200, json=site.dit)

    state.update_transport = httpx.MockTransport(repond)
    engine = create_engine(database["admin_url"])
    client = TestClient(create_app(state))
    yield SimpleNamespace(
        org=ids["org_id"], state=state, client=client, site=site, engine=engine, slug=slug,
        admin=login(client, f"admin.{slug}", MDP),
    )  # fmt: skip
    engine.dispose()


def _vu(p, headers=None) -> dict:
    r = p.client.get("/api/v1/mises-a-jour", headers=headers or p.admin)
    assert r.status_code == 200, r.text
    return r.json()


def _note(p, **change) -> None:
    with p.engine.begin() as c:
        c.execute(
            text("UPDATE settings SET value = value || CAST(:v AS jsonb) WHERE org_id = :o AND key = 'mises_a_jour'"),
            {"v": json.dumps(change), "o": p.org},
        )


def test_une_version_plus_recente_s_annonce_sans_rien_dire_du_poste(poste):
    p = poste
    vu = _vu(p)
    assert vu["version"] == __version__ and vu["suivie"] and vu["prevenir"] and vu["verifie"]
    suivante = vu["suivante"]
    assert suivante["version"] == "9.1.0" and suivante["nouveautes"] == ["Une chose utile.", "Une autre."]
    # L'adresse vient d'ici, jamais du site.
    assert suivante["lien"] == versions.FILE.format("9.1.0") and "ragoria-telechargements" in suivante["lien"]
    [demande] = p.site.demandes
    assert (demande.method, demande.url.path, demande.url.query, demande.read()) == (
        "GET",
        "/api/telechargement",
        b"",
        b"",
    )
    assert "authorization" not in demande.headers and "cookie" not in demande.headers
    assert p.slug not in str(demande.headers) and __version__ not in str(demande.headers.get("user-agent"))
    # Une fois par jour : rien ne repart, et l'annonce reste là sans connexion.
    p.site.dit = None
    assert _vu(p)["suivante"]["version"] == "9.1.0" and len(p.site.demandes) == 1
    _note(p, verifie="2026-01-01T00:00:00+00:00", essaye="2026-01-01T00:00:00+00:00")
    assert _vu(p)["suivante"]["version"] == "9.1.0" and len(p.site.demandes) == 2
    _vu(p)
    assert len(p.site.demandes) == 2  # sans réponse : on attend une heure avant de redemander


@pytest.mark.parametrize(
    "dit",
    [
        {"windows": None, "ferme": True},
        {"windows": {**PROCHAINE, "version": "0.0.1"}},
        {"windows": {**PROCHAINE, "version": __version__}},
        {"windows": {**PROCHAINE, "version": "9.1.0/../../autre"}},
        {"windows": {**PROCHAINE, "version": 9}},
        {"windows": {**PROCHAINE, "taille": "grand"}},
        ["inattendu"],
    ],
)
def test_rien_de_plus_recent_ou_reponse_etrange_rien_ne_s_affiche(poste, dit):
    poste.site.dit = dit
    assert _vu(poste)["suivante"] is None


def test_chercher_soi_meme_et_ne_plus_etre_prevenu(poste):
    p = poste
    p.site.dit = {"windows": None}
    assert _vu(p)["suivante"] is None
    p.site.dit = None
    r = p.client.post("/api/v1/mises-a-jour/verifier", headers=p.admin)
    assert (r.status_code, r.json()["code"]) == (503, "update.unreachable")
    p.site.dit = {"windows": PROCHAINE}
    assert p.client.post("/api/v1/mises-a-jour/verifier", headers=p.admin).json()["suivante"]["version"] == "9.1.0"
    assert p.client.put("/api/v1/mises-a-jour", headers=p.admin, json={"prevenir": False}).json()["prevenir"] is False
    _note(p, verifie=None, essaye=None)
    demandes = len(p.site.demandes)
    assert _vu(p)["prevenir"] is False and len(p.site.demandes) == demandes  # plus aucune demande d'elle-même


def test_ailleurs_que_sur_l_application_windows_personne_ne_demande(poste):
    p = poste
    for change in ({"mode": "server"}, {"store": True}, {"update_site": ""}):
        reglages = p.state.settings
        p.state.settings = reglages.model_copy(update=change)
        vu = _vu(p)
        assert (vu["suivie"], vu["suivante"], vu["verifie"]) == (False, None, None)
        assert p.client.post("/api/v1/mises-a-jour/verifier", headers=p.admin).status_code == 404
        p.state.settings = reglages
    corps = {"login": f"u.{p.slug}", "display_name": "X", "password": MDP, "roles": ["user"]}
    assert p.client.post("/api/v1/users", headers=p.admin, json=corps).status_code == 201
    autre = login(p.client, f"u.{p.slug}", MDP)
    assert _vu(p, autre)["suivie"] is False
    assert p.client.post("/api/v1/mises-a-jour/verifier", headers=autre).status_code == 403
    assert p.site.demandes == []


def test_ce_qui_change_se_lit_apres_une_mise_a_jour_pas_apres_une_installation(poste):
    p = poste
    p.site.dit = {"windows": None}
    assert _vu(p)["nouveautes"] == [] == _vu(p)["nouveautes"]  # installé à neuf : rien n'a changé pour personne
    # Installé il y a longtemps, avec une version qui ne notait rien.
    with p.engine.begin() as c:
        c.execute(text("DELETE FROM settings WHERE org_id = :o AND key = 'mises_a_jour'"), {"o": p.org})
        c.execute(text("UPDATE organizations SET created_at = now() - interval '9 days' WHERE id = :o"), {"o": p.org})
    assert _vu(p)["nouveautes"] == versions.changes() == _vu(p)["nouveautes"]
    _note(p, ici="0.4.9")  # puis une autre mise à jour
    assert _vu(p)["nouveautes"] == versions.changes()
    # Ce qui ne concerne que l'administrateur n'est dit qu'à lui.
    corps = {"login": f"v.{p.slug}", "display_name": "X", "password": MDP, "roles": ["user"]}
    assert p.client.post("/api/v1/users", headers=p.admin, json=corps).status_code == 201
    pour_tous = _vu(p, login(p.client, f"v.{p.slug}", MDP))["nouveautes"]
    assert pour_tous == versions.changes(admin=False) and "Administration" not in " ".join(pour_tous)


def test_chaque_version_dit_ce_qu_elle_apporte():
    points = versions.changes()
    assert 1 <= len(points) <= versions.POINTS, "nouveautes.json : dire ce que cette version apporte"
    for p in points:
        assert p.endswith((".", "?")) and len(p) <= versions.LENGTH
        assert not any(x in p for x in ("—", "!", "ADR", "index")), p
