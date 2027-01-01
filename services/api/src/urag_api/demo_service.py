# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Compte de service de la démonstration publique, tenu à jour au démarrage (ADR-0037, ADR-0077).

Le site vitrine ouvre les comptes de démonstration en se connectant à Ragoria avec un compte de
service. Sur un hébergeur sans console (Altare), lancer ``preparer-demo-publique.sh`` est impossible :
le mot de passe du compte est alors donné par une variable de l'hébergeur, la même que celle du site
(Vercel), et ce module remet tout en état à chaque démarrage :

- compte ``site-demo`` créé s'il manque, sinon mot de passe aligné, verrou levé, compte réactivé,
  rôle d'administrateur de l'organisation assuré ;
- groupe « Démonstration » créé s'il manque. **Aucun espace existant ne lui est ouvert** : un dossier du
  serveur peut contenir des documents privés (constaté le 23 décembre 2026, ADR-0106). Les accès ouverts par
  les versions précédentes sont retirés une fois ; ensuite, seul un administrateur en ouvre ;
- bibliothèque publique (ADR-0106) préparée et ouverte à ce groupe : des textes officiels et des documents sous
  licence libre, que le visiteur voit et questionne dès son arrivée ;
- « Mes documents » ouvert à 2 documents de 10 Mo si l'administrateur n'a encore rien réglé ;
- partage d'un site par lien ouvert à tous les comptes, dans les mêmes conditions (ADR-0101).

Idempotent : un démarrage sans changement n'écrit rien. Le mot de passe n'est jamais journalisé.
"""

from __future__ import annotations

import json
import secrets

from sqlalchemy import create_engine, text
from urag_core import library
from urag_core.security import PasswordHasher

from .deps import DEMO_GROUP as GROUPE
from .deps import DEMO_MARK as CLOSED

MIN_PASSWORD = 24
UPLOADS = {"enabled": True, "max_documents": 2, "max_size_mb": 10}


def ensure_demo_service(url: str, org_slug: str, login: str, password: str | None) -> dict:
    """Met le compte de service et le groupe de démonstration en état ; renvoie ce qui a changé."""
    # Sans mot de passe (connexion signée par le site, ADR-0077) : un mot de passe tiré au hasard et
    # jamais montré, posé seulement à la création ; le compte ne s'ouvre alors que par signature.
    keep = password is None
    if password is None:
        password = secrets.token_urlsafe(32)
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"mot de passe du compte de service trop court ({MIN_PASSWORD} caractères au moins)")
    hasher = PasswordHasher()
    changes: dict[str, object] = {}
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            org = conn.execute(
                text("SELECT id FROM organizations WHERE slug = :s"), {"s": org_slug}
            ).scalar_one_or_none()
            if org is None:
                raise RuntimeError(f"organisation « {org_slug} » introuvable")

            row = conn.execute(
                text("SELECT id, password_hash, status, failed_logins, locked_until FROM users "
                     "WHERE org_id = :o AND login = :l"),
                {"o": org, "l": login},
            ).first()  # fmt: skip
            if row is None:
                uid = conn.execute(
                    text("""INSERT INTO users (org_id, login, display_name, password_hash)
                            VALUES (:o, :l, 'Site vitrine (création des comptes de démonstration)', :p)
                            RETURNING id"""),
                    {"o": org, "l": login, "p": hasher.hash(password)},
                ).scalar_one()
                changes["compte"] = "créé"
            else:
                uid = row.id
                same = keep or (bool(row.password_hash) and hasher.verify(row.password_hash, password))
                if not same or row.status != "active" or row.failed_logins or row.locked_until:
                    conn.execute(
                        text("""UPDATE users SET password_hash = :p, status = 'active', failed_logins = 0,
                                locked_until = NULL, updated_at = now() WHERE id = :u"""),
                        {"p": row.password_hash if same else hasher.hash(password), "u": uid},
                    )
                    changes["compte"] = "remis en état" if same else "mot de passe aligné"
                    if not same:  # anciennes sessions du compte fermées
                        conn.execute(
                            text("UPDATE sessions SET revoked_at = now() WHERE user_id = :u AND revoked_at IS NULL"),
                            {"u": uid},
                        )
            added = conn.execute(
                text("""INSERT INTO user_roles (org_id, user_id, role) VALUES (:o, :u, 'org_admin')
                        ON CONFLICT DO NOTHING"""),
                {"o": org, "u": uid},
            ).rowcount
            if added:
                changes["role"] = "org_admin"

            gid = conn.execute(
                text("SELECT id FROM groups WHERE org_id = :o AND name = :n"), {"o": org, "n": GROUPE}
            ).scalar_one_or_none()
            if gid is None:
                gid = conn.execute(
                    text("INSERT INTO groups (org_id, name) VALUES (:o, :n) RETURNING id"), {"o": org, "n": GROUPE}
                ).scalar_one()
                changes["groupe"] = "créé"

            # Jusqu'ici, tout espace alimenté par un dossier du serveur était ouvert aux visiteurs à chaque
            # démarrage. Fermé une seule fois : ce qu'un administrateur ouvre ensuite lui appartient.
            first = conn.execute(
                text("""INSERT INTO settings (org_id, key, value) VALUES (:o, :k, '{"ferme": true}'::jsonb)
                        ON CONFLICT DO NOTHING"""),
                {"o": org, "k": CLOSED},
            ).rowcount
            closed = 0
            if first:
                closed = conn.execute(
                    text(
                        "DELETE FROM space_grants WHERE org_id = :o AND principal_type = 'group' AND principal_id = :g"
                    ),
                    {"o": org, "g": gid},
                ).rowcount
            if closed:
                changes["espaces_fermés"] = closed

            # Bibliothèque publique (ADR-0106) : de vrais documents à questionner dès l'ouverture du compte. Retirée
            # par un administrateur, elle ne revient pas ; mise à jour de Ragoria, elle suit le catalogue.
            if library.available() and not library.touched(conn, org):
                library.install(conn, org, "group", gid)
                changes["bibliothèque"] = "préparée"
            elif library.refresh(conn, org) is not None:
                changes["bibliothèque"] = "mise à jour"

            uploads = conn.execute(
                text("""INSERT INTO settings (org_id, key, value) VALUES (:o, 'user_uploads', CAST(:v AS jsonb))
                        ON CONFLICT DO NOTHING"""),
                {"o": org, "v": json.dumps(UPLOADS)},
            ).rowcount
            if uploads:
                changes["mes_documents"] = "ouvert (2 documents de 10 Mo)"

            sharing = conn.execute(
                text("""INSERT INTO settings (org_id, key, value) VALUES (:o, 'sharing', CAST(:v AS jsonb))
                        ON CONFLICT DO NOTHING"""),
                {"o": org, "v": json.dumps({"qui": "tous"})},
            ).rowcount
            if sharing:
                changes["partage_par_lien"] = "ouvert à tous les comptes"

            if changes:
                conn.execute(
                    text("""INSERT INTO audit_log (org_id, actor_user_id, action, details)
                            VALUES (:o, NULL, 'demo.service_account', CAST(:d AS jsonb))"""),
                    {"o": org, "d": json.dumps({"login": login, **changes}, ensure_ascii=False)},
                )
    finally:
        engine.dispose()
    return changes
