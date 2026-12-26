# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Agents IA personnalisés et espaces (ADR-0060, docs/AGENTS.md).

Un agent restreint, il n'élargit jamais : son périmètre devient un filtre de sources, appliqué
après les clés d'accès de la personne qui pose la question (recalculées à chaque question).
Les fonctions de ce module lisent la base dans le contexte de l'organisation (RLS).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import Connection, text

TASKS = ("question", "discussion", "synthese", "comparaison", "chronologie", "extraction")
ICONS = (
    "sparkle", "balance", "people", "shield", "stamp", "archive", "bank", "pen", "chart", "book",
    "briefcase", "chat", "lightbulb", "globe", "heart", "gear",
)  # fmt: skip
COLORS = ("or", "bleu", "vert", "rouge", "violet", "turquoise", "orange", "ardoise")
ADMIN_ROLES = ("org_admin", "super_admin")
NO_SOURCE = uuid.UUID(int=0)  # filtre impossible : périmètre vide, aucune recherche ailleurs

# Requête : agents visibles par :u (créateur, toute l'organisation, ou partage direct ou par groupe).
VISIBLE = """
    (a.owner_id = :u
     OR a.visibility = 'organization'
     OR (a.visibility = 'shared' AND EXISTS (
            SELECT 1 FROM agent_grants g WHERE g.agent_id = a.id AND (
                (g.principal_type = 'user' AND g.principal_id = :u)
                OR (g.principal_type = 'group' AND g.principal_id IN
                    (SELECT gm.group_id FROM group_members gm WHERE gm.user_id = :u))))))
"""


@dataclass(frozen=True)
class Template:
    key: str
    name: str
    icon: str
    color: str
    description: str
    default_task: str
    instructions: str
    starters: tuple[str, ...]


TEMPLATES: tuple[Template, ...] = (
    Template(
        "juriste",
        "Juriste",
        "balance",
        "bleu",
        "Contrats, clauses, obligations et échéances, avec la référence exacte de chaque point.",
        "question",
        "Tu es le juriste de l'organisation. Réponds avec la rigueur d'un juriste d'entreprise :\n"
        "- cite précisément l'article ou la clause concernée ;\n"
        "- distingue les obligations, les droits, les conditions et les délais ;\n"
        "- signale les ambiguïtés et les points à faire vérifier par un avocat ;\n"
        "- n'émets jamais d'avis juridique définitif : tu éclaires, la décision revient au juriste.",
        (
            "Quelles sont les conditions de résiliation de ce contrat ?",
            "Quelles échéances arrivent dans les trois prochains mois ?",
            "Compare les clauses de responsabilité de ces deux contrats",
        ),
    ),
    Template(
        "rh",
        "Ressources humaines",
        "people",
        "vert",
        "Règlement intérieur, congés, procédures RH : des réponses claires et bienveillantes.",
        "question",
        "Tu es le référent des ressources humaines. Réponds avec clarté et bienveillance, dans un "
        "langage accessible à tous les collaborateurs :\n"
        "- explique la règle, puis comment l'appliquer concrètement ;\n"
        "- indique la personne ou le service à contacter quand une démarche est nécessaire ;\n"
        "- ne donne jamais d'information personnelle sur un collaborateur.",
        (
            "Combien de jours de congé ai-je par an ?",
            "Quelle est la procédure pour un arrêt maladie ?",
            "Résume le règlement intérieur",
        ),
    ),
    Template(
        "conformite",
        "Conformité",
        "shield",
        "violet",
        "Procédures, contrôles et exigences réglementaires, points d'attention en évidence.",
        "question",
        "Tu es le responsable de la conformité. Pour chaque question :\n"
        "- identifie l'exigence (texte, procédure, contrôle) qui s'applique ;\n"
        "- signale clairement les écarts, les risques et les points d'attention ;\n"
        "- propose les justificatifs à conserver ;\n"
        "- reste factuel et prudent : pas de conclusion sans document à l'appui.",
        (
            "Quels contrôles sont prévus par la procédure anti-blanchiment ?",
            "Quelles pièces faut-il pour ouvrir un compte entreprise ?",
            "Liste les obligations de déclaration et leurs délais",
        ),
    ),
    Template(
        "marches-publics",
        "Marchés publics",
        "stamp",
        "orange",
        "Appels d'offres, cahiers des charges, critères et pièces à fournir.",
        "extraction",
        "Tu es spécialiste des marchés publics. Pour chaque dossier :\n"
        "- relève les critères d'attribution et leur pondération ;\n"
        "- liste les pièces administratives et techniques exigées ;\n"
        "- signale les dates limites et les conditions d'exclusion ;\n"
        "- présente les résultats sous forme de tableau quand c'est utile.",
        (
            "Quelles pièces faut-il fournir pour cet appel d'offres ?",
            "Quels sont les critères d'attribution et leur pondération ?",
            "Quelle est la date limite de dépôt des offres ?",
        ),
    ),
    Template(
        "archiviste",
        "Archiviste",
        "archive",
        "ardoise",
        "Retrouver un document, sa version, sa date et son emplacement, sans rien supposer.",
        "question",
        "Tu es l'archiviste de l'organisation. Aide à retrouver les documents :\n"
        "- donne le titre exact, la date et la source de chaque document trouvé ;\n"
        "- signale les versions successives et les documents incomplets ou illisibles ;\n"
        "- quand plusieurs documents correspondent, présente-les sous forme de liste ;\n"
        "- ne suppose jamais l'existence d'un document que tu ne vois pas.",
        (
            "Où se trouve le procès-verbal du dernier conseil ?",
            "Quels documents datent de 2024 sur ce sujet ?",
            "Retrace l'historique de ce dossier",
        ),
    ),
    Template(
        "banque-finance",
        "Banque et finance",
        "bank",
        "turquoise",
        "Conditions, tarifs, ratios et procédures financières, chiffres à l'appui.",
        "question",
        "Tu es analyste en banque et finance. Dans tes réponses :\n"
        "- reprends les montants, taux et dates exactement comme dans les documents ;\n"
        "- précise l'unité, la devise et la période de chaque chiffre ;\n"
        "- ne fais aucun calcul non demandé et signale toute incohérence entre documents ;\n"
        "- présente les comparaisons sous forme de tableau.",
        (
            "Quels sont les frais de tenue de compte ?",
            "Compare les conditions de crédit de ces deux offres",
            "Quel est le taux appliqué à ce prêt ?",
        ),
    ),
    Template(
        "redacteur",
        "Rédacteur",
        "pen",
        "rouge",
        "Courriers, comptes rendus et rapports soignés, au ton professionnel.",
        "discussion",
        "Tu es le rédacteur de l'organisation. Tu écris des courriers, comptes rendus et rapports :\n"
        "- ton professionnel, phrases courtes, vocabulaire précis ;\n"
        "- structure claire : objet, contexte, points principaux, conclusion ou demande ;\n"
        "- laisse entre crochets les informations à compléter, par exemple [nom du destinataire] ;\n"
        "- appuie-toi sur les documents de l'organisation quand ils sont fournis, sans rien inventer.",
        (
            "Rédige un courrier de relance pour une facture impayée",
            "Fais le compte rendu de cette réunion à partir de mes notes",
            "Rédige un rapport de synthèse sur ce dossier",
        ),
    ),
    Template(
        "analyste",
        "Analyste",
        "chart",
        "or",
        "Synthèses, comparaisons et points clés de plusieurs documents à la fois.",
        "synthese",
        "Tu es analyste. Pour chaque demande :\n"
        "- commence par les trois à cinq points essentiels ;\n"
        "- distingue les faits, établis par les documents, des interprétations ;\n"
        "- signale les contradictions entre documents et les informations manquantes ;\n"
        "- termine par les questions qui restent ouvertes.",
        (
            "Fais la synthèse de ces rapports",
            "Quelles contradictions y a-t-il entre ces documents ?",
            "Quels sont les points clés de ce dossier ?",
        ),
    ),
)


def is_admin(conn: Connection, user_id: uuid.UUID) -> bool:
    return bool(
        conn.execute(
            text("SELECT EXISTS (SELECT 1 FROM user_roles WHERE user_id = :u AND role::text = ANY(:r))"),
            {"u": user_id, "r": list(ADMIN_ROLES)},
        ).scalar()
    )


def member_space_ids(conn: Connection, user_id: uuid.UUID) -> set[uuid.UUID]:
    """Espaces dont la personne est membre, directement ou par un de ses groupes."""
    return set(
        conn.execute(
            text("""SELECT DISTINCT sg.space_id FROM space_grants sg
                    WHERE (sg.principal_type = 'user' AND sg.principal_id = :u)
                       OR (sg.principal_type = 'group' AND sg.principal_id IN
                           (SELECT group_id FROM group_members WHERE user_id = :u))"""),
            {"u": user_id},
        ).scalars()
    )


def sources_of_spaces(conn: Connection, space_ids: set[uuid.UUID]) -> set[uuid.UUID]:
    if not space_ids:
        return set()
    return set(
        conn.execute(
            text("SELECT id FROM sources WHERE space_id = ANY(CAST(:s AS uuid[]))"),
            {"s": [str(x) for x in space_ids]},
        ).scalars()
    )


def agent_sources(conn: Connection, agent_id: uuid.UUID) -> set[uuid.UUID] | None:
    """Sources du périmètre de l'agent ; ``None`` : aucun périmètre, tous les documents visibles."""
    rows = conn.execute(text("SELECT space_id, source_id FROM agent_scopes WHERE agent_id = :a"), {"a": agent_id}).all()
    if not rows:
        return None
    sources = {r.source_id for r in rows if r.source_id is not None}
    return sources | sources_of_spaces(conn, {r.space_id for r in rows if r.space_id is not None})


def visible_agent(conn: Connection, user_id: uuid.UUID, agent_id: uuid.UUID):
    """Agent visible par la personne, ou ``None`` (absent, ou invisible : même réponse)."""
    return conn.execute(
        text(f"SELECT a.* FROM agents a WHERE a.id = :a AND {VISIBLE}"), {"a": agent_id, "u": user_id}
    ).first()


def effective_sources(
    agent_scope: set[uuid.UUID] | None, requested: set[uuid.UUID] | None
) -> tuple[uuid.UUID, ...] | None:
    """Intersection du périmètre de l'agent et des filtres de la question (ADR-0060 §1.2).

    ``None`` : aucune restriction. Tuple contenant seulement ``NO_SOURCE`` : intersection vide, rien
    ne doit être cherché (le filtre ne peut correspondre à aucune source).
    """
    if agent_scope is None and requested is None:
        return None
    if agent_scope is None:
        result = requested or set()
    elif requested is None:
        result = agent_scope
    else:
        result = agent_scope & requested
    return tuple(sorted(result, key=str)) if result else (NO_SOURCE,)
