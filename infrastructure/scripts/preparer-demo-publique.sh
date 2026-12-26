#!/usr/bin/env bash
# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# Prépare l'essai Codespaces pour la démonstration publique du site vitrine (ADR-0037) :
# groupe « Démonstration » ouvert aux espaces d'essai, compte de service « site-demo ».
#
#   bash infrastructure/scripts/preparer-demo-publique.sh
#
# Le mot de passe du compte de service s'affiche une seule fois : le coller dans les réglages
# sensibles du projet Vercel (voir site/README.md), nulle part ailleurs.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
DATA=${URAG_ESSAI_DATA:-$HOME/urag-essai}
PORT=${URAG_ESSAI_PORT:-8443}
ACCES="$DATA/server/premier-administrateur.txt"

curl -fsS --noproxy "*" "http://127.0.0.1:$PORT/api/v1/admin/health" >/dev/null \
  || { echo "Ragoria ne répond pas sur le port $PORT : installez ou relancez l'essai d'abord." >&2; exit 1; }

# Dépôts « Mes documents » (ADR-0038) et bibliothèque (ADR-0106) au nom du compte de l'application (uid 10001),
# même s'il a été créé au nom de root par une version précédente.
for d in depots bibliotheque; do
  sudo mkdir -p "$DATA/server/$d" && sudo chown 10001:10001 "$DATA/server/$d" && sudo chmod 700 "$DATA/server/$d"
done

args=(--url "http://127.0.0.1:$PORT" "$@")
volumes=(-v "$ROOT/infrastructure/scripts/preparer_demo_publique.py:/tmp/preparer.py:ro")
if sudo test -f "$ACCES"; then
  # Copie lisible par le conteneur, effacée à la sortie (mot de passe provisoire du premier administrateur).
  tmp=$(mktemp)
  trap 'rm -f "$tmp"' EXIT
  sudo cat "$ACCES" > "$tmp"
  volumes+=(-v "$tmp:/tmp/acces.txt:ro")
  args+=(--password-file /tmp/acces.txt)
fi
# Sous l'utilisateur courant : la copie temporaire (mktemp, droits 600) lui appartient.
docker run --rm -it --network host --user "$(id -u):$(id -g)" -e HOME=/tmp "${volumes[@]}" --entrypoint python urag-app:latest /tmp/preparer.py "${args[@]}"
