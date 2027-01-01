#!/usr/bin/env bash
# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# Construit l'APK de Ragoria pour Android (ADR-0050) avec les seuls outils du SDK Android :
# aapt2 (ressources), javac, d8 (bytecode Android), zipalign, apksigner. Les bibliothèques et modèles de
# l'ADR-0051 (voix et scanner) sont listés dans deps.txt : téléchargés une fois dans DEPS_DIR (défaut
# ~/.cache/ragoria-android), vérifiés par SHA-256 à chaque construction, jamais copiés dans Git.
#
#   ANDROID_HOME=…  ./build.sh                      → build/ragoria-non-signe.apk (contrôles)
#   ANDROID_HOME=…  ANDROID_KEYSTORE=cle.p12 ANDROID_KEY_PASSWORD=… ./build.sh   → build/ragoria.apk signé
#
# Numéro de version : VERSION_NAME (défaut : version.txt) ; VERSION_CODE (défaut : nombre de commits,
# toujours croissant, pour que le téléphone accepte la mise à jour).
set -euo pipefail
cd "$(dirname "$0")"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
[ -n "$SDK" ] || { echo "ANDROID_HOME absent" >&2; exit 1; }
BT_VERSION="${BUILD_TOOLS:-35.0.0}"
BT="$SDK/build-tools/$BT_VERSION"
JAR="$SDK/platforms/android-35/android.jar"
[ -x "$BT/aapt2" ] && [ -f "$JAR" ] || { echo "SDK incomplet : build-tools $BT_VERSION et platforms;android-35 requis" >&2; exit 1; }

NAME="${VERSION_NAME:-$(tr -d '[:space:]' < version.txt)}"
CODE="${VERSION_CODE:-$(git rev-list --count HEAD 2>/dev/null || echo 1)}"
OUT=build
rm -rf "$OUT" && mkdir -p "$OUT/gen" "$OUT/classes" "$OUT/dex" "$OUT/libs" "$OUT/apk/assets/vosk-fr" "$OUT/apk/assets/tessdata" "$OUT/apk/lib"

# Dépendances épinglées (ADR-0051) : une empreinte différente arrête tout.
DEPS="${DEPS_DIR:-$HOME/.cache/ragoria-android}"
mkdir -p "$DEPS"
while read -r nom sha url; do
  case "$nom" in ''|'#'*) continue ;; esac
  f="$DEPS/$nom"
  if [ ! -f "$f" ] || ! echo "$sha  $f" | sha256sum -c --quiet - 2>/dev/null; then
    curl -fsSL --retry 4 -o "$f.part" "$url" && mv "$f.part" "$f"
  fi
  echo "$sha  $f" | sha256sum -c --quiet - || { echo "Empreinte inattendue : $nom" >&2; exit 1; }
done < deps.txt
for a in vosk jna tesseract; do
  mkdir -p "$OUT/libs/$a" && unzip -q -o "$DEPS/$a.aar" -d "$OUT/libs/$a"
  for abi in arm64-v8a armeabi-v7a; do
    [ -d "$OUT/libs/$a/jni/$abi" ] && mkdir -p "$OUT/apk/lib/$abi" && cp "$OUT/libs/$a/jni/$abi/"*.so "$OUT/apk/lib/$abi/"
  done
done
LIBS="$OUT/libs/vosk/classes.jar:$OUT/libs/jna/classes.jar:$OUT/libs/tesseract/classes.jar"
# Modèle de reconnaissance vocale (sans son dossier racine) et données de l'OCR.
unzip -q -o "$DEPS/vosk-fr.zip" -d "$OUT/libs/vosk-fr"
cp -r "$OUT/libs/vosk-fr/vosk-model-small-fr-0.22/"{am,conf,graph,ivector} "$OUT/apk/assets/vosk-fr/"
cp "$DEPS/fra.traineddata" "$DEPS/eng.traineddata" "$DEPS/pdf.ttf" "$OUT/apk/assets/tessdata/"

"$BT/aapt2" compile --dir res -o "$OUT/res.zip"
"$BT/aapt2" link -o "$OUT/base.apk" -I "$JAR" --manifest AndroidManifest.xml "$OUT/res.zip" \
  --java "$OUT/gen" --version-code "$CODE" --version-name "$NAME" --auto-add-overlay -A "$OUT/apk/assets"
javac -encoding UTF-8 --release 11 -Xlint:all,-options,-deprecation,-classfile -Werror \
  -classpath "$JAR:$LIBS:$DEPS/annotation.jar" -d "$OUT/classes" $(find src "$OUT/gen" -name '*.java')
# Contrôles en Java pur (adresse du serveur) avant d'assembler l'APK ; RAGORIA_TEST_SERVER pour l'essai en ligne.
mkdir -p "$OUT/tests"
javac -encoding UTF-8 --release 11 -Xlint:all,-options -Werror -d "$OUT/tests" \
  src/com/archivexa/ragoria/Serveur.java src/com/archivexa/ragoria/Feuille.java src/com/archivexa/ragoria/Annonce.java \
  src/com/archivexa/ragoria/Retour.java tests/*.java
java -Dstdout.encoding=UTF-8 -cp "$OUT/tests" com.archivexa.ragoria.ServeurTest ${RAGORIA_TEST_SERVER:-}
java -Dstdout.encoding=UTF-8 -cp "$OUT/tests" com.archivexa.ragoria.FeuilleTest
java -Dstdout.encoding=UTF-8 -cp "$OUT/tests" com.archivexa.ragoria.AnnonceTest
java -Dstdout.encoding=UTF-8 -cp "$OUT/tests" com.archivexa.ragoria.RetourTest
"$BT/d8" --release --min-api 26 --lib "$JAR" --classpath "$DEPS/annotation.jar" --output "$OUT/dex" \
  $(find "$OUT/classes" -name '*.class') "$OUT/libs/vosk/classes.jar" "$OUT/libs/jna/classes.jar" "$OUT/libs/tesseract/classes.jar"
cp "$OUT/base.apk" "$OUT/brut.apk"
(cd "$OUT/dex" && zip -q -X ../brut.apk classes*.dex)
(cd "$OUT/apk" && zip -q -r -X ../brut.apk lib)
"$BT/zipalign" -P 16 -f 4 "$OUT/brut.apk" "$OUT/ragoria-non-signe.apk"

if [ -n "${ANDROID_KEYSTORE:-}" ]; then
  : "${ANDROID_KEY_PASSWORD:?mot de passe de la clé absent}"
  "$BT/apksigner" sign --ks "$ANDROID_KEYSTORE" --ks-type PKCS12 --ks-key-alias ragoria \
    --ks-pass env:ANDROID_KEY_PASSWORD --key-pass env:ANDROID_KEY_PASSWORD \
    --out "$OUT/ragoria.apk" "$OUT/ragoria-non-signe.apk"
  "$BT/apksigner" verify --verbose --print-certs "$OUT/ragoria.apk" | grep -E "Verified|SHA-256"
fi
echo "Ragoria $NAME ($CODE) : $(ls "$OUT"/*.apk | xargs -n1 basename | tr '\n' ' ')"
