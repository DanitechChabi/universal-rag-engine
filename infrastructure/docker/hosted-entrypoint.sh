#!/bin/sh
# Point d'entrée du mode hébergé (ADR-0045). Lancé en root : le dossier de données monté par
# l'hébergeur est donné au compte urag, puis le lanceur tourne sous ce compte, sans privilège.
# Lancé directement sous un autre compte : le dossier doit déjà lui appartenir.
set -eu
DATA=${URAG_DATA_DIR:-/data}
if [ "$(id -u)" = 0 ]; then
  mkdir -p "$DATA"
  chown urag:urag "$DATA"
  chmod 700 "$DATA"
  # Fichiers créés par une version précédente sous un autre compte (rare) : repris eux aussi.
  find "$DATA" -xdev ! -user urag -exec chown urag:urag {} + 2>/dev/null || true
  exec setpriv --reuid=urag --regid=urag --init-groups --inh-caps=-all \
    env HOME=/var/lib/urag python -m urag_desktop.hosted
fi
exec python -m urag_desktop.hosted
