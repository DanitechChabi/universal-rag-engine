# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""« Comprendre un papier » (ADR-0090) : courrier, facture, contrat, convocation expliqués en mots simples.

Deux parties qui ne se mélangent pas :

- l'explication, écrite par le modèle à partir du papier seul et citée phrase par phrase (``PAPER_FORM``) ;
- le relevé, établi ici sans aucun modèle : les dates à ne pas rater, les sommes à payer et les signes
  habituels d'arnaque, chacun avec la phrase exacte du papier. Il fonctionne donc hors ligne, donne deux fois
  le même résultat, et ne peut rien inventer.

Le relevé ne dit jamais qu'un papier est vrai ou faux : il montre ce qu'il faut vérifier, et pourquoi.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

PAPER_FORM = (
    "Explique ce papier à une personne qui n'a pas l'habitude des courriers officiels : phrases courtes, mots de "
    "tous les jours, aucun jargon, vouvoiement. Suis ce plan, en sautant une partie quand les extraits n'en disent "
    "rien :\n"
    "« ### En bref » : de qui vient le papier et ce qu'il veut, en deux phrases au plus ;\n"
    "« ### Ce que vous devez faire » : les démarches demandées, en liste numérotée, une action par ligne ;\n"
    "« ### Avant quand » : chaque date ou délai, tel qu'il est écrit ;\n"
    "« ### Combien » : chaque somme, à qui et comment la payer ;\n"
    "« ### Si vous ne faites rien » : seulement ce que le papier annonce ;\n"
    "« ### Mots difficiles » : deux à quatre mots du papier, au format « **mot** : explication simple » (sans "
    "citation, c'est du vocabulaire courant).\n"
    "Chaque information tirée du papier est citée [n]. Si le papier ne demande rien, dis-le dès « En bref » : c'est "
    "ce qui rassure le plus. Ne dis jamais qu'un papier est authentique ou faux."
)

_MONTHS = {
    m: i
    for i, names in enumerate(
        (
            ("janvier", "january", "janv"),
            ("fevrier", "february", "fevr"),
            ("mars", "march"),
            ("avril", "april", "avr"),
            ("mai", "may"),
            ("juin", "june"),
            ("juillet", "july", "juil"),
            ("aout", "august"),
            ("septembre", "september", "sept"),
            ("octobre", "october", "oct"),
            ("novembre", "november", "nov"),
            ("decembre", "december", "dec"),
        ),
        start=1,
    )
    for m in names
}
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE = (
    rf"(?:(?P<j1>\d{{1,2}})(?:er)?\s+(?P<m1>{_MONTH})\.?(?:\s+(?P<a1>\d{{4}}))?"
    r"|(?P<j2>\d{1,2})\s?[/.-]\s?(?P<m2>\d{1,2})\s?[/.-]\s?(?P<a2>\d{4}|\d{2})(?!\d)"
    r"|(?P<a3>20\d{2})-(?P<m3>\d{2})-(?P<j3>\d{2}))"
)
_DATE_RE = re.compile(rf"(?<![\d/.-]){_DATE}")
_DAY_NAME = r"(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\s+"

# Ce qui fait d'une date une échéance : mots placés juste avant elle.
_BEFORE_DATE = re.compile(
    rf"(?:avant le|avant|au plus tard(?: le)?|jusqu'au|jusqu'a|jusque|d'ici(?: le| au)?|"
    rf"(?:date limite|date butoir|dernier delai|delai de rigueur|echeance|date d'echeance|date d'expiration|"
    rf"expiration|fin de validite|date de fin)(?:\s+(?:de|du|des|d'|pour|la|le|les|au)?\s*[\w'-]+){{0,4}}|"
    rf"expire(?:ra)?(?: le)?|(?:a|est) (?:payer|regler|renouveler|retourner|deposer) (?:le|pour le)|"
    rf"payable(?: le)?|prend(?:ra)? fin le|(?:rendez-vous|convoquee?s?|convocation|audience|entretien|"
    rf"se presenter|vous presenter)(?:\s+(?:de|du|des|d'|pour|la|le|a|au|fixee?|est|prevue?)?\s*[\w'-]+){{0,5}}|"
    rf"before|by|no later than|until|due(?: date| on| by)?|deadline|expires?(?: on)?)"
    rf"\s*(?::|=|-)?\s*(?:le\s+)?(?:{_DAY_NAME})?$"
)
_NUMBER_WORDS = {
    "huit": 8,
    "dix": 10,
    "quinze": 15,
    "vingt": 20,
    "trente": 30,
    "soixante": 60,
    "un": 1,
    "deux": 2,
    "trois": 3,
    "six": 6,
}
_DELAY_RE = re.compile(
    r"(?:dans (?:un|le) delai (?:maximum |maximal |de rigueur )?(?:de |d')|dans les|sous(?: un delai de)?|"
    r"delai de (?:paiement|reponse|recours|preavis) (?:de |d'|: ?|est de )|preavis de|within)\s*"
    rf"(?P<n>\d{{1,3}}|{'|'.join(_NUMBER_WORDS)})(?:\s*\([\w\s-]{{1,20}}\))?\s*"
    r"(?P<u>heures?|jours?|semaines?|mois|hours?|days?|weeks?|months?)(?P<suite>[^.;\n]{0,80})"
)

_KINDS: list[tuple[str, str]] = [
    ("rendez_vous", r"rendez-vous|convoqu|convocation|audience|entretien|se presenter|vous presenter|appointment"),
    ("expiration", r"expir|validite|valable|valide jusqu|renouvel|prend(?:ra)? fin"),
    ("resiliation", r"resili|preavis|denonc"),
    ("reponse", r"contest|recours|reclam"),  # « contester cette facture » n'est pas la payer
    (
        "paiement",
        r"pay|paie|regl(?:er|ement)|facture|montant|somme|loyer|cotisation|impot|taxe|echeance|due\b|quittance",
    ),
    ("reponse", r"repon|recours|contest|reclam|retourner|renvoyer|deposer|dossier|inscri|candidat|fournir|transmettre"),
]


@dataclass(frozen=True)
class Deadline:
    """Date à ne pas rater. ``estimated`` : calculée à partir d'un délai, le papier n'écrit pas la date."""

    kind: str
    phrase: str
    date: date | None = None
    days: int | None = None
    estimated: bool = False


@dataclass(frozen=True)
class Amount:
    text: str
    phrase: str


@dataclass(frozen=True)
class Sign:
    """Signe à vérifier : ``strong`` s'il est caractéristique d'une arnaque, sinon simple motif de prudence."""

    code: str
    phrase: str
    strong: bool


def _plain(text: str) -> str:
    """Minuscules sans accents, caractère par caractère : les positions restent celles du texte d'origine."""
    out = []
    for c in text:
        c = {"’": "'", "‘": "'", "\u00a0": " ", "\u202f": " "}.get(c, c)
        base = "".join(x for x in unicodedata.normalize("NFD", c) if unicodedata.category(x) != "Mn").lower()
        out.append(base if len(base) == 1 else c)
    return "".join(out)


# Une ligne qui finit par un de ces mots n'est pas finie, même si la photo a laissé un blanc dessous.
_UNFINISHED = re.compile(
    r"(?<=[ '’](?:de|du|le|la|un|au|et|ou|en))\s*\n\s*(?=[a-zà-ÿ0-9(])"
    r"|(?<=[ '’](?:des|les|une|aux|par|sur|vos|nos|the|for))\s*\n\s*(?=[a-zà-ÿ0-9(])"
    r"|(?<=[ '’](?:pour|avec|dans|sous|with))\s*\n\s*(?=[a-zà-ÿ0-9(])"
    r"|(?<= à)\s*\n\s*(?=[a-zà-ÿ0-9(])"
)


def _flat(text: str) -> str:
    """Une phrase coupée en fin de ligne est recollée ; un paragraphe ou un titre reste séparé."""
    text = re.sub(r"[ \t\u00a0\u202f]+", " ", text)
    text = _UNFINISHED.sub(" ", text)
    return re.sub(r"(?<![.!?:;\n])\n(?=[a-zà-ÿ0-9(])", " ", text)


def _phrase(text: str, start: int, end: int, limit: int = 240) -> str:
    """Phrase du papier qui contient [start, end[, telle qu'elle est écrite."""
    left = max(
        [text.rfind("\n", 0, start) + 1]
        + [m.end() for m in re.finditer(r"[.!?;]\s+(?=[A-ZÀ-Ý«])", text[: start + 1])][-1:]
    )
    after = re.compile(r"[.!?;](?=\s|$)|\n").search(text, end)
    right = after.end() if after else len(text)
    phrase = text[left:right].strip()
    if len(phrase) > limit:
        a = max(0, start - left - limit // 3)
        phrase = ("… " if a else "") + phrase[a : a + limit].strip() + " …"
    return phrase


def _to_date(m: re.Match[str], reference: date | None) -> date | None:
    g = m.groupdict()
    try:
        if g["m1"]:
            month, day = _MONTHS[g["m1"]], int(g["j1"])
            if g["a1"]:
                return date(int(g["a1"]), month, day)
            if reference is None:
                return None
            guess = date(reference.year, month, day)  # « avant le 15 janvier » : le prochain après la lettre
            return guess if guess >= reference else date(reference.year + 1, month, day)
        if g["m2"]:
            year = int(g["a2"])
            return date(year + 2000 if year < 100 else year, int(g["m2"]), int(g["j2"]))
        return date(int(g["a3"]), int(g["m3"]), int(g["j3"]))
    except ValueError:
        return None  # « 45/13/2026 » : ce n'était pas une date


def letter_date(text: str) -> date | None:
    """Date du papier : « Cotonou, le 3 décembre 2026 », « Date : 03/12/2026 » ou « Émis le … », en tête."""
    head = _plain(_flat(text)[:2500])
    m = re.search(
        rf"(?:[a-z-]{{3,}},? le|date(?: d'emission| de facture)?\s*:|emise? le|fait (?:a [\w-]+,? )?le)\s+{_DATE}", head
    )
    return _to_date(m, None) if m else None


def _kind(phrase: str, near: str) -> str:
    for scope in (_plain(near), _plain(phrase)):
        for kind, pattern in _KINDS:
            if re.search(pattern, scope):
                return kind
    return "autre"


def deadlines(text: str, limit: int = 8) -> list[Deadline]:
    """Dates et délais à ne pas rater, dans l'ordre du calendrier, chacun avec sa phrase exacte."""
    text = _flat(text)
    low = _plain(text)
    written = letter_date(text)
    found: list[Deadline] = []
    for m in _DATE_RE.finditer(low):
        trigger = _BEFORE_DATE.search(low[max(0, m.start() - 90) : m.start()])
        if trigger is None or "\n\n" in trigger.group(0):
            continue
        when = _to_date(m, written)
        if when is None:
            continue
        phrase = _phrase(text, m.start(), m.end())
        found.append(Deadline(_kind(phrase, trigger.group(0)), phrase, date=when))
    for m in _DELAY_RE.finditer(low):
        n = int(m["n"]) if m["n"].isdigit() else _NUMBER_WORDS[m["n"]]
        unit = m["u"]
        days = n * (7 if unit.startswith(("sem", "wee")) else 30 if unit.startswith(("mo",)) else 1)
        if unit.startswith(("heu", "hou")):
            days = max(1, round(n / 24))
        phrase = _phrase(text, m.start(), m.end())
        # Un délai compté depuis un évènement à venir (« après la résiliation ») n'a pas de date calculable.
        from_letter = re.search(r"recep|notific|presente|courrier|lettre|date d'emission|receipt", m["suite"])
        when = (
            written + timedelta(days=days) if written and (from_letter or not re.search(r"\w{4}", m["suite"])) else None
        )
        found.append(Deadline(_kind(phrase, m.group(0)), phrase, date=when, days=days, estimated=when is not None))
    unique: dict[tuple, Deadline] = {}
    for d in found:
        unique.setdefault((d.date, d.days) if d.date and not d.days else (d.phrase,), d)
    return sorted(unique.values(), key=lambda d: (d.date is None, d.date or date.max, d.days or 0))[:limit]


_MONEY = r"(?:f\s?\.?cfa|fcfa|xof|xaf|francs? cfa|cfa|€|euros?|eur|\$|dollars?|usd|naira|ngn)"
_AMOUNT_RE = re.compile(
    rf"(?<![\d.,])(?P<v>\d{{1,3}}(?:[ .]\d{{3}})+(?:,\d{{1,2}})?|\d+(?:[.,]\d{{1,2}})?)\s?{_MONEY}(?!\w)"
)
_TO_PAY = re.compile(
    r"a payer|payer|payable|regler|reglement|net a|total|montant|somme|solde|redevable|du pour|penalit|amende|"
    r"loyer|cotisation|frais|caution|facture|impaye|devez|reclam|amount|invoice|pay\b"
)


def amounts(text: str, limit: int = 5) -> list[Amount]:
    """Sommes demandées, avec leur phrase. Les plus nettes d'abord (« net à payer », puis « total »)."""
    text = _flat(text)
    low = _plain(text)
    found: dict[str, tuple[int, int, Amount]] = {}
    for m in _AMOUNT_RE.finditer(low):
        near = _plain(_phrase(text, m.start(), m.end()))
        if not _TO_PAY.search(near):
            continue
        rank = 0 if re.search(r"net a payer|a payer|regler|redevable", near) else 1 if "total" in near else 2
        value = re.sub(r"\s+", " ", text[m.start() : m.end()]).strip()
        item = (rank, m.start(), Amount(value, _phrase(text, m.start(), m.end())))
        key = re.sub(r"\D", "", m["v"])
        if key not in found or item[0] < found[key][0]:
            found[key] = item
    return [a for _, _, a in sorted(found.values(), key=lambda x: x[:2])][:limit]


_ASK = r"(?:envoy|communiqu|transmett|donn|fourni|indiqu|confirm|renseign|saisi|partag|send|provide)"
_OFFICIAL = (
    r"\b(?:ministere|banque|bceao|impots?|tresor public|police|gendarmerie|interpol|europol|ambassade|consulat|"
    r"douanes?|tribunal|cour d'appel|cnss|securite sociale|prefecture|mairie|onu|nations unies|union europeenne|fmi|"
    r"banque mondiale|embassy|bank)\b"
)
_SIGNS: list[tuple[str, bool, re.Pattern[str]]] = [
    (
        "code_secret",
        True,
        re.compile(
            rf"\b{_ASK}\w*\b[^.!?\n]{{0,80}}\b(?:code (?:secret|pin|otp|confidentiel|de confirmation|de validation|"
            rf"recu par sms)|mots? de passe|pin|cryptogramme|cvv|(?:numero|numeros) de (?:votre )?carte|password)\b"
        ),
    ),
    (
        "gain",
        True,
        re.compile(
            r"\b(?:vous avez (?:ete )?(?:gagne|tiree? au sort|selectionnee?)|heureux gagnants?|heureuse gagnante|"
            r"loterie|gros lot|(?:votre|un) heritage (?:de|d'un)|beneficiaire d'(?:un heritage|un don)|"
            r"you (?:have )?won|lottery)\b"
        ),
    ),
    (
        "frais_avance",
        True,
        re.compile(
            r"\bfrais (?:de |d')(?:dossier|deblocage|transfert|notaire|livraison|douane|activation|assurance|"
            r"enregistrement|traitement)\b[^.!?\n]{0,120}\b(?:avant (?:de recevoir|le versement|le virement|toute)|"
            r"pour (?:recevoir|debloquer|liberer|percevoir|beneficier))\b"
            r"|\b(?:pour (?:recevoir|debloquer|percevoir)|avant (?:de recevoir|le versement))\b[^.!?\n]{0,120}"
            r"\bfrais (?:de |d')\w+"
        ),
    ),
    (
        "paiement_insolite",
        True,
        re.compile(
            r"\b(?:western union|money ?gram|ria money|bitcoins?|usdt|crypto\s?monnaies?|coupons? (?:pcs|transcash|"
            r"neosurf|toneo)|(?:recharges?|tickets?) (?:pcs|transcash|neosurf)|cartes? cadeaux?|gift cards?)\b"
        ),
    ),
    (
        "silence",
        True,
        re.compile(
            r"\b(?:n'en parlez? (?:a personne|pas)|ne (?:parlez|dites|divulguez)[^.!?\n]{0,30}(?:personne|proches|"
            r"famille|banque)|garde[rz] (?:cela |ceci |cette affaire |le )?(?:strictement )?(?:secret|confidentiel))\b"
        ),
    ),
    (
        "menace",
        False,
        re.compile(
            r"\b(?:sous (?:24|48|72) ?(?:h|heures)|immediatement|sans delai|dernier avertissement|derniere mise en "
            r"demeure)\b[^.!?\n]{0,140}\b(?:poursuites?|arrestation|emprisonnement|mandat|saisie|bloque\w*|suspend\w*|"
            r"suspension|ferme\w*|cloture\w*)\b"
            r"|\b(?:poursuites?|arrestation|emprisonnement|mandat d'arret|bloque|suspendu)\b[^.!?\n]{0,140}"
            r"\b(?:sous (?:24|48|72) ?(?:h|heures)|immediatement|sans delai)\b"
        ),
    ),
    (
        "numero_mobile",
        False,
        re.compile(
            r"\b(?:mobile money|momo|mtn(?: money)?|moov(?: money)?|orange money|wave|celtiis(?: cash)?|airtel money)\b"
            r"[^.!?\n]{0,60}(?:\+?\d[\d .-]{7,}\d)"
        ),
    ),
    (
        "lien_masque",
        False,
        re.compile(r"\b(?:https?://)?(?:bit\.ly|tinyurl\.com|t\.co|cutt\.ly|is\.gd|goo\.gl|rb\.gy)/\S+"),
    ),
]
_NEVER = re.compile(r"\b(?:ne|n|jamais|never)\b")
_FREE_MAIL = re.compile(r"[\w.+-]+@(?:gmail|yahoo|hotmail|outlook|live|aol|protonmail|mail)\.\w{2,3}(?:\.\w{2})?\b")


def warning_signs(text: str) -> list[Sign]:
    """Signes habituels d'arnaque présents dans le papier, un par sorte, avec la phrase où chacun se trouve."""
    text = _flat(text)
    low = _plain(text)
    found = []
    for code, strong, pattern in _SIGNS:
        m = pattern.search(low)
        if m is None:
            continue
        if code == "code_secret":
            # « Ne communiquez jamais votre code secret » : le conseil d'une vraie banque, pas une demande.
            asked = [x for x in pattern.finditer(low) if not _NEVER.search(low[max(0, x.start() - 40) : x.end()])]
            if not asked:
                continue
            m = asked[0]
        # Une vraie phrase en dit plus qu'un titre : « Vous avez gagné… » plutôt que « LOTERIE ».
        phrases = [_phrase(text, x.start(), x.end()) for x in ([m] if code == "code_secret" else pattern.finditer(low))]
        found.append(Sign(code, next((p for p in phrases if len(p.split()) >= 6), phrases[0]), strong))
    mail = _FREE_MAIL.search(low)
    if mail and re.search(_OFFICIAL, low[:1500]):
        # Le nom d'une administration en tête, une boîte gratuite pour répondre : à vérifier, sans plus.
        found.append(Sign("adresse_gratuite", _phrase(text, mail.start(), mail.end()), True))
    return found


def alert_level(signs: list[Sign]) -> str:
    """« attention » : un signe net ou deux légers ; « verifier » : un signe léger ; « rien » : aucun signe."""
    if any(s.strong for s in signs) or len(signs) >= 2:
        return "attention"
    return "verifier" if signs else "rien"
