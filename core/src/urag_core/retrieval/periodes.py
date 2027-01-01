# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Questions qui portent sur plusieurs périodes (« à fin juin 2025 et à fin décembre 2025 »).

Une seule recherche ramène surtout les passages de l'une des périodes : les documents périodiques
(notes trimestrielles, rapports annuels) se ressemblent tous. La question est donc décomposée en
une sous-requête par période, chacune sans les autres périodes ni leurs liaisons ; la recherche
fusionne les résultats et garde une place au meilleur passage de chaque période (ADR-0044).
Règles fixes, sans appel au modèle : rien n'est inventé ni envoyé ailleurs.
"""

from __future__ import annotations

import re

_MOIS = (
    "janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|"
    "january|february|march|april|may|june|july|august|september|october|november|december"
)
_RANG = (
    "premier|1er|deuxième|deuxieme|2e|2ème|second|seconde|troisième|troisieme|3e|3ème|quatrième|quatrieme|4e|4ème|"
    "first|third|fourth|1st|2nd|3rd|4th"
)
_PERIODE = rf"(?:(?:{_RANG})\s+(?:trimestre|semestre|quarter|half)(?:\s+(?:de\s+l['’]année|of))?|[TQSH][1-4])"
_BORNE = r"(?:fin|début|debut|mi|end|beginning|start|middle)(?:\s+(?:de\s+|d['’]|of\s+)|-|\s+)"
PERIOD = re.compile(
    # L'année d'une date chiffrée (31/12/2026, 2026-03-01) n'est pas une période.
    rf"\b(?:{_BORNE})?(?:(?:{_MOIS}|{_PERIODE})\s+(?:de\s+)?)?(?<![\d/.])(?<!\d-)(?:19|20)\d{{2}}\b(?![/.-]\d)",
    re.IGNORECASE,
)
_PREP = re.compile(r"(?:\b(?:à|a|au|aux|en|de|du|des|in|at|for|on|by|as\s+of)\s+)$", re.IGNORECASE)
_LIEN_AVANT = re.compile(r"(?:,|\b(?:et|and|ou|or|vs\.?|versus|puis|then|contre)\b)\s*$", re.IGNORECASE)
_LIEN_APRES = re.compile(r"^\s*(?:,|\b(?:et|and|ou|or|vs\.?|versus|puis|then|contre)\b)\s*", re.IGNORECASE)
MAX_PERIODS = 4


def _key(phrase: str) -> str:
    return re.sub(r"\s+", " ", phrase.lower().replace("’", "'")).strip()


def periods_in(query: str) -> list[re.Match[str]]:
    """Périodes citées, sans doublon (la première occurrence de chacune)."""
    seen: dict[str, re.Match[str]] = {}
    for m in PERIOD.finditer(query):
        seen.setdefault(_key(m.group(0)), m)
    return list(seen.values())


def _drop(query: str, start: int, end: int) -> str:
    """Retire une période, sa préposition et une liaison (avant, sinon après)."""
    left, right = query[:start], query[end:]
    prep = _PREP.search(left)
    if prep:
        left = left[: prep.start()]
    link = _LIEN_AVANT.search(left.rstrip())
    if link:
        left = left.rstrip()[: link.start()]
    else:
        after = _LIEN_APRES.match(right)
        if after:
            right = right[after.end() :]
    text = f"{left.rstrip()} {right.lstrip()}".strip()
    return re.sub(r"\s+([.,])", r"\1", re.sub(r"\s{2,}", " ", text))


def sub_queries(query: str) -> list[str]:
    """Une sous-requête par période quand la question en cite plusieurs (2 à 4) ; sinon aucune."""
    found = periods_in(query)
    if not 2 <= len(found) <= MAX_PERIODS:
        return []
    keep_keys = {_key(m.group(0)) for m in found}
    all_spans = [m for m in PERIOD.finditer(query) if _key(m.group(0)) in keep_keys]
    out = []
    for kept in found:
        text = query
        # De droite à gauche : les positions à gauche restent valables.
        for m in sorted(all_spans, key=lambda x: x.start(), reverse=True):
            if _key(m.group(0)) != _key(kept.group(0)):
                text = _drop(text, m.start(), m.end())
        out.append(text)
    return list(dict.fromkeys(out))
