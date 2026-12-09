#!/usr/bin/env bash
# Construit l'APK de Ragoria pour Android (ADR-0050) avec les seuls outils du SDK Android :
# aapt2 (ressources), javac, d8 (bytecode Android), zipalign, apksigner. Aucune dépendance tierce.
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
rm -rf "$OUT" && mkdir -p "$OUT/gen" "$OUT/classes" "$OUT/dex"

"$BT/aapt2" compile --dir res -o "$OUT/res.zip"
"$BT/aapt2" link -o "$OUT/base.apk" -I "$JAR" --manifest AndroidManifest.xml "$OUT/res.zip" \
  --java "$OUT/gen" --version-code "$CODE" --version-name "$NAME" --auto-add-overlay
javac -encoding UTF-8 --release 11 -Xlint:all,-options,-deprecation -Werror -classpath "$JAR" -d "$OUT/classes" \
  $(find src "$OUT/gen" -name '*.java')
# Contrôles en Java pur (adresse du serveur) avant d'assembler l'APK ; RAGORIA_TEST_SERVER pour l'essai en ligne.
mkdir -p "$OUT/tests"
javac -encoding UTF-8 --release 11 -Xlint:all,-options -Werror -d "$OUT/tests" src/com/archivexa/ragoria/Serveur.java tests/ServeurTest.java
java -cp "$OUT/tests" com.archivexa.ragoria.ServeurTest ${RAGORIA_TEST_SERVER:-}
"$BT/d8" --release --min-api 26 --lib "$JAR" --output "$OUT/dex" $(find "$OUT/classes" -name '*.class')
cp "$OUT/base.apk" "$OUT/brut.apk"
(cd "$OUT/dex" && zip -q -X ../brut.apk classes.dex)
"$BT/zipalign" -P 16 -f 4 "$OUT/brut.apk" "$OUT/ragoria-non-signe.apk"

if [ -n "${ANDROID_KEYSTORE:-}" ]; then
  : "${ANDROID_KEY_PASSWORD:?mot de passe de la clé absent}"
  "$BT/apksigner" sign --ks "$ANDROID_KEYSTORE" --ks-type PKCS12 --ks-key-alias ragoria \
    --ks-pass env:ANDROID_KEY_PASSWORD --key-pass env:ANDROID_KEY_PASSWORD \
    --out "$OUT/ragoria.apk" "$OUT/ragoria-non-signe.apk"
  "$BT/apksigner" verify --verbose --print-certs "$OUT/ragoria.apk" | grep -E "Verified|SHA-256"
fi
echo "Ragoria $NAME ($CODE) : $(ls "$OUT"/*.apk | xargs -n1 basename | tr '\n' ' ')"
