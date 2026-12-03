"""Prépare l'instance de démonstration pour les comptes créés depuis le site vitrine (ADR-0037).

Lancé par ``preparer-demo-publique.sh`` (dans l'image de l'application) :

1. connexion de l'administrateur (mot de passe lu dans un fichier ou demandé, jamais en argument) ;
2. groupe « Démonstration » créé s'il manque, et ajouté aux autorisations de chaque espace
   (les autorisations existantes sont conservées) ;
3. compte de service ``site-demo`` (administrateur de l'organisation) créé avec un mot de passe tiré
   au hasard, affiché **une seule fois** pour être collé dans les réglages sensibles de Vercel.
"""

from __future__ import annotations

import argparse
import getpass
import secrets
import string
import sys
from pathlib import Path

import httpx

GROUPE = "Démonstration"
ALPHABET = string.ascii_letters + string.digits


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--url", required=True)
    p.add_argument("--login", help="administrateur de l'organisation (par défaut : celui du fichier, sinon admin)")
    p.add_argument("--password-file", type=Path, help="fichier du premier administrateur (sinon demandé)")
    p.add_argument("--compte", default="site-demo", help="identifiant du compte de service à créer")
    args = p.parse_args()

    c = httpx.Client(base_url=f"{args.url.rstrip('/')}/api/v1", timeout=60, trust_env=False)

    def connexion(mot_de_passe: str) -> dict[str, str] | None:
        r = c.post("/auth/login", json={"login": login, "password": mot_de_passe})
        return {"Authorization": f"Bearer {r.json()['access_token']}"} if r.status_code == 200 else None

    def valeur(lignes: list[str], cle: str) -> str:
        return next((x.split(":", 1)[1].strip() for x in lignes if x.startswith(cle) and ":" in x), "")

    lignes: list[str] = []
    if args.password_file and args.password_file.is_file():
        try:
            lignes = args.password_file.read_text(encoding="utf-8").splitlines()
        except OSError:
            lignes = []  # illisible : le mot de passe sera demandé
    login = args.login or valeur(lignes, "identifiant") or "admin"
    provisoire = valeur(lignes, "mot de passe")
    h = connexion(provisoire) if provisoire else None
    while h is None:
        mot_de_passe = getpass.getpass(f"Mot de passe actuel de « {login} » dans Ragoria : ")
        if not mot_de_passe:
            return 1
        h = connexion(mot_de_passe)
        if h is None:
            print("Connexion refusée, réessayez (Entrée vide pour abandonner).")

    # Groupe « Démonstration »
    groupes = c.get("/groups", headers=h).raise_for_status().json()["items"]
    gid = next((g["id"] for g in groupes if g["name"] == GROUPE), None)
    if gid is None:
        gid = c.post("/groups", headers=h, json={"name": GROUPE}).raise_for_status().json()["id"]
        print(f"groupe « {GROUPE} » créé")
    else:
        print(f"groupe « {GROUPE} » déjà présent")

    # Accès du groupe à chaque espace, en gardant les autorisations existantes
    espaces = c.get("/spaces", headers=h).raise_for_status().json()["items"]
    if not espaces:
        print("Aucun espace : installez d'abord l'essai (essai-codespaces.sh).", file=sys.stderr)
        return 1
    for s in espaces:
        actuelles = [{"principal_type": g["principal_type"], "principal_id": g["principal_id"]} for g in s["grants"]]
        if any(g["principal_type"] == "group" and g["principal_id"] == gid for g in actuelles):
            print(f"espace « {s['name']} » : déjà ouvert à la démonstration")
            continue
        c.put(
            f"/spaces/{s['id']}/grants", headers=h, json=[*actuelles, {"principal_type": "group", "principal_id": gid}]
        ).raise_for_status()
        print(f"espace « {s['name']} » : ouvert à la démonstration")

    # Compte de service
    mot_de_passe = "".join(secrets.choice(ALPHABET) for _ in range(32))
    r = c.post(
        "/users",
        headers=h,
        json={
            "login": args.compte,
            "display_name": "Site vitrine (création des comptes de démonstration)",
            "password": mot_de_passe,
            "roles": ["org_admin"],
        },
    )
    if r.status_code == 409:
        print(
            f"\nLe compte « {args.compte} » existe déjà. Pour en changer le mot de passe : désactivez-le dans "
            f"Administration → Utilisateurs, puis relancez avec un autre nom, par exemple --compte {args.compte}-2.",
            file=sys.stderr,
        )
        return 1
    r.raise_for_status()

    print(
        f"""
Compte de service créé. À coller MAINTENANT dans Vercel (projet « ragoria » → Settings →
Environment Variables), type « Sensitive », environnements Production et Preview :

  RAGORIA_DEMO_SERVICE_LOGIN     {args.compte}
  RAGORIA_DEMO_SERVICE_PASSWORD  {mot_de_passe}

Ce mot de passe ne sera plus jamais affiché. Ne le collez nulle part ailleurs (ni chat, ni Git).
Puis redéployez le projet (Deployments → … → Redeploy) pour qu'il prenne effet.
"""
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
