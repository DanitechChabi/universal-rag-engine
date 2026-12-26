#!/usr/bin/env bash
# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# Annonce d'une version (ADR-0052) : écrit site/android/version.json, lu par l'application pour
# proposer la mise à jour. Les nouveautés viennent de nouveautes.txt (une par ligne, 8 au plus).
#   ANDROID_HOME=… ./apps/android/annonce.sh build/ragoria.apk [adresse de l'APK]
# Sans adresse : l'APK du site, avec ?v=<code> pour ne jamais servir une ancienne copie en cache.
set -euo pipefail
cd "$(dirname "$0")"
APK="${1:?APK signé attendu}"
AAPT2="${ANDROID_HOME:?ANDROID_HOME}/build-tools/${BUILD_TOOLS:-35.0.0}/aapt2"
BADGE=$("$AAPT2" dump badging "$APK" | sed -n 1p)
CODE=$(sed -E "s/.*versionCode='([0-9]+)'.*/\1/" <<<"$BADGE")
VERSION=$(sed -E "s/.*versionName='([^']+)'.*/\1/" <<<"$BADGE")
URL="${2:-https://ragoria.vercel.app/android/ragoria-android.apk?v=$CODE}"
python3 -I - "$APK" "$VERSION" "$CODE" "$URL" nouveautes.txt ../../site/android/version.json <<'PY'
import hashlib, json, os, sys, datetime
apk, version, code, url, notes, sortie = sys.argv[1:]
h = hashlib.sha256()
with open(apk, "rb") as f:
    for b in iter(lambda: f.read(1 << 20), b""):
        h.update(b)
lignes = [l.strip() for l in open(notes, encoding="utf-8") if l.strip()][:8]
d = {"version": version, "code": int(code), "url": url, "size": os.path.getsize(apk), "sha256": h.hexdigest(),
     "date": datetime.date.today().isoformat(), "notes": lignes}
with open(sortie, "w", encoding="utf-8") as f:
    json.dump(d, f, ensure_ascii=False, indent=1)
    f.write("\n")
print(json.dumps(d, ensure_ascii=False, indent=1))
PY
