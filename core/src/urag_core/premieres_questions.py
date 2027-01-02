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
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import islice

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .injection import suspicious_reason
from .permissions import AccessScope

log = logging.getLogger(__name__)

VERSION = 2  # à augmenter quand les règles changent : les documents déjà lus retrouvent leurs questions à l'affichage
MOST = 3  # questions par document
ENOUGH = 60  # passages relus en entier, une trentaine de pages ; ensuite, seulement ceux où une règle peut s'appliquer
FAR = 2000  # passages : mille pages, au-delà on ne cherche plus
SHORT = 24  # passages : au-delà, un texte parle de trop de choses pour qu'une question vague ait une seule réponse
SENTENCE = 420  # signes : au-delà, ce n'est plus une phrase
AT_ONCE = 12  # documents lus par une version d'avant, préparés au même affichage : il ne doit pas attendre

Passage = tuple[str, int | None, int | None, str | None]  # texte, première et dernière page, titre de sa partie
Words = dict[str, str]  # les mots relevés dans une phrase

_FOLD = str.maketrans("àâäéèêëîïôöùûüçÀÂÄÉÈÊËÎÏÔÖÙÛÜÇœŒæÆ’", "aaaeeeeiioouuucAAAEEEEIIOOUUUCwWwW'")


def _flat(written: str) -> str:
    """Sans accents, signe pour signe : un titre en capitales et un scan les perdent souvent. Les règles s'écrivent avec
    et se comparent sans."""
    return written.translate(_FOLD)


def _pattern(written: str) -> re.Pattern[str]:
    return re.compile(_flat(written), re.IGNORECASE)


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
_NAMED = (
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
_KINDS = tuple((_pattern(pattern), *words) for pattern, *words in _NAMED)
_OTHER = ("du document", "ce document", "il", "ce texte")
# Ceux-là disent ; un bail, un règlement ou une loi prévoient.
_TELLS = ("ce document", "le rapport", "le procès-verbal", "le bordereau", "la note")

# Ce qui se termine, ce qui a lieu, ce qui a un objet.
_ENDING = (
    "projet|chantier|mandat|stage|marché|bail|contrat|accord|prêt|abonnement|essai|concours|convention|licence|garantie|"
    "période d'essai|formation|campagne|mission|inscription"
)
_EVENTS = (
    "réunion|assemblée générale|assemblée|séance|rentrée|cérémonie|formation|audience|soutenance|rencontre|"
    "inauguration|atelier|séminaire|concours|examen"
)
_BOUND = "bail|contrat|convention|mandat|accord|prêt|engagement"
_AIMS = (
    "contrat|convention|accord|arrêté|décret|loi|règlement|marché|bail|charte|procédure|association|société|coopérative|"
    "fondation|groupement|projet|mission|acte uniforme"
)
_FEMININE = (
    "convention|licence|garantie|période d'essai|formation|campagne|mission|inscription|réunion|assemblée générale|"
    "assemblée|séance|rentrée|cérémonie|audience|soutenance|rencontre|inauguration|loi|charte|procédure|association|"
    "société|coopérative|fondation|offre|proposition"
)
_SHE = frozenset(_FEMININE.split("|"))
_ENDS = r"(?:expire|prend fin|prendra fin|se termine|arrive à (?:échéance|expiration|terme))"
_CASES = (
    "retard|litige|désaccord|maladie|accident|absence|panne|coupure de courant|vol|perte|décès|incendie|résiliation|"
    "rupture|démission|grossesse|sinistre|faute grave|empêchement|force majeure|urgence|non-paiement|"
    "défaut de paiement|inondation|fuite|malaise|blessure|doute|erreur|refus"
)
_BODIES = (
    r"(?:le conseil(?: (?:communal|municipal|régional|d['’]administration|de discipline|de classe))?|"
    r"la commission|le comité|l['’]assemblée(?: générale)?)"
)
_DECIDES = r"(?:décide|adopte|approuve|attribue|accorde|autorise|rejette|valide|fixe)"
_DONE = "remis|distribué|publié|versé|payé|affiché|communiqué|livré"
# Comment s'écrivent les mots qu'une question reprend, quand le document en a perdu les accents.
_ACCENTED = (
    *_CASES.split("|"),
    *f"{_ENDING}|{_EVENTS}|{_AIMS}".split("|"),
    *(done + end for done in _DONE.split("|") for end in ("", "e", "s", "es")),
    *("révision", "l'assemblée", "l'assemblée générale", "le conseil régional"),
)
_SPELT = {_flat(word): word for word in _ACCENTED}


def _proper(written: str) -> str:
    """Un mot relevé, en minuscules, avec ses accents."""
    word = " ".join(written.split()).lower().replace("’", "'")
    return _SPELT.get(_flat(word), word)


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
    when: tuple[re.Pattern[str], ...]  # tous dans la même phrase, précédée de son titre, dans n'importe quel ordre
    asks: str  # « {ce} » : le document ; « {what} » : un mot relevé ; « {du thing} » : ce mot et son article
    long: bool = False  # assez précise pour un long texte : une loi, un code
    only: re.Pattern[str] | None = None  # sortes de documents où la question a un sens

    def find(self, said: str, flat: str) -> Words | None:
        """Les mots relevés dans la phrase ; rien si un motif n'y est pas."""
        words: Words = {}
        for pattern in self.when:
            m = pattern.search(flat)
            if m is None:
                return None
            words |= {k: _proper(said[m.start(k) : m.end(k)]) for k in m.groupdict()}
        return words

    def ask(self, kind: Words, words: Words) -> str:
        return _SLOT.sub(lambda m: _form(m[1], words[m[2]]) if m[2] else {**kind, **words}[m[1]], self.asks)


_SLOT = re.compile(r"\{(\w+)(?: (\w+))?\}")


def _form(form: str, word: str) -> str:
    """Le mot relevé avec son article, ou le pronom qui le reprend : « du bail », « cette offre », « elles »."""
    she, vowel = word in _SHE, word[:1] in tuple("aeéiou")
    return {
        "le": ("l'" if vowel else "la " if she else "le ") + word,
        "du": ("de l'" if vowel else "de la " if she else "du ") + word,
        "d": ("d'" if vowel else "de ") + word,
        "ce": ("cette " if she else "cet " if vowel else "ce ") + word,
        "il": "elle" if she else "il",
        "ils": "elles" if word.endswith("es") else "ils",  # remises, affichées
        "elle": "elle" if word == "la" else "il",
    }[form]


def _rule(family: str, asks: str, *when: str, subject: str = "", long: bool = False, only: str = "") -> _Rule:
    return _Rule(subject or asks, family, tuple(map(_pattern, when)), asks, long, _pattern(only) if only else None)


# Un nombre à côté d'un mot n'est le sien que si aucun de ceux-là ne s'interpose : « en cas de retard de loyer, une
# pénalité de 5 000 FCFA » ne dit pas le loyer.
_OTHERS = (
    "pénalité|amende|caution|garantie|major|indemnité|retenue|provision|arriéré|impôt|taxe|frais|honoraire|prime|acompte|"
    "avance|remise|rabais|réduction|dette|intérêt|charges|retard|loyer|salaire|prix|budget|mensualité|dépense|augment|"
    "rendue?|restitu|rembours"
)


def _worth(word: str, value: str) -> tuple[str, str]:
    """Le mot puis sa valeur, sans le mot d'une autre entre les deux ; ou la valeur, « de », le mot. Le mot seul est
    cherché d'abord : la plupart des phrases s'arrêtent là."""
    near = (
        rf"\b(?:{word})\b(?:(?!\b(?:{_OTHERS}))[^|]){{0,110}}?{value}"
        rf"|{value} (?:de |du |d['’]|au titre du |pour la |pour le )(?:{word})\b"
    )
    return rf"\b(?:{word})\b", near


def _without(words: str) -> str:
    return rf"^(?!.*\b(?:{words}))"


_MINUTES = r"procès-verbal|\bPV\b|délibération|compte[- ]rendu|\bdécision\b"
_DEAL = r"\b(?:contrat|convention|crédit|prêt|bail|marché|accord|engagement|offre)\b"
_LETTER = r"\b(?:lettre|courrier|objet ?:|monsieur|madame|messieurs)"
_HELP = (
    "technicien|gardien|médecin|pompiers|police|secours|responsable|standard|service|SAMU|directeur|directrice|"
    "surveillant|pharmacien|infirmi|électricien|plombier|numéro|prestataire"
)
_THE_RENT = "(?<!mois de )(?<!retard de )loyer"
_WAGE = "(?<!sur )(?<!sur le )salaire|rémunération"
_MINIMUM = "salaire minimum[^|.]{0,40}|SMIG"
_RENT = rf"(?:{AMOUNT}|{DURATION} de loyer)"
_TOTAL = r"total (?:TTC|à payer|général)|net à payer|montant total(?= ?:| est| à payer| TTC)"
_AWARD = (
    r"\battribue le marché à|\bmarché est attribué à|\battributaire\s?:|"
    r"\battributaire (?:\w+ ){0,2}est (?:la société|l['’]entreprise|le groupement|le cabinet|M\.|Mme)"
)
_PAPERS = (
    r"\bpièces? (?:à fournir|à joindre|(?:justificatives )?suivantes)\b|\bprésente une pièce d.identité|"
    r"\bdossier (?:de \w+ )?(?:comprend|est composé)\b"
)
_FLAT_RATE = "taux(?: annuel| mensuel| fixe| unique)?"
# « Lorsque le taux est inférieur à 20 % » ne dit pas le taux.
_BOUNDS = "retard|inférieur|supérieur|dépass|excéd|au moins|incapacité|horaire"
_RATE = r"taux (?:\w+ ){0,2}(?:d['’]|des |de l['’])intérêts?"
_BESIDES = (
    "supplémentaires?|en plus|exceptionnel|maternité|paternité|maladie"  # un congé qui s'ajoute n'est pas le congé
)
_WEEKLY = r"\bjours? par semaine\b"
_DAYS = rf"\b(?:\d{{1,3}}|{_LETTERS})\s?(?:\(\s?\d{{1,3}}\s?\)\s?)?jours?\b"
_LEAVE = (
    rf"{_DAYS}(?: ouvrables?| ouvrés?| calendaires?)? (?:de |d['’])congés?\b|"
    rf"\bcongés? (?:annuels?|payés?)\b[^,|]{{0,40}}?{_DAYS}"
)
# Dans un long texte, d'autres que l'employé et le locataire donnent un préavis : un associé, un prestataire, un État.
_LEAVER = r"\b(?:démission|licenci|quitt|départ|agent|salarié|employé|employeur|travailleur|locataire|preneur|bailleur)"
_UNPAID = _without("indemnité")  # « l'indemnité du préavis est majorée de quinze jours »
_YEARLY = r"\b(?:par an|par mois|par année|annuels?)\b"
_NOTICE = rf"\bpréavis\b(?:(?!\bfin\b)[^,|]){{0,45}}?{DURATION}|{DURATION} (?:de |d['’])préavis\b"
_FORCE = r"\ben vigueur\b|\bs.applique\b|\bapplicable\b"
_STARTS = (
    rf"\bentre(?:ra)? en vigueur\b.{{0,25}}?\b(?:le|du|au) {DATE}|"
    rf"\b(?:s.applique|applicable) à (?:partir|compter) du {DATE}"
)
_FROM = rf"\bà (?:compter|partir) du {DATE}.{{0,90}}?\b(?:entre(?:ra)? en vigueur|s.applique|est applicable)\b"
_LASTS = (
    rf"\b(?P<thing>{_BOUND})\b.{{0,60}}?"
    rf"\b(?:(?:conclue?|consentie?|signée?|passée?|accordée?)\b.{{0,25}}?\bpour|durée)\b.{{0,40}}?{DURATION}"
)
_LENGTH = rf"\bdurée (?:du |de la |de l['’]\s?)(?P<thing>{_BOUND})\b.{{0,40}}?{DURATION}"
_VALID = rf"\b(?P<thing>offre|devis|proposition)\b.{{0,30}}?\bvalable\b.{{0,25}}?{DURATION}"
_DUE = (  # quel délai ? celui d'appel, de livraison
    r"délai (?P<what>(?:de |d['’]\s?)(?:paiement|règlement|livraison|recours|appel|opposition|traitement|réponse|"
    r"exécution|rétractation|réclamation|remboursement|dépôt|instruction|réalisation|intervention|prescription|"
    r"conservation|convocation))"
)
_DELAY = rf"\bdélai(?: (?:est|sera|maximum|maximal|prévu|fixé)\b| ?:).{{0,40}}?{DURATION}"
_OVER = rf"\b(?:le|la|l['’])\s?(?P<thing>{_ENDING})\b.{{0,60}}?\b{_ENDS}\b.{{0,40}}?{DATE}"
_ALL = rf"\bles (?P<thing>[a-zà-ÿ-]{{3,20}}) seront (?P<done>(?:{_DONE})(?:es|e|s)?)\b.{{0,60}}?{DATE}"
_ONE = rf"\b(?P<the>le|la) (?P<thing>[a-zà-ÿ-]{{3,20}}) sera (?P<done>(?:{_DONE})e?)\b.{{0,60}}?{DATE}"
_HELD = (
    rf"\b(?:la |le |l['’]\s?)(?P<event>{_EVENTS})\b.{{0,50}}?"
    rf"\b(?:aura lieu|se tiendra|est (?:fixée?|convoquée?|prévue?))\b.{{0,40}}?{DATE}"
)
_NEXT = (
    rf"\bprochaine (?P<visit>visite|révision|inspection|réunion|séance|assemblée|audience|livraison)\b.{{0,60}}?{DATE}"
)
_PLEDGE = r"\ben garantie\b|\ben gage\b|\bhypothèque\b|\bnantissement\b"
_CLOSING = "d.agréer|de croire|de recevoir|de trouver|d.accepter|d.excuser"  # « Je vous prie d'agréer » ne demande rien
_PLEADS = (
    rf"\bje sollicite\b|\b(?:nous vous prions|je vous prie) (?!{_CLOSING})|\b(?:nous vous demandons|je vous demande)\b|"
    r"\bl.honneur de (?:solliciter|(?:vous )?demander|vous prier)\b"
)
_DECIDED = rf"\b(?P<body>{_BODIES})(?![\w'’]).{{0,40}}?\b{_DECIDES}\b"
_CASE = rf"\ben cas (?:de |d['’]\s?)(?P<case>{_CASES})s?\b"
_DO = r"\b(?!avez|pouvez|serez|aurez|chez|assez)[a-z]{3,}ez\b|\bil faut\b"  # appelez, fermez
_MISSED = r"\babsences? (?:injustifiées?|non justifiées?|sans motif)\b"
_LATE = r"\bretards? non justifiés?\b|\btout retard\b"
_COMES = (
    rf"\bintervention\b.{{0,60}}?{DURATION}|\b(?:prestataire|technicien|fournisseur|équipe|entreprise|société|réparateur)\b"
    rf".{{0,40}}?\bintervien(?:t|nent|dra|dront)\b.{{0,40}}?{DURATION}"
)
_CALLS = rf"\bappel(?:le|er|ez) (?:le\s|la\s|l['’]\s?|les\s)(?:{_HELP})"
_BY = r"\b(?:avant|tard|jusqu.au)\b"
_BEFORE = (
    rf"\b(?:avant le|au plus tard le) {DATE}|"
    rf"\b(?:reçue?s?|acceptée?s?|ouvertes?|déposée?s?|inscriptions?|candidatures?|dossiers?)\b.{{0,60}}?"
    rf"\bjusqu.au {DATE}"
)
# « Né avant le 1er janvier 2000 » n'est pas une date à respecter.
_PAST = r"embauch|recrut|née?s?\b|conclu|signé|construi|entrée?s?\b|acquis|délivr|établi|nommé"
_AIM = rf"(?P<what>{_AIMS})\b.{{0,40}}?\ba pour objet\b"
_CHANGED = "réduction|augment"  # du capital
_SEAT = (
    r"\bsiège(?: social)?\b.{0,40}?\best (?:fixé |situé |établi |sis )?(?:à|au)\b|"
    r"\bsiège(?: social)?(?: ?: ?\w|,? (?:sis|situé) (?:à|au)\b)"
)
_GOALS = (
    r"^objectifs?(?: \w+){0,3} —|\bobjectifs?\s?:|\ba pour objectifs?\b|"
    r"\b(?:(?<!dont )l['’]objectif|(?<!dont )les objectifs) (?:\w+ ){0,3}(?:est|sont)\b"
)
_SITTING = (
    "séance|réunion|assemblée|audience|offres|plis|soumissions|débats|cérémonie"  # « la séance est ouverte à 9 h »
)

# Du plus parlant au plus général. Chaque motif est cherché dans « titre de la partie — phrase » ; un mot court passe
# devant un long motif, pour que la plupart des phrases s'arrêtent à lui.
_RULES = (
    _rule("montant", "Quel est le loyer mensuel ?", *_worth("loyer mensuel", AMOUNT), subject="loyer", long=True),
    _rule("montant", "Quel est le loyer annuel ?", *_worth("loyer annuel", AMOUNT), subject="loyer", long=True),
    _rule("montant", "Quel est le loyer ?", *_worth(_THE_RENT, AMOUNT), subject="loyer", long=True),
    _rule("montant", "Combien coûte la scolarité ?", *_worth("scolarité", AMOUNT), long=True),
    _rule("montant", "Quel est le salaire minimum ?", *_worth(_MINIMUM, AMOUNT), subject="paie", long=True),
    _rule("montant", "Quel est le salaire prévu ?", *_worth(_WAGE, AMOUNT), subject="paie", only=_DEAL),
    _rule("personne", "Qui a obtenu le marché ?", _AWARD, subject="décision", long=True),
    _rule("montant", "Quel est le montant du prêt ?", rf"\b(?:prête|prêt de|crédit de) {AMOUNT}"),
    _rule("montant", "Quel est le budget ?", *_worth("budget", AMOUNT), long=True),
    _rule("montant", "Quel est le prix de vente ?", *_worth("prix de vente", AMOUNT), subject="prix"),
    _rule("montant", "Quelle redevance faut-il payer ?", *_worth("redevance", AMOUNT)),
    _rule("montant", "Quel est le total à payer ?", *_worth(_TOTAL, AMOUNT), subject="prix"),
    _rule("montant", "Quel est le prix ?", *_worth("prix|forfait|tarif", AMOUNT), subject="prix"),
    _rule("montant", "Quel est le dépôt de garantie ?", *_worth("dépôt de garantie", _RENT)),
    _rule("montant", "À combien s'élève la caution ?", *_worth("caution", _RENT)),
    _rule("montant", "Quel est le montant de la prime ?", *_worth("prime", AMOUNT)),
    _rule("montant", "Quel est le montant de l'acompte ?", *_worth("acompte", AMOUNT)),
    _rule("montant", "Combien cela coûte-t-il ?", *_worth("coûte(?:nt)?", AMOUNT), subject="prix"),
    _rule("montant", "Quel est le montant du financement ?", *_worth("finance|subvention|financement", AMOUNT)),
    _rule("montant", "Quel est le capital social ?", *_worth("capital(?: social)?", AMOUNT), _without(_CHANGED)),
    _rule("durée", "Quelle est la durée {du thing} ?", r"\b(?:pour|durée)\b", _LASTS, subject="durée"),
    _rule("durée", "Quelle est la durée {du thing} ?", r"\bdurée d", _LENGTH, subject="durée"),
    _rule("date", "Quand {le thing} prend-{il thing} fin ?", _ENDS, _OVER, subject="fin"),
    _rule("durée", "Quel est le préavis ?", r"\bpréavis\b", _NOTICE, _LEAVER, _UNPAID, subject="préavis", long=True),
    _rule("durée", "Quel est le préavis ?", r"\bpréavis\b", _NOTICE, _UNPAID, subject="préavis"),
    _rule("durée", "Combien de temps dure la période d'essai ?", *_worth("période d['’]essai", DURATION)),
    _rule(
        "durée", "À combien de jours de congé a-t-on droit ?", r"\bcongés?\b", _LEAVE, _YEARLY,
        _without(_BESIDES), long=True,
    ),
    _rule("durée", "Combien de jours de télétravail par semaine ?", r"\btélétravail", _WEEKLY, long=True),
    _rule("date", "Quelle est la date limite ?", r"\bdate limite\b", DATE, subject="limite", long=True),
    _rule("personne", "Quelles pièces faut-il fournir ?", _PAPERS),
    _rule("date", "Quand {ce} entre-t-{il} en vigueur ?", _FORCE, rf"{_STARTS}|{_FROM}", long=True),
    _rule("date", "Quand les {thing} seront-{ils done} {done} ?", r"\bseront\b", _ALL, subject="remise"),
    _rule("date", "Quand {the} {thing} sera-t-{elle the} {done} ?", r"\bsera\b", _ONE, subject="remise"),
    _rule("date", "Quand a lieu {le event} ?", r"\blieu\b|\bse tiendra\b|\best ", _HELD, subject="réunion"),
    _rule("date", "Quand a lieu la prochaine {visit} ?", r"\bprochaine\b", _NEXT),
    _rule("montant", "Quelle pénalité est prévue ?", *_worth("pénalités?|majoration", rf"(?:{AMOUNT}|{PERCENT})")),
    _rule("montant", "Quel est le taux d'intérêt ?", *_worth(_RATE, PERCENT), subject="taux"),
    _rule("montant", "Quel est le taux ?", *_worth(_FLAT_RATE, PERCENT), _without(_BOUNDS), subject="taux"),
    _rule("montant", "Quelle amende est prévue ?", *_worth("amende", AMOUNT)),
    _rule("règle", "Qu'a décidé {body} ?", _DECIDED, subject="décision", only=_MINUTES),
    _rule("personne", "Quel service a versé ces documents ?", r"\bservice (?:versant|producteur)\s?:"),
    _rule("date", "Quelles sont les dates extrêmes ?", r"\bdates extrêmes\b"),
    _rule("personne", "Qui était présent ?", r"^(?:.{0,46} — )?étaient présents\b|\bprésents\s?:", only=_MINUTES),
    _rule("règle", "Quelle température faut-il respecter ?", r"\btempérature\b", r"\d+\s?°"),
    _rule("règle", "Quelle garantie est demandée ?", _PLEDGE, only=rf"{_DEAL}|{_MINUTES}"),
    _rule("personne", "Qui faut-il appeler ?", _CALLS),
    _rule("règle", "Que manque-t-il ?", r"\bil manque\b"),
    _rule("règle", "Quelles sont les recommandations ?", r"\bnous recommandons\b|\brecommandations?\s?(?::|—)"),
    _rule("règle", "Quels sont les objectifs ?", _GOALS),
    _rule("règle", "Que demande cette lettre ?", _PLEADS, only=_LETTER),
    _rule("règle", "Que faire en cas {d case} ?", _CASE, _DO, subject="cas"),
    _rule("règle", "Que se passe-t-il en cas {d case} ?", _CASE, subject="cas"),
    _rule("règle", "Que se passe-t-il en cas d'absence ?", _MISSED, subject="cas"),
    _rule("règle", "Que se passe-t-il en cas de retard ?", _LATE, subject="cas"),
    _rule("date", "Quels sont les horaires ?", r"\b(?:ouverte?s?|ouvre|ferme|horaires?)\b", HOUR, _without(_SITTING)),
    _rule("durée", "En combien de temps se fait l'intervention ?", r"\binterv", _COMES, only=_DEAL),
    _rule(
        "durée", "Combien de temps à l'avance faut-il faire la demande ?", r"\bdemandes?\b(?! d.avis)",
        rf"\bau moins {DURATION} avant\b",
    ),
    _rule("durée", "Combien de temps {ce thing} est-{il thing} valable ?", r"\bvalable\b", _VALID),
    _rule("durée", "Quel est le délai {what} ?", r"\bdélai d", rf"\b{_DUE}\b.{{0,60}}?{DURATION}", subject="délai"),
    _rule("durée", "Quel est le délai {what} ?", r"\bdu délai d", rf"{DURATION} du {_DUE}\b", subject="délai"),
    _rule("durée", "Quel est le délai ?", r"\bdélai\b", _DELAY, subject="délai"),
    _rule("lieu", "Où se trouve le siège ?", _SEAT),
    _rule("règle", "Qu'est-ce qui est obligatoire ?", r"\best obligatoire\b|\bsont obligatoires\b"),
    _rule("règle", "Qu'est-ce qui est interdit ?", r"\b(?:est|sont) (?:strictement |formellement )?interdite?s?\b"),
    _rule("règle", "Quel est l'objet {du what} ?", rf"\bprésente? {_AIM}", subject="objet", long=True),
    _rule("règle", "Quel est l'objet {du what} ?", rf"\b{_AIM}", subject="objet"),
    _rule("date", "Quelle date limite faut-il respecter ?", _BY, _BEFORE, _without(_PAST), subject="limite"),
)  # fmt: skip
# La date du document lui-même : celle d'un traité ou d'un contrat qu'il cite serait une fausse réponse.
_ON = rf"\ble (?:\w+di )?{DATE}"
_SIGNED = _rule(
    "date",
    "De quand date ce document ?",
    r"\d{4}",
    rf"^(?:ainsi )?(?:fait|signée?)\b.{{0,60}}?{_ON}|"
    rf"^(?:le |la |l['’])présente? .{{0,40}}?\b(?:signée?|conclue?|établie?)\b.{{0,60}}?{_ON}|"
    rf"^[a-zà-ÿ][a-zà-ÿ' -]{{2,30}}, {_ON}\.?$",
)

# Les mots des règles qui valent pour un long texte : sans l'un d'eux, un passage lointain n'est pas relu.
_LATER = _pattern(
    r"loyer|scolarité|salaire minimum|SMIG|le marché à|attributaire|est attribué|budget|congé|préavis|télétravail|"
    r"date limite|en vigueur|applique à|applicable à|a pour objet|\bfait .{2,40} le \d"
)

_COLUMNS = (  # mots attendus dans la première ligne d'un tableau
    ("durée", "Combien de temps faut-il garder ces documents ?", (r"\bDUA\b|\bdurée\b", r"\bsort final\b")),
    ("règle", "Où sont rangés ces dossiers ?", (r"\bcote\b", r"\b(?:emplacement|magasin|travée)\b")),
    ("montant", "Combien a été dépensé ?", (r"\bdépensé|\bréalisé|\bdépenses?\b",)),
    ("montant", "Combien coûte la scolarité ?", (r"\bscolarité\b",)),
    ("montant", "Quels sont les prix ?", (r"\b(?:prix|tarifs?)\b",)),
)
_TABLES = tuple((family, asks, tuple(map(_pattern, when))) for family, asks, when in _COLUMNS)

# Un PDF ou un scan ne dit pas ce qui est un titre : seul un numéro en fait foi. Un Word, lui, le dit.
_HEAD = _pattern(
    r"^(?:(?:article|art\.?|section|chapitre|titre|partie|point) (?:[\dIVXLC]{1,5}(?:er|re|e)?|premier|première)"
    r"\s?[.:)–—-]{0,2}\s?|\d{1,2}(?:\.\d{1,2}){0,3}\s?[.)–—-]\s?)(?P<name>[a-z][^\n.,;:!?|]{2,44}[a-z])$"
)
_PLAIN = _pattern(
    r"^(?:objet\b.*|préambule|introduction|conclusion|sommaire|table des matières|annexes?\b.*|décision|signatures?|"
    r"définitions?|dispositions?\b.*|autres?\b.*|généralités|vu\b.*|entre les soussignés|considérant\b.*|page\b.*|"
    r"date\b.*|nom\b.*)$"
)
_SENTENCES = re.compile(r"(?<=[.;!?…]) |\n+")
_LABEL = re.compile(r"[^a-zà-ÿ\d:.]+$")  # des capitales, sans chiffre ni point : la tête d'un tableau, pas une phrase


def _same(section: str, title: str) -> bool:
    """Le titre du document, répété en haut de ses pages."""
    a, b = (set(re.findall(r"\w{3,}", _flat(x).lower())) for x in (section, title))
    return not a or len(a & b) >= 0.6 * min(len(a), len(b) or 1)


def _words(title: str, start: str) -> Words:
    for source in (_flat(title), start):
        for pattern, *words in _KINDS:
            if pattern.search(source):
                return dict(zip(("du", "le", "il", "ce"), words, strict=True))
    return dict(zip(("du", "le", "il", "ce"), _OTHER, strict=True))


def _sentences(passages: Iterable[tuple[int, Passage]]) -> Iterator[tuple[str, str, dict]]:
    """Chaque phrase avec le titre de sa partie, et où elle est. Les cases d'un tableau ne font pas une phrase."""
    section, before = "", -1
    for rank, (body, first, last, named) in passages:
        if named or rank != before + 1:  # après un passage sauté, on ne sait plus dans quelle partie on est
            section = _title(named or "")
        before = rank
        for piece in _SENTENCES.split(body):
            said = " ".join(piece.split())
            if "|" in said or len(said) > SENTENCE:
                continue
            if head := _HEAD.match(_flat(said)):
                section = _title(said[head.start("name") : head.end("name")])
            elif len(said) >= (8 if section else 20) and not _LABEL.match(said):  # « Prix », puis « 32 000 000 FCFA. »
                yield section, said, _where(first, last, rank)


def _where(first: int | None, last: int | None, rank: int) -> dict:
    return {"page": first, "last": last if last != first else None, "passage": rank}


def _title(written: str) -> str:
    """« Article 6. Dépôt de garantie » et « 6. DÉPÔT DE GARANTIE » : « Dépôt de garantie »."""
    name = " ".join(written.split())
    if head := _HEAD.match(_flat(name)):
        name = name[head.start("name") : head.end("name")]
    if len(name) > 46 or suspicious_reason(name):  # un titre devient une question : il ne doit rien ordonner
        return ""
    return name.capitalize() if name.isupper() else name


def questions(title: str, passages: Iterable[Passage]) -> list[Question]:
    """Au plus ``MOST`` questions dont la réponse est dans ces passages."""
    read = enumerate(islice(passages, FAR))
    seen = [(rank, p) for rank, p in read if rank < ENOUGH or _LATER.search(_flat(p[0]))]
    start = _flat(" ".join(f"{title} {' '.join(p[0] for _, p in seen[:2])[:600]}".split()))
    words, brief = _words(title, start), len(seen) <= SHORT
    rules = [(i, x) for i, x in enumerate(_RULES) if (brief or x.long) and (x.only is None or x.only.search(start))]
    found: dict[int, tuple[str, str, Question]] = {}  # rang de la règle → sujet, famille, question
    sections: dict[str, tuple[str, str, Question]] = {}
    asked_there: set[str] = set()  # parties où une question précise a été trouvée
    signed: tuple[str, str, Question] | None = None

    for rank, (body, first, last, _) in seen:
        if "|" not in body:
            continue
        head = _flat(next((line for line in body.split("\n") if "|" in line), ""))
        for i, (family, asks, when) in enumerate(_TABLES):
            if -1 - i not in found and all(w.search(head) for w in when):
                found[-1 - i] = (asks, family, Question(asks, **_where(first, last, rank)))
    for section, said, where in _sentences(seen):
        whole = f"{section} — {said}" if section else said
        flat, known = _flat(whole), False
        for i, rule in rules:
            if (told := rule.find(whole, flat)) is not None:
                known = True
                if i not in found:
                    found[i] = (rule.subject, rule.family, Question(rule.ask(words, told), **where))
        if signed is None and _SIGNED.find(said, _flat(said)) is not None:
            signed = (_SIGNED.subject, _SIGNED.family, Question(_SIGNED.ask(words, {}), **where))
        if known:
            asked_there.add(section)
        elif brief and section and not _PLAIN.match(_flat(section)) and not _same(section, title) and len(said) >= 40:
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
        {"v": [str(v) for v in versions], "n": FAR},
    ).all()
    out = {}
    for version, title in versions.items():
        kept = to_keep(title, [r for r in rows if r.version_id == version])
        conn.execute(
            text("UPDATE document_versions SET questions = CAST(:q AS jsonb) WHERE id = :v"), {"q": kept, "v": version}
        )
        out[version] = json.loads(kept)
    return out
