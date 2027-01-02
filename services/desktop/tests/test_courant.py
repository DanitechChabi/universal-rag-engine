# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Sur batterie, Ragoria garde la batterie ; la personne peut en décider autrement, jusqu'à la réserve (ADR-0151)."""

from __future__ import annotations

import os

from urag_desktop.courant import RESERVE, Courant, Releve, lire


def test_la_reponse_suit_le_cable():
    maintenant = [Releve(True, 80)]
    c = Courant(lambda: maintenant[0])
    assert c.etat() is None and not c.a_garder()
    maintenant[0] = Releve(False, 63)
    assert c.etat() == {"charge": 63, "low": False} and c.a_garder()
    maintenant[0] = Releve(True, 62)
    assert not c.a_garder()


def test_continuer_vaut_pour_cette_coupure_seulement():
    maintenant = [Releve(False, 63)]
    c = Courant(lambda: maintenant[0])
    c.continuer()
    assert not c.a_garder()
    maintenant[0] = Releve(True, 63)  # le courant revient
    assert not c.a_garder()
    maintenant[0] = Releve(False, 90)  # et coupe de nouveau : la question se repose
    assert c.a_garder()


def test_la_reserve_est_gardee_meme_si_la_personne_a_dit_oui():
    maintenant = [Releve(False, RESERVE)]
    c = Courant(lambda: maintenant[0])
    c.continuer()
    assert not c.a_garder()
    maintenant[0] = Releve(False, RESERVE - 1)
    assert c.etat() == {"charge": RESERVE - 1, "low": True}
    maintenant[0] = Releve(False, None)  # une batterie dont Windows ne connaît pas la charge : sa décision vaut
    assert c.etat() is None


def test_dans_le_doute_ragoria_lit_comme_avant(caplog):
    appels = []

    def casse():
        appels.append(1)
        raise OSError("pas de réponse")

    c = Courant(casse)
    assert not c.a_garder() and not c.a_garder()
    assert len(appels) == 1  # dit une fois, pas à chaque page
    assert "alimentation inconnue" in caplog.text


def test_l_alimentation_de_cet_ordinateur_se_lit():
    releve = lire()
    assert isinstance(releve.branche, bool)
    assert releve.charge is None or 0 <= releve.charge <= 100
    if os.name != "nt":
        assert releve == Releve()
