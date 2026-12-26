# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Outil d'administration : clé maîtresse, migrations, création de l'organisation et de l'administrateur.

Les commandes de base de données utilisent l'URL d'administration
(URAG_ADMIN_DATABASE_URL, propriétaire du schéma), jamais celle de l'application.
"""

from __future__ import annotations

import argparse
import getpass
import os
import re
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from urag_core.ai import online
from urag_core.security import PasswordHasher, SecretBox, generate_master_key, load_master_key

DATABASE_DIR = Path(os.environ.get("URAG_DATABASE_DIR", Path(__file__).resolve().parents[4] / "database"))


def admin_url(args) -> str:
    url = args.admin_url or os.environ.get("URAG_ADMIN_DATABASE_URL")
    if not url:
        sys.exit("URL d'administration manquante (--admin-url ou URAG_ADMIN_DATABASE_URL)")
    return url


def _password(value: str | None, env_name: str | None, prompt: str) -> str:
    """Mot de passe donné, lu dans une variable d'environnement (installation automatique : il
    n'apparaît pas dans la liste des processus), ou demandé."""
    if env_name:
        value = os.environ.get(env_name)
        if not value:
            sys.exit(f"variable {env_name} vide ou absente")
    return value or getpass.getpass(prompt)


def cmd_gen_key(args) -> None:
    generate_master_key(Path(args.path))
    print(f"clé maîtresse créée : {args.path} (à sauvegarder séparément)")


def cmd_migrate(args) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(DATABASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(DATABASE_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", admin_url(args).replace("%", "%%"))
    command.upgrade(cfg, "head")
    print("schéma à jour")


def cmd_app_password(args) -> None:
    password = _password(args.password, args.password_env, "Mot de passe du rôle urag_app : ")
    with create_engine(admin_url(args)).begin() as conn:
        quoted = conn.exec_driver_sql("SELECT quote_literal(%s)", (password,)).scalar_one()
        conn.exec_driver_sql(f"ALTER ROLE urag_app PASSWORD {quoted}")
    print("mot de passe de urag_app défini")


_ROLE_NAME = re.compile(r"^urag_run_[a-z0-9]{6,32}$")


def create_run_role(url: str, role: str, password: str) -> None:
    """Compte de connexion propre à une exécution (tests, mesure), membre de urag_app.

    Il hérite exactement des droits de urag_app et reste soumis à la RLS, sans modifier le
    mot de passe de urag_app, commun à toutes les bases du serveur.
    """
    if not _ROLE_NAME.match(role):
        raise ValueError("nom de rôle invalide")
    with create_engine(url).begin() as conn:
        quoted = conn.exec_driver_sql("SELECT quote_literal(%s)", (password,)).scalar_one()
        conn.exec_driver_sql(
            f"CREATE ROLE {role} LOGIN PASSWORD {quoted} NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE "
            "INHERIT IN ROLE urag_app"
        )


def drop_run_role(url: str, role: str) -> None:
    if not _ROLE_NAME.match(role):
        raise ValueError("nom de rôle invalide")
    with create_engine(url, isolation_level="AUTOCOMMIT").connect() as conn:
        conn.exec_driver_sql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = '{role}'")
        conn.exec_driver_sql(f"DROP ROLE IF EXISTS {role}")


def bootstrap(
    url: str, org_name: str, org_slug: str, login: str, password: str, display_name: str, online_ai: bool = True
) -> dict:
    """Crée l'organisation, sa politique (local uniquement), et le premier administrateur.

    ``online_ai`` : l'IA en ligne d'Archivexa sera activée dès que la passerelle répond (ADR-0035) ;
    jusque-là, et si elle est refusée, l'organisation reste en IA locale."""
    hashed = PasswordHasher().hash(password)
    with create_engine(url).begin() as conn:
        org_id = conn.execute(
            text("INSERT INTO organizations (name, slug) VALUES (:n, :s) RETURNING id"), {"n": org_name, "s": org_slug}
        ).scalar_one()
        conn.execute(text("INSERT INTO ai_policies (org_id) VALUES (:o)"), {"o": org_id})
        user_id = conn.execute(
            text("""INSERT INTO users (org_id, login, display_name, password_hash)
                                       VALUES (:o, :l, :d, :p) RETURNING id"""),
            {"o": org_id, "l": login, "d": display_name, "p": hashed},
        ).scalar_one()
        for role in ("org_admin", "doc_admin", "user"):
            conn.execute(
                text("INSERT INTO user_roles (org_id, user_id, role) VALUES (:o, :u, CAST(:r AS user_role))"),
                {"o": org_id, "u": user_id, "r": role},
            )
        conn.execute(
            text("""INSERT INTO audit_log (org_id, actor_user_id, action, details)
                             VALUES (:o, :u, 'install.bootstrap', '{}'::jsonb)"""),
            {"o": org_id, "u": user_id},
        )
        if online_ai and online.enabled():
            online.mark_pending(conn, org_id)
    return {"org_id": org_id, "user_id": user_id}


def cmd_bootstrap(args) -> None:
    password = _password(args.admin_password, args.admin_password_env, "Mot de passe de l'administrateur : ")
    ids = bootstrap(
        admin_url(args),
        args.org_name,
        args.org_slug,
        args.admin_login,
        password,
        args.admin_name or args.admin_login,
        online_ai=not args.ia_locale,
    )
    print(f"organisation {ids['org_id']} et administrateur {ids['user_id']} créés")


def cmd_online_ai(args) -> None:
    """Active l'IA en ligne d'Archivexa des organisations en attente (à relancer sans risque)."""
    key_file = args.master_key_file or os.environ.get("URAG_MASTER_KEY_FILE")
    if not key_file:
        sys.exit("clé maîtresse manquante (--master-key-file ou URAG_MASTER_KEY_FILE)")
    done = online.activate_pending(create_engine(admin_url(args)), SecretBox(load_master_key(Path(key_file))))
    print(
        f"IA en ligne activée pour {len(done)} organisation(s)"
        if done
        else "rien à activer (ou passerelle injoignable)"
    )


def set_api_plan(url: str, org_slug: str, plan: str | None, **custom: int) -> dict:
    """Offre de l'API publique d'une organisation (ADR-0084), posée par l'exploitant : ``plan`` vide ou
    « aucune » revient à la licence ou à Gratuit ; les valeurs sur devis ne valent que pour Entreprise."""
    import json

    from urag_core.api_plans import LIMITS, PLAN_SETTING, PLANS

    if plan not in (None, "aucune") and plan not in PLANS:
        raise SystemExit(f"offre inconnue : {plan} (gratuit, particulier, entreprise ou aucune)")
    custom = {k: v for k, v in custom.items() if v is not None}
    if custom and plan != "entreprise":
        raise SystemExit("seule l'offre entreprise accepte des quotas sur devis")
    for name, value in custom.items():
        low, high = LIMITS[name]
        if not low <= value <= high:
            raise SystemExit(f"{name} doit être entre {low} et {high}")
    with create_engine(url).begin() as conn:
        org_id = conn.execute(
            text("SELECT id FROM organizations WHERE slug = :s"), {"s": org_slug}
        ).scalar_one_or_none()
        if org_id is None:
            raise SystemExit(f"organisation introuvable : {org_slug}")
        if plan in (None, "aucune"):
            conn.execute(text("DELETE FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": PLAN_SETTING})
        else:
            conn.execute(
                text("""INSERT INTO settings (org_id, key, value) VALUES (:o, :k, CAST(:v AS jsonb))
                        ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()"""),
                {"o": org_id, "k": PLAN_SETTING, "v": json.dumps({"plan": plan, **custom})},
            )
        conn.execute(
            text("""INSERT INTO audit_log (org_id, action, details)
                    VALUES (:o, 'api.plan', CAST(:d AS jsonb))"""),
            {"o": org_id, "d": json.dumps({"offre": plan, "par": "exploitant", **custom})},
        )
    return {"org_id": org_id, "plan": plan, **custom}


def cmd_api_plan(args) -> None:
    done = set_api_plan(
        admin_url(args), args.org_slug, args.offre, monthly_requests=args.requetes_par_mois,
        per_minute=args.appels_par_minute, max_keys=args.cles,
    )  # fmt: skip
    print(f"offre de l'API pour {args.org_slug} : {done['plan']}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="urag-admin")
    p.add_argument("--admin-url")
    sub = p.add_subparsers(required=True)
    s = sub.add_parser("gen-key", help="créer la clé maîtresse des secrets")
    s.add_argument("path")
    s.set_defaults(func=cmd_gen_key)
    sub.add_parser("migrate", help="appliquer les migrations").set_defaults(func=cmd_migrate)
    s = sub.add_parser("app-password", help="définir le mot de passe du rôle urag_app")
    s.add_argument("--password")
    s.add_argument("--password-env", help="nom de la variable d'environnement qui contient le mot de passe")
    s.set_defaults(func=cmd_app_password)
    s = sub.add_parser("bootstrap", help="créer l'organisation et le premier administrateur")
    s.add_argument("--org-name", required=True)
    s.add_argument("--org-slug", required=True)
    s.add_argument("--admin-login", required=True)
    s.add_argument("--admin-name")
    s.add_argument("--admin-password")
    s.add_argument("--admin-password-env", help="nom de la variable d'environnement qui contient le mot de passe")
    s.add_argument("--ia-locale", action="store_true", help="IA locale uniquement (pas d'IA en ligne Archivexa)")
    s.set_defaults(func=cmd_bootstrap)
    s = sub.add_parser("ia-en-ligne", help="activer l'IA en ligne d'Archivexa (organisations en attente)")
    s.add_argument("--master-key-file")
    s.set_defaults(func=cmd_online_ai)
    s = sub.add_parser("offre-api", help="offre de l'API publique d'une organisation (ADR-0084)")
    s.add_argument("org_slug")
    s.add_argument("offre", help="gratuit, particulier, entreprise, ou aucune (licence ou Gratuit)")
    s.add_argument("--requetes-par-mois", type=int)
    s.add_argument("--appels-par-minute", type=int)
    s.add_argument("--cles", type=int)
    s.set_defaults(func=cmd_api_plan)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
