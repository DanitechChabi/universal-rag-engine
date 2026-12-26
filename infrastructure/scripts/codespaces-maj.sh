#!/bin/sh
# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# Mise à jour automatique de l'essai Codespaces (docs/ESSAI-CODESPACES.md).
#
#   bash infrastructure/scripts/codespaces-maj.sh installer   # une seule fois
#   bash infrastructure/scripts/codespaces-maj.sh maintenant  # mise à jour immédiate, sans attendre
#   bash infrastructure/scripts/codespaces-maj.sh journal     # ce qu'a fait la dernière mise à jour
#   bash infrastructure/scripts/codespaces-maj.sh retirer     # arrêter les mises à jour automatiques
#
# « installer » démarre le service de infrastructure/codespaces/mise-a-jour.yml : Docker le relance
# à chaque démarrage du codespace, et il exécute alors « executer » (ci-dessous) une fois.
# La branche suivie est celle extraite dans le dépôt au moment de la mise à jour.
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
COMPOSE_MAJ="$ROOT/infrastructure/codespaces/mise-a-jour.yml"

compose_maj() {
  donnees="${URAG_ESSAI_DATA:-$HOME/urag-essai}"
  # Créé ici, au nom de l'utilisateur : sinon Docker le créerait au nom de root pour le monter,
  # et l'installation de l'essai ne pourrait plus y écrire.
  mkdir -p "$donnees"
  URAG_DEPOT="$ROOT" URAG_DONNEES="$donnees" docker compose -f "$COMPOSE_MAJ" "$@"
}

executer() {
  # Dans le conteneur de mise à jour (Alpine, root) : git est exécuté sous le propriétaire du
  # dépôt, pour que les fichiers restent modifiables dans l'éditeur.
  echo "== $(date '+%Y-%m-%d %H:%M:%S') : mise à jour de $ROOT"
  apk add -q --no-cache git su-exec >/dev/null || { echo "outils : installation impossible (réseau ?)"; return 1; }
  cd "$ROOT" || return 1
  # docker build lit aussi le dépôt avec git, sous root : sans cela, avertissement « commit information ».
  git config --global --add safe.directory "$ROOT"
  proprio=$(stat -c %u:%g .)
  g() { HOME=/tmp su-exec "$proprio" git -c safe.directory='*' "$@"; }
  branche=$(g rev-parse --abbrev-ref HEAD)
  if g pull --ff-only -q; then
    echo "code : branche $branche à jour ($(g log -1 --format='%h %s'))"
  else
    echo "code : mise à jour impossible (réseau, ou modifications locales sur $branche) ; version actuelle conservée"
  fi
  version=$(g rev-parse HEAD)
  marque=.git/urag-images-construites
  if [ "$(cat "$marque" 2>/dev/null)" = "$version" ] \
    && docker image inspect urag-app:latest urag-web:latest >/dev/null 2>&1; then
    echo "images : déjà à jour"
  else
    echo "images : construction (quelques minutes si le code a changé)"
    # Chaque échec arrête la mise à jour (set -e est sans effet ici : fonction appelée avec ||).
    # shellcheck disable=SC2086
    docker build -q ${URAG_BUILD_ARGS:-} -f infrastructure/docker/app.Dockerfile -t urag-app:latest . >/dev/null \
      || { echo "images : échec de la construction du moteur"; return 1; }
    # shellcheck disable=SC2086
    docker build -q ${URAG_BUILD_ARGS:-} -f infrastructure/docker/web.Dockerfile -t urag-web:latest . >/dev/null \
      || { echo "images : échec de la construction de l'interface"; return 1; }
    echo "$version" > "$marque" && chown "$proprio" "$marque"
    # Les anciennes versions des images, devenues sans nom, rempliraient le disque du codespace.
    docker image prune -f >/dev/null || true
    echo "images : construites"
  fi
  if [ ! -f infrastructure/.env ]; then
    echo "Ragoria n'est pas encore installé (infrastructure/.env absent) : rien à relancer"
    return 0
  fi
  # Dépôts « Mes documents » (ADR-0038) et bibliothèque (ADR-0106), au nom du compte de l'application :
  # sinon Docker les créerait au nom de root et l'application ne pourrait pas y écrire.
  donnees=$(sed -n 's/^URAG_DATA_DIR=//p' infrastructure/.env | tail -n 1)
  if [ -n "$donnees" ]; then  # aussi s'il existe déjà au nom de root (version précédente)
    for d in depots bibliotheque; do
      mkdir -p "$donnees/$d" && chown 10001:10001 "$donnees/$d" && chmod 700 "$donnees/$d"
    done
  fi
  (cd infrastructure && docker compose up -d) >/tmp/compose.log 2>&1 \
    || { tail -n 5 /tmp/compose.log; echo "relance : échec"; return 1; }
  echo "Ragoria relancé ; prochaine mise à jour au prochain démarrage du codespace"
}

case "${1:-}" in
  executer)
    executer || echo "mise à jour interrompue (voir ci-dessus) ; Ragoria garde la version qui tournait"
    # Le service reste en attente jusqu'au prochain démarrage, où Docker le relance.
    exec sleep 2147483647
    ;;
  installer)
    compose_maj up -d --force-recreate
    echo "Mises à jour automatiques en place. Première mise à jour en cours :"
    echo "  bash infrastructure/scripts/codespaces-maj.sh journal"
    ;;
  maintenant)
    compose_maj restart
    echo "Mise à jour lancée : bash infrastructure/scripts/codespaces-maj.sh journal"
    ;;
  journal)
    compose_maj logs --no-log-prefix --tail 40 maj
    ;;
  retirer)
    compose_maj down
    echo "Mises à jour automatiques arrêtées."
    ;;
  *)
    sed -n '2,10p' "$0"
    exit 2
    ;;
esac
