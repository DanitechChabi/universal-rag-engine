# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Offres de l'API publique (ADR-0084) : dates de remise à zéro et choix de l'offre."""

from __future__ import annotations

from datetime import UTC, date, datetime

from urag_core.api_plans import PLANS, month_start, next_month, resolve_plan


class _Row:
    def __init__(self, value):
        self.value = value


class _Conn:
    """Connexion factice : renvoie le réglage api.plan donné (ou rien)."""

    def __init__(self, value=None):
        self._value = value

    def execute(self, *_args, **_kwargs):
        return self

    def first(self):
        return _Row(self._value) if self._value is not None else None


def test_mois_et_remise_a_zero():
    assert month_start(datetime(2026, 12, 19, 23, 59, tzinfo=UTC)) == date(2026, 12, 1)
    assert next_month(datetime(2026, 12, 31, 23, 59, tzinfo=UTC)) == datetime(2027, 1, 1, tzinfo=UTC)
    assert next_month(datetime(2027, 2, 10, tzinfo=UTC)) == datetime(2027, 3, 1, tzinfo=UTC)


def test_offre_par_defaut_licence_et_reglage():
    assert resolve_plan(_Conn()).key == "gratuit"
    assert resolve_plan(_Conn(), ["api:particulier"]).key == "particulier"
    assert resolve_plan(_Conn(), ["api:particulier"]).source == "licence"
    assert resolve_plan(_Conn(), ["autre", "api:inconnue"]).key == "gratuit"
    # Le réglage de l'exploitant passe avant la licence.
    plan = resolve_plan(_Conn({"plan": "particulier"}), ["api:entreprise"])
    assert plan.key == "particulier" and plan.source == "reglage"


def test_valeurs_sur_devis_entreprise_seulement():
    sur_devis = resolve_plan(_Conn({"plan": "entreprise", "monthly_requests": 250000, "per_minute": 300}))
    assert sur_devis.monthly_requests == 250000 and sur_devis.per_minute == 300
    assert sur_devis.max_keys == PLANS["entreprise"].max_keys
    # Ignorées pour une autre offre, et bornées.
    assert resolve_plan(_Conn({"plan": "gratuit", "monthly_requests": 999999})).monthly_requests == 100
    assert resolve_plan(_Conn({"plan": "entreprise", "per_minute": 10**9})).per_minute == PLANS["entreprise"].per_minute
    assert resolve_plan(_Conn({"plan": "entreprise", "monthly_requests": "beaucoup"})).monthly_requests == 50000
