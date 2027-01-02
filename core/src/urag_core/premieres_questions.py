# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Les questions auxquelles un papier répond, trouvées sans IA (ADR-0148).

Une personne qui découvre Ragoria ne sait pas quoi lui demander. Un document tout juste lu propose donc deux ou trois
questions, tirées de lui : « Quel est le loyer mensuel ? », « Quelle est la durée du bail ? ». Une question n'est
proposée que si la phrase qui y répond est là : le mot, et la donnée qu'on attend (un montant, une date, une durée). On
sait donc à quelle page elle est, et l'IA reçoit d'abord ce passage-là quand la question est posée (``answering``). Dans
le doute, rien : une question sans réponse serait pire qu'aucune.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .injection import suspicious_reason
from .permissions import AccessScope

log = logging.getLogger(__name__)

VERSION = 1  # à augmenter quand les règles changent : les documents déjà lus retrouvent leurs questions à l'affichage
MOST = 3  # questions par document
ENOUGH = 60  # passages regardés : une trentaine de pages, de quoi trouver sans relire un code entier
SHORT = 24  # passages : au-delà, un texte parle de trop de choses pour qu'une question vague ait une seule réponse
SENTENCE = 420  # signes : au-delà, ce n'est plus une phrase
AT_ONCE = 12  # documents lus par une version d'avant, préparés au même affichage : il ne doit pas attendre

Passage = tuple[str, int | None, int | None, str | None]  # texte, première et dernière page, titre de sa partie
Ask = Callable[[dict[str, str], re.Match[str]], str]  # les mots du document et la phrase trouvée : la question

_LETTERS = (
    r"une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|"
    r"vingt(?:[- ](?:et[- ])?[a-z]+)?|trente|quarante(?:[- ]cinq)?|cinquante|soixante(?:[- ][a-z]+)?|"
    r"quatre[- ]vingts?(?:[- ][a-z]+)?|cent(?:[- ][a-z]+)?"
)
# Chaque répétition est bornée : un fichier piégé ne doit pas pouvoir occuper la lecture.
AMOUNT = (
    r"(?:(?<![\d.,])\d[\d\s.,]{0,24}\)?\s?(?:millions?\s(?:de\s)?|milliards?\s(?:de\s)?)?"
    r"(?:F\s?\.?\s?CFA|FCFA|XOF|francs?|euros?|€|dollars?|\$))"
)
PERCENT = r"(?:\b\d{1,3}(?:[.,]\d{1,3})?\s?(?:%|pour cent))"
DURATION = (
    rf"(?:\b(?:\d{{1,4}}|{_LETTERS})\s?(?:\(\s?\d{{1,4}}\s?\)\s?)?(?:heures?|jours?|semaines?|mois|ans?|années?)\b)"
)
_MONTHS = "janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre"
DATE = rf"(?:\b\d{{1,2}}(?:er)? (?:{_MONTHS}) \d{{4}}|\b\d{{1,2}}[/.]\d{{1,2}}[/.]\d{{4}})"
HOUR = r"(?:\b\d{1,2}\s?(?:h\b|heures?\b))"

# Ce dont parle le document : motif du titre ou des premières lignes, puis du, le, il, ce.
_KINDS = (
    (r"\bbail\b|\bcontrat de location\b", "du bail", "le bail", "il", "ce bail"),
    (r"\bconvention\b", "de la convention", "la convention", "elle", "cette convention"),
    (r"\barrêté\b", "de l'arrêté", "l'arrêté", "il", "cet arrêté"),
    (r"\bdécret\b", "du décret", "le décret", "il", "ce décret"),
    (r"\bloi\b", "de la loi", "la loi", "elle", "cette loi"),
    (r"\brèglement\b", "du règlement", "le règlement", "il", "ce règlement"),
    (r"\baccord\b", "de l'accord", "l'accord", "il", "cet accord"),
    (r"\bmandat\b", "du mandat", "le mandat", "il", "ce mandat"),
    (r"\bcontrat\b", "du contrat", "le contrat", "il", "ce contrat"),
    (r"\brapport\b", "du rapport", "le rapport", "il", "ce rapport"),
    (r"\bprocès-verbal\b|\bPV\b", "du procès-verbal", "le procès-verbal", "il", "ce procès-verbal"),
    (r"\bbordereau\b", "du bordereau", "le bordereau", "il", "ce bordereau"),
    (r"\bnote\b", "de la note", "la note", "elle", "cette note"),
    (r"\bprocédure\b", "de la procédure", "la procédure", "elle", "cette procédure"),
    (r"\bcharte\b", "de la charte", "la charte", "elle", "cette charte"),
)
_OTHER = ("du document", "ce document", "il", "ce texte")
# Ceux-là disent ; un bail, un règlement ou une loi prévoient.
_TELLS = ("ce document", "le rapport", "le procès-verbal", "le bordereau", "la note")

_THINGS = {  # ce qui se termine, ce qui a lieu : le nom et son pronom
    "il": "projet|chantier|mandat|stage|marché|bail|contrat|accord|prêt|abonnement|essai|concours",
    "elle": "convention|licence|garantie|période d'essai|formation|campagne|mission|inscription",
}
_ENDS = r"(?:expire|prend fin|prendra fin|se termine|arrive à (?:échéance|expiration|terme))"
_CASES = (
    "retard|litige|désaccord|maladie|accident|absence|panne|coupure de courant|vol|perte|décès|incendie|résiliation|"
    "rupture|démission|grossesse|sinistre|faute grave|empêchement|force majeure|urgence"
)
_BODIES = (
    r"(?:le conseil(?: (?:communal|municipal|régional|d['’]administration|de discipline|de classe))?|"
    r"la commission|le comité|l['’]assemblée(?: générale)?)"
)
_DECIDES = r"(?:décide|adopte|approuve|attribue|accorde|autorise|rejette|valide|fixe)"


@dataclass(frozen=True)
class Question:
    text: str
    page: int | None = None  # page de la phrase qui répond
    last: int | None = None  # dernière page du passage, s'il en couvre plusieurs
    passage: int = 0  # rang, parmi les passages reçus, de celui qui répond


@dataclass(frozen=True)
class _Rule:
    subject: str  # deux questions sur le même sujet n'en font qu'une
    family: str  # montant, durée, date, personne, règle : les premières proposées sont de familles différentes
    when: re.Pattern[str]
    ask: Ask
    long: bool = False  # assez précise pour un long texte : une loi, un code
    only: re.Pattern[str] | None = None  # sortes de documents où la question a un sens


def _rule(family: str, asks: str, *when: str, subject: str = "", long: bool = False, only: str = "") -> _Rule:
    """Une phrase, précédée de son titre, qui contient chaque motif dans n'importe quel ordre."""
    pattern = re.compile(r"\A" + "".join(f"(?=.*?(?:{w}))" for w in when), re.IGNORECASE | re.DOTALL)
    kinds = re.compile(only, re.IGNORECASE) if only else None
    return _Rule(subject or asks, family, pattern, lambda words, m: asks.format(**words, **_said(m)), long, kinds)


def _said(m: re.Match[str]) -> dict[str, str]:
    """Les mots relevés dans la phrase, en minuscules."""
    return {k: " ".join((v or "").split()).lower().replace("’", "'") for k, v in m.groupdict().items()}


def _ending(_: dict[str, str], m: re.Match[str]) -> str:
    thing = _said(m)["thing"]
    he = "elle" if re.fullmatch(_THINGS["elle"], thing) else "il"
    the = "l'" if thing[0] in "aeéiou" else "la " if he == "elle" else "le "
    return f"Quand {the}{thing} prend-{he} fin ?"


def _handed(_: dict[str, str], m: re.Match[str]) -> str:
    said = _said(m)
    if said["will"] == "seront":
        he = "-elles" if said["done"].endswith("es") else "-ils"
    else:
        he = "-t-elle" if said["the"] == "la" else "-t-il"
    return f"Quand {said['the']} {said['thing']} {said['will']}{he} {said['done']} ?"


def _case(_: dict[str, str], m: re.Match[str]) -> str:
    case = _said(m)["case"]
    of = "d'" if case[0] in "aeéiou" else "de "
    return f"Que se passe-t-il en cas {of}{case} ?"


def _lasting(_: dict[str, str], m: re.Match[str]) -> str:
    thing = _said(m)["thing"]
    of = "de la " if thing == "convention" else "de l'" if thing[0] in "ae" else "du "
    return f"Quelle est la durée {of}{thing} ?"


def _decided(_: dict[str, str], m: re.Match[str]) -> str:
    return f"Qu'a décidé {_said(m)['body']} ?"


def _free(family: str, subject: str, pattern: str, ask: Ask, long: bool = False, only: str = "") -> _Rule:
    """Une question qui reprend un mot de la phrase."""
    kinds = re.compile(only, re.IGNORECASE) if only else None
    return _Rule(subject, family, re.compile(pattern, re.IGNORECASE | re.DOTALL), ask, long, kinds)


_MINUTES = r"procès-verbal|\bPV\b|délibération|compte[- ]rendu|\bdécision\b"
_DEAL = r"\b(?:contrat|convention|crédit|prêt|bail|marché|accord|engagement|offre)\b"
_HELP = (
    "technicien|gardien|médecin|pompiers|police|secours|responsable|standard|service|SAMU|directeur|directrice|"
    "surveillant|pharmacien|infirmi|électricien|plombier|numéro|prestataire"
)
_RENT = rf"(?:{AMOUNT}|mois de loyer)"
_WAGE = r"\b(?:salaire|rémunération)\b"
_TOTAL = r"\b(?:total (?:TTC|à payer|général)|net à payer|montant total)\b"
_AWARD = r"\battribue le marché à|\bmarché est attribué à|\battributaire (?:est|:)"
_PAPERS = (
    r"\bpièces? (?:suivantes|à fournir|à joindre|justificatives)\b|\bprésente une pièce d.identité|"
    r"\bdossier (?:de \w+ )?(?:comprend|est composé)\b"
)
_WEEKLY = r"\bjours? par semaine\b"
_FORCE = r"\b(?:entre(?:ra)? en vigueur|(?:s.applique|applicable) à (?:partir|compter))\b"
_LASTS = (
    r"\b(?P<thing>bail|contrat|convention|mandat|accord|prêt|engagement)\b.{0,60}?"
    rf"\b(?:conclue?|consentie?|signée?|durée)\b.{{0,40}}?{DURATION}"
)
_ENDING = rf"\b(?:le|la|l['’])\s?(?P<thing>{'|'.join(_THINGS.values())})\b.{{0,60}}?\b{_ENDS}\b.{{0,40}}?{DATE}"
_HANDED = (
    r"\b(?P<the>les|le|la) (?P<thing>[a-zà-ÿ-]{3,20}) (?P<will>seront|sera) "
    rf"(?P<done>(?:remis|distribué|publié|versé|payé|affiché|communiqué|livré)(?:es|e|s)?)\b.{{0,60}}?{DATE}"
)
_MEETS = r"\b(?:aura lieu|se tiendra|est (?:fixée|convoquée))\b"
_PLEDGE = r"\ben garantie\b|\ben gage\b|\bhypothèque\b|\bnantissement\b"
_LETTER = r"\b(?:je sollicite|j.ai l.honneur de|nous vous (?:prions|demandons)|je vous prie)\b"
_MISSED = r"\babsences? (?:injustifiées?|non justifiées?|sans motif)\b"
_LATE = r"\bretards? non justifiés?\b|\btout retard\b"
_STEPS_IN = r"\binterven(?:tion|ir)\b|\bintervien(?:t|nent)\b"
_CALLS = rf"\bappel(?:le|er|ez) (?:le\s|la\s|l['’]\s?|les\s)(?:{_HELP})"
_BEFORE = rf"\b(?:avant le|au plus tard le|jusqu.au) {DATE}"

# Du plus parlant au plus général. Chaque motif est cherché dans « titre de la partie — phrase ».
_RULES = (
    _rule("montant", "Quel est le loyer mensuel ?", r"\bloyer mensuel", AMOUNT, subject="loyer", long=True),
    _rule("montant", "Quel est le loyer annuel ?", r"\bloyer annuel", AMOUNT, subject="loyer", long=True),
    _rule("montant", "Quel est le loyer ?", r"\bloyer\b", AMOUNT, subject="loyer", long=True),
    _rule("montant", "Combien coûte la scolarité ?", r"\bscolarité\b", AMOUNT, long=True),
    _rule("montant", "Quel est le salaire minimum ?", r"\bsalaire minimum|\bSMIG\b", AMOUNT, subject="paie", long=True),
    _rule("montant", "Quel est le salaire prévu ?", _WAGE, AMOUNT, subject="paie", only=_DEAL),
    _rule("personne", "Qui a obtenu le marché ?", _AWARD, subject="décision", long=True),
    _rule("montant", "Quel est le montant du prêt ?", rf"\b(?:prête|prêt de|crédit de) {AMOUNT}"),
    _rule("montant", "Quel est le budget ?", r"\bbudget\b", AMOUNT, long=True),
    _rule("montant", "Quel est le prix de vente ?", r"\bprix de vente\b", AMOUNT, subject="prix"),
    _rule("montant", "Quelle redevance faut-il payer ?", r"\bredevance\b", AMOUNT),
    _rule("montant", "Quel est le total à payer ?", _TOTAL, AMOUNT, subject="prix"),
    _rule("montant", "Quel est le prix ?", r"\b(?:prix|forfait|tarif)\b", AMOUNT, subject="prix"),
    _rule("montant", "Quel est le dépôt de garantie ?", r"\bdépôt de garantie\b", _RENT),
    _rule("montant", "À combien s'élève la caution ?", r"\bcaution\b", _RENT),
    _rule("montant", "Quel est le montant de la prime ?", r"\bprime\b", AMOUNT),
    _rule("montant", "Quel est le montant de l'acompte ?", r"\bacompte\b", AMOUNT),
    _rule("montant", "Combien cela coûte-t-il ?", r"\bcoûte(?:nt)?\b", AMOUNT, subject="prix"),
    _rule("montant", "Quel est le montant du financement ?", r"\b(?:finance|subvention|financement)\b", AMOUNT),
    _free("durée", "durée", _LASTS, _lasting),
    _free("date", "fin", _ENDING, _ending),
    _rule("durée", "Quel est le préavis ?", r"\bpréavis\b", DURATION, long=True),
    _rule(
        "durée", "À combien de jours de congé a-t-on droit ?", r"\bcongés?\b", r"\b(?:droit|par an|annuels?)\b",
        r"\bjours?\b", DURATION, long=True,
    ),
    _rule("durée", "Combien de jours de télétravail par semaine ?", r"\btélétravail", _WEEKLY, long=True),
    _rule("date", "Quelle est la date limite ?", r"\bdate limite\b", DATE, subject="limite", long=True),
    _rule("personne", "Quelles pièces faut-il fournir ?", _PAPERS),
    _rule("date", "Quand {ce} entre-t-{il} en vigueur ?", _FORCE, DATE, long=True),
    _free("date", "remise", _HANDED, _handed),
    _rule("date", "Quand a lieu la réunion ?", r"\b(?:réunion|assemblée|séance)\b", _MEETS, DATE),
    _rule("date", "Quand a lieu la prochaine {visit} ?", r"\bprochaine (?P<visit>visite|révision|inspection)\b", DATE),
    _rule("montant", "Quelle pénalité est prévue ?", r"\b(?:pénalités?|majoration)\b", rf"(?:{AMOUNT}|{PERCENT})"),
    _rule("montant", "Quel est le taux d'intérêt ?", r"\btaux\b.{0,40}?\bintérêts?\b", PERCENT, subject="taux"),
    _rule("montant", "Quel est le taux ?", r"\btaux (?:est|annuel|de)\b", PERCENT, subject="taux"),
    _rule("montant", "Quelle amende est prévue ?", r"\bamende\b", AMOUNT),
    _free("règle", "décision", rf"\b(?P<body>{_BODIES})(?![\w'’]).{{0,40}}?\b{_DECIDES}\b", _decided, only=_MINUTES),
    _rule("personne", "Quel service a versé ces documents ?", r"\bservice (?:versant|producteur)\s?:"),
    _rule("date", "Quelles sont les dates extrêmes ?", r"\bdates extrêmes\b"),
    _rule("personne", "Qui était présent ?", r"\b(?:étaient présents|présents\s?:|membres présents)", only=_MINUTES),
    _rule("règle", "Quelle température faut-il respecter ?", r"\btempérature\b", r"\d+\s?°"),
    _rule("règle", "Quelle garantie est demandée ?", _PLEDGE, only=rf"{_DEAL}|{_MINUTES}"),
    _rule("personne", "Qui faut-il appeler ?", _CALLS),
    _rule("règle", "Que manque-t-il ?", r"\bil manque\b"),
    _rule("règle", "Quelles sont les recommandations ?", r"\bnous recommandons\b|\brecommandations?\s?(?::|—)"),
    _rule("règle", "Quels sont les objectifs ?", r"\bobjectifs?\s?(?::|—|\b(?:est|sont)\b)"),
    _rule("règle", "Que demande cette lettre ?", _LETTER),
    _free("règle", "cas", rf"\ben cas (?:de |d['’]\s?)(?P<case>{_CASES})s?\b", _case),
    _rule("règle", "Que se passe-t-il en cas d'absence ?", _MISSED, subject="cas"),
    _rule("règle", "Que se passe-t-il en cas de retard ?", _LATE, subject="cas"),
    _rule("date", "Quels sont les horaires ?", r"\b(?:ouverte?s?|ouvre|ferme|horaires?)\b", HOUR),
    _rule("durée", "En combien de temps se fait l'intervention ?", _STEPS_IN, DURATION, only=_DEAL),
    _rule(
        "durée", "Combien de temps à l'avance faut-il faire la demande ?", r"\bdemandes?\b",
        rf"\bau moins {DURATION} avant\b",
    ),
    _rule("durée", "Quel est le délai ?", r"\bdélai\b", DURATION),
    _rule("règle", "Qu'est-ce qui est obligatoire ?", r"\best obligatoire\b|\bsont obligatoires\b"),
    _rule("règle", "Qu'est-ce qui est interdit ?", r"\b(?:est|sont) (?:strictement |formellement )?interdite?s?\b"),
    _rule("date", "Quelle date limite faut-il respecter ?", _BEFORE, subject="limite"),
)  # fmt: skip
_SIGNED = _rule("date", "De quand date ce document ?", rf"\b(?:fait|signée?)\b.{{0,60}}?\ble (?:\w+di )?{DATE}")

_TABLES = (  # mots attendus dans la première ligne d'un tableau
    ("durée", "Combien de temps faut-il garder ces documents ?", (r"\bDUA\b|\bdurée\b", r"\bsort final\b")),
    ("règle", "Où sont rangés ces dossiers ?", (r"\bcote\b", r"\b(?:emplacement|magasin|travée)\b")),
    ("montant", "Combien a été dépensé ?", (r"\bdépensé|\bréalisé|\bdépenses?\b",)),
    ("montant", "Combien coûte la scolarité ?", (r"\bscolarité\b",)),
    ("montant", "Quels sont les prix ?", (r"\b(?:prix|tarifs?)\b",)),
)

# Un PDF ou un scan ne dit pas ce qui est un titre : seul un numéro en fait foi. Un Word, lui, le dit.
_HEAD = re.compile(
    r"^(?:(?:article|art\.?|section|chapitre|titre|partie|point) (?:[\dIVXLC]{1,5}(?:er|re|e)?|premier|première)"
    r"\s?[.:)–—-]{0,2}\s?|\d{1,2}(?:\.\d{1,2}){0,3}\s?[.)–—-]\s?)(?P<name>[A-ZÀ-Ý][^\n.,;:!?|]{2,44}[^\W\d_])$",
    re.IGNORECASE,
)
_PLAIN = re.compile(
    r"^(?:objet\b.*|préambule|introduction|conclusion|sommaire|table des matières|annexes?\b.*|décision|signatures?|"
    r"définitions?|dispositions?\b.*|autres?\b.*|généralités|vu\b.*|entre les soussignés|considérant\b.*|page\b.*|"
    r"date\b.*|nom\b.*)$",
    re.IGNORECASE,
)
_SENTENCES = re.compile(r"(?<=[.;!?…]) |\n+")


def _same(section: str, title: str) -> bool:
    """Le titre du document, répété en haut de ses pages."""
    a, b = ({w for w in re.findall(r"\w{3,}", x.lower())} for x in (section, title))
    return not a or len(a & b) >= 0.6 * min(len(a), len(b) or 1)


def _words(title: str, start: str) -> dict[str, str]:
    for source in (title, start):
        for pattern, *words in _KINDS:
            if re.search(pattern, source, re.IGNORECASE):
                return dict(zip(("du", "le", "il", "ce"), words, strict=True))
    return dict(zip(("du", "le", "il", "ce"), _OTHER, strict=True))


def _sentences(passages: Iterable[Passage]) -> Iterator[tuple[str, str, dict]]:
    """Chaque phrase avec le titre de sa partie, et où elle est."""
    section = ""
    for rank, (body, first, last, named) in enumerate(passages):
        if "|" in body:  # un tableau : ses cases ne font pas une phrase
            continue
        if named:
            section = _title(named)
        for piece in _SENTENCES.split(body):
            said = " ".join(piece.split())
            if head := _HEAD.match(said):
                section = _title(head["name"])
            elif 20 <= len(said) <= SENTENCE:
                yield section, said, _where(first, last, rank)


def _where(first: int | None, last: int | None, rank: int) -> dict:
    return {"page": first, "last": last if last != first else None, "passage": rank}


def _title(written: str) -> str:
    """« Article 6. Dépôt de garantie » et « 6. DÉPÔT DE GARANTIE » : « Dépôt de garantie »."""
    head = _HEAD.match(" ".join(written.split()))
    name = head["name"] if head else " ".join(written.split())
    if len(name) > 46 or suspicious_reason(name):  # un titre devient une question : il ne doit rien ordonner
        return ""
    return name.capitalize() if name.isupper() else name


def questions(title: str, passages: Iterable[Passage]) -> list[Question]:
    """Au plus ``MOST`` questions dont la réponse est dans ces passages."""
    seen = [p for _, p in zip(range(ENOUGH), passages, strict=False)]
    start = " ".join(f"{title} {' '.join(p[0] for p in seen[:2])[:600]}".split())
    words, brief = _words(title, start), len(seen) <= SHORT
    rules = [(i, x) for i, x in enumerate(_RULES) if (brief or x.long) and (x.only is None or x.only.search(start))]
    found: dict[int, tuple[str, str, Question]] = {}  # rang de la règle → sujet, famille, question
    sections: dict[str, tuple[str, str, Question]] = {}
    asked_there: set[str] = set()  # parties où une question précise a été trouvée
    signed: tuple[str, str, Question] | None = None

    for rank, (body, first, last, _) in enumerate(seen):
        if "|" not in body:
            continue
        head = next((line for line in body.split("\n") if "|" in line), "")
        for i, (family, asks, when) in enumerate(_TABLES):
            if -1 - i not in found and all(re.search(w, head, re.IGNORECASE) for w in when):
                found[-1 - i] = (asks, family, Question(asks, **_where(first, last, rank)))
    for section, said, where in _sentences(seen):
        whole = f"{section} — {said}" if section else said
        known = False
        for i, rule in rules:
            if m := rule.when.search(whole):
                known = True
                if i not in found:
                    found[i] = (rule.subject, rule.family, Question(rule.ask(words, m), **where))
        if signed is None and (m := _SIGNED.when.search(said)):
            signed = (_SIGNED.subject, _SIGNED.family, Question(_SIGNED.ask(words, m), **where))
        if known:
            asked_there.add(section)
        elif brief and section and not _PLAIN.match(section) and not _same(section, title) and len(said) >= 40:
            says = "que dit" if words["le"] in _TELLS else "que prévoit"
            sections.setdefault(section, (section, "partie", Question(f"{section} : {says} {words['le']} ?", **where)))

    parts = [s for name, s in sections.items() if name not in asked_there]
    ranked = [found[i] for i in sorted(found)] + parts[:2] + ([signed] if signed else [])
    chosen: list[tuple[str, str, Question]] = []
    for varied in (True, False):  # d'abord une question par famille, puis de quoi compléter
        for one in ranked:
            subjects, families = {c[0] for c in chosen}, {c[1] for c in chosen}
            if len(chosen) < MOST and one[0] not in subjects and not (varied and one[1] in families):
                chosen.append(one)
    return [q for _, _, q in chosen]


def of_chunks(title: str, chunks: Iterable) -> list[dict]:
    """Les questions d'un document, d'après ses passages (``ChunkDraft`` ou lignes de ``chunks``).

    Un passage qui s'adresse à une IA, ou qui n'est qu'un menu, n'en donne aucune."""
    safe = [c for c in chunks if c.kind != "navigation" and not suspicious_reason(c.text)]
    told = ((c.text, c.page_start, c.page_end, (c.section_path or [None])[-1]) for c in safe)
    return [
        {
            "q": q.text,
            "o": safe[q.passage].ordinal,
            **({"p": q.page} if q.page else {}),
            **({"d": q.last} if q.last else {}),
        }
        for q in questions(title, told)
    ]


def to_keep(title: str, chunks: Iterable) -> str:
    """Ce que la base garde. Une règle qui échoue sur un document étrange ne l'empêche jamais d'être lu."""
    try:
        found = of_chunks(title, chunks)
    except Exception:
        log.exception("questions non trouvées")
        found = []
    return json.dumps({"v": VERSION, "q": found}, ensure_ascii=False)


def _shown(kept: dict | None) -> list[dict]:
    """Ce que l'écran en montre : la question, et la page où se trouve sa réponse."""

    def place(x: dict) -> str | None:
        return None if "p" not in x else f"pages {x['p']}-{x['d']}" if "d" in x else f"page {x['p']}"

    return [{"text": x["q"], "place": place(x)} for x in (kept or {}).get("q", [])]


def offered(conn: Connection, rows: Iterable) -> dict[uuid.UUID, list[dict]]:
    """Les questions à proposer pour des documents que la personne peut lire (``current_version_id``, ``title`` et
    ``questions``). Ceux d'avant l'ADR-0148, ou d'anciennes règles, reçoivent les leurs ici, quelques-uns à la fois."""
    rows = [r for r in rows if r.current_version_id]
    kept = {r.current_version_id: r.questions for r in rows}
    late = [r for r in rows if (r.questions or {}).get("v") != VERSION]
    kept |= _prepare(conn, {r.current_version_id: r.title or "" for r in late[:AT_ONCE]})
    return {version: _shown(q) for version, q in kept.items()}


def answering(conn: Connection, scope: AccessScope, document_id: uuid.UUID, question: str) -> uuid.UUID | None:
    """Le passage qui répond à une question que ce document propose, avec les droits de la personne. Dans un long texte,
    la recherche en trouve d'autres qui lui ressemblent plus : la page annoncée ne serait pas celle de la réponse."""
    if not scope.keys:
        return None
    return conn.execute(
        text("""SELECT c.id FROM document_versions v
                CROSS JOIN LATERAL jsonb_array_elements(v.questions -> 'q') AS q
                JOIN searchable_chunks c ON c.version_id = v.id AND c.ordinal = CAST(q ->> 'o' AS integer)
                WHERE v.document_id = :d AND q ->> 'q' = :q
                  AND urag_doc_visible(c.access_keys, c.deny_keys, CAST(:keys AS text[])) LIMIT 1"""),
        {"d": document_id, "q": question, "keys": list(scope.keys)},
    ).scalar()


def _prepare(conn: Connection, versions: dict[uuid.UUID, str]) -> dict[uuid.UUID, dict]:
    """Questions trouvées dans les passages déjà en base (version → titre du document), puis gardées."""
    if not versions:
        return {}
    rows = conn.execute(
        text("""SELECT version_id, ordinal, text, page_start, page_end, section_path, kind FROM chunks
                WHERE version_id = ANY(CAST(:v AS uuid[])) AND ordinal < :n ORDER BY version_id, ordinal"""),
        {"v": [str(v) for v in versions], "n": ENOUGH},
    ).all()
    out = {}
    for version, title in versions.items():
        kept = to_keep(title, [r for r in rows if r.version_id == version])
        conn.execute(
            text("UPDATE document_versions SET questions = CAST(:q AS jsonb) WHERE id = :v"), {"q": kept, "v": version}
        )
        out[version] = json.loads(kept)
    return out
