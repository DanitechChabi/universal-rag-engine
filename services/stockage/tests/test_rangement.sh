#!/usr/bin/env bash
# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# Applique la migration du stockage en ligne (ADR-0102) sur une base neuve, puis l'essaie, compteur simultané compris.
# Usage : PGUSER=postgres ./services/stockage/tests/test_rangement.sh   (superutilisateur requis)
set -euo pipefail
cd "$(dirname "$0")/.."
DB="ragoria_stockage_test_$$"
trap 'dropdb --if-exists "$DB" >/dev/null 2>&1 || true' EXIT
createdb -T template0 -E UTF8 "$DB"
for f in supabase/migrations/*.sql; do psql -X -q -v ON_ERROR_STOP=1 -d "$DB" -f "$f"; done
psql -X -q -t -A -v ON_ERROR_STOP=1 -d "$DB" -f tests/test_rangement.sql 2>&1 | sed -e "s/^psql:[^ ]* NOTICE:  //" | grep -E "OK|ECHEC|ERROR|ERREUR"
seq 40 | xargs -P 8 -I{} psql -X -q -t -A -d "$DB" -c "select rangement.traiter('passerelle', '[{\"op\":\"ajouter\",\"cle\":\"ensemble\",\"fin\":4102444800}]')" >/dev/null
N=$(psql -X -q -t -A -d "$DB" -c "select valeur from rangement.fiches where cle = 'ensemble'")
[ "$N" = 40 ] || { echo "ECHEC compteur simultané : $N au lieu de 40"; exit 1; }
echo "OK  40 ajouts simultanés, 40 comptés"
