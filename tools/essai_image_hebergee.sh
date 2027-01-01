#!/usr/bin/env bash
# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# Essai d'une image hébergée avant sa publication (ADR-0109) : elle doit démarrer pour de bon, et repartir après un
# arrêt brutal, dans les limites de l'hébergeur (4 Go de mémoire, 1,25 cœur).
#   tools/essai_image_hebergee.sh <image> [port]
set -euo pipefail
IMAGE=$1
PORT=${2:-8099}
NOM=essai-ragoria-$$
VOLUME=$NOM-donnees
MDP=$(head -c 24 /dev/urandom | base64 | tr -d '/+=')
SITE=$(head -c 24 /dev/urandom | base64 | tr -d '/+=')
trap 'docker rm -f "$NOM" >/dev/null 2>&1 || true; docker volume rm "$VOLUME" >/dev/null 2>&1 || true' EXIT

PIC=0 # mémoire la plus haute vue pendant les attentes, en % de la limite (hors cache de fichiers)
memoire() {
  local m
  m=$(docker stats --no-stream --format '{{.MemPerc}}' "$NOM" 2>/dev/null | tr -dc '0-9.' || true)
  m=${m%.*}
  if [ "${m:-0}" -gt "$PIC" ]; then PIC=$m; fi
}

attendre() { # <secondes> <ce qui est attendu> <commande…>
  local fin=$((SECONDS + $1)) quoi=$2 debut=$SECONDS
  shift 2
  until "$@"; do
    if [ "$(docker inspect -f '{{.State.Running}}' "$NOM")" != true ] || [ $SECONDS -ge $fin ]; then
      echo "ÉCHEC : $quoi" >&2
      docker logs --tail 40 "$NOM" >&2
      return 1
    fi
    memoire
    sleep 2
  done
  echo "$quoi : $((SECONDS - debut)) s"
}
repond() { [ "$(curl -s -m 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/api/v1/me/readable")" = 401 ]; }
# « indexed » ou « indexed_with_warning » (texte lu sur une image) : prêt dans les deux cas.
lus() { [ "$(docker logs "$NOM" 2>&1 | grep -c '"msg": "document .* : indexed')" -ge "$1" ]; }

docker run -d --name "$NOM" --memory 4g --memory-swap 4g --cpus 1.25 -p "127.0.0.1:$PORT:8080" -v "$VOLUME:/data" \
  -e URAG_ADMIN_PASSWORD="$MDP" -e URAG_DEMO=true -e URAG_DEMO_SERVICE_PASSWORD="$SITE" "$IMAGE" >/dev/null
attendre 600 "Premier démarrage, modèles téléchargés" repond

# La bibliothèque publique vient d'Internet : son absence est signalée, elle n'empêche pas de publier.
# Les tableaux de ses PDF passent par le modèle de mise en page (ADR-0116) : c'est le moment le plus gourmand.
attendre 900 "21 documents de la bibliothèque prêts" lus 21 || echo "::warning::bibliothèque publique incomplète pendant l'essai"

docker kill "$NOM" >/dev/null
docker start "$NOM" >/dev/null
attendre 180 "Reprise après un arrêt brutal" repond
# grep lit tout (« -c », pas « -q ») : s'il partait à la première ligne trouvée, « docker logs » coupé en pleine écriture
# échouerait, et « pipefail » ferait passer ce succès pour un échec.
raconte() { [ "$(docker logs "$NOM" 2>&1 | grep -c "arrêt brutal la dernière fois")" -ge 1 ]; }
attendre 20 "Arrêt brutal raconté au démarrage suivant" raconte

docker stop -t 30 "$NOM" >/dev/null
[ "$(docker inspect -f '{{.State.OOMKilled}}' "$NOM")" = false ] || { echo "ÉCHEC : mémoire dépassée" >&2; exit 1; }
echo "Mémoire au plus : $PIC % des 4 Go"
echo "Image vérifiée."
