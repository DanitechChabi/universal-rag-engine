# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Outil de l'éditeur : clés de signature et fichiers de licence (cahier des charges §17, ADR-0029).

À utiliser sur le poste de l'éditeur, jamais sur un serveur client. La clé **privée** reste hors du
dépôt (l'outil refuse de l'y écrire) et se sauvegarde comme un secret ; seule la clé publique est
livrée avec le produit (core/src/urag_core/licence_editeur.pub).

    # une fois : paire de clés
    python tools/licences_editeur.py cle --prive ~/secrets/urag-licences.pem \\
        --publique core/src/urag_core/licence_editeur.pub

    # pour chaque client
    python tools/licences_editeur.py emettre --prive ~/secrets/urag-licences.pem \\
        --organisation "Cabinet Exemple" --type server --utilisateurs 30 --sources 5 \\
        --expire 2027-12-31 --sortie licence-cabinet-exemple.json
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "src"))

from urag_core.licensing import TYPES, sign, verify  # noqa: E402


def _outside_repository(path: Path) -> Path:
    path = path.expanduser().resolve()
    if path.is_relative_to(ROOT):
        sys.exit("refusé : la clé privée ne doit jamais se trouver dans le dépôt")
    return path


def cle(args) -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private_path = _outside_repository(Path(args.prive))
    if private_path.exists():
        sys.exit(f"refusé : {private_path} existe déjà (une clé remplacée invaliderait les licences émises)")
    key = Ed25519PrivateKey.generate()
    private_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(
            key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    if args.publique:
        Path(args.publique).write_bytes(public)
    print(f"clé privée : {private_path} (droits 600, à sauvegarder comme un secret)")
    print(public.decode(), end="")


def emettre(args) -> None:
    private_pem = _outside_repository(Path(args.prive)).read_bytes()
    if args.expire:
        date.fromisoformat(args.expire)
    payload = {
        "license_id": args.identifiant or f"URAG-{datetime.now(UTC):%Y%m%d}-{secrets.token_hex(3).upper()}",
        "organization": args.organisation,
        "license_type": args.type,
        "issued_at": datetime.now(UTC).date().isoformat(),
        "expires_at": args.expire,
        "max_users": args.utilisateurs,
        "max_sources": args.sources,
        "features": [x.strip() for x in (args.fonctions or "").split(",") if x.strip()],
    }
    document = sign(payload, private_pem)
    # Contrôle avec la clé publique dérivée : le fichier produit est vérifiable.
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    public = (
        load_pem_private_key(private_pem, password=None)
        .public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    )
    verify(json.dumps(document), public)
    Path(args.sortie).write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"licence {payload['license_id']} pour « {args.organisation} » : {args.sortie}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="commande", required=True)
    c = sub.add_parser("cle", help="créer la paire de clés de l'éditeur (une seule fois)")
    c.add_argument("--prive", required=True, help="fichier de la clé privée, HORS du dépôt")
    c.add_argument("--publique", help="fichier où écrire la clé publique livrée avec le produit")
    c.set_defaults(fonction=cle)
    e = sub.add_parser("emettre", help="émettre un fichier de licence signé")
    e.add_argument("--prive", required=True)
    e.add_argument("--organisation", required=True, help="nom exact de l'organisation du client")
    e.add_argument("--type", required=True, choices=TYPES)
    e.add_argument("--utilisateurs", type=int)
    e.add_argument("--sources", type=int)
    e.add_argument("--expire", help="AAAA-MM-JJ ; absent : sans échéance")
    e.add_argument("--fonctions", help="modules autorisés, séparés par des virgules")
    e.add_argument("--identifiant")
    e.add_argument("--sortie", required=True)
    e.set_defaults(fonction=emettre)
    args = p.parse_args()
    args.fonction(args)


if __name__ == "__main__":
    main()
