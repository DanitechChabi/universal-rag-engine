#!/bin/sh
# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# Point d'entrée du mode hébergé (ADR-0045).
# - Lancé en root avec le droit de changer d'utilisateur (conteneur Docker classique) : le dossier de
#   données est donné au compte urag, puis le lanceur tourne sous ce compte, sans privilège.
# - Lancé en root SANS ce droit (hébergeur qui exécute l'image dans un espace d'utilisateurs isolé,
#   ex. Altare : « setresgid failed: Operation not permitted ») : le lanceur garde l'identifiant que
#   l'hébergeur lui donne, et PostgreSQL, qui refuse l'identifiant 0, reçoit une petite bibliothèque
#   (pg-sans-root.so) qui le lui présente comme « daemon ». Aucun droit n'est gagné.
# - Lancé sous un autre compte : le dossier doit déjà lui appartenir.
set -eu
DATA=${URAG_DATA_DIR:-/data}
if [ "$(id -u)" = 0 ]; then
  mkdir -p "$DATA"
  if setpriv --reuid=urag --regid=urag --init-groups --inh-caps=-all true 2>/dev/null; then
    chown urag:urag "$DATA"
    chmod 700 "$DATA"
    # Fichiers créés par une version précédente sous un autre compte : repris eux aussi.
    find "$DATA" -xdev ! -user urag -exec chown urag:urag {} + 2>/dev/null || true
    exec setpriv --reuid=urag --regid=urag --init-groups --inh-caps=-all \
      env HOME=/var/lib/urag python -m urag_desktop.hosted
  fi
  echo "Changement d'utilisateur refusé par l'hébergeur : PostgreSQL démarre avec pg-sans-root (ADR-0045)." >&2
  chmod 700 "$DATA" 2>/dev/null || true
  export URAG_PG_PRELOAD=/opt/urag-resources/pg-sans-root.so HOME=/var/lib/urag
fi
exec python -m urag_desktop.hosted
