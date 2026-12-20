#!/bin/bash
# Builds both demo apps without Gradle. Needs the Android SDK and Java 17.
set -euo pipefail
cd "$(dirname "$0")"
SDK="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
TOOLS="$SDK/build-tools/36.0.0"
LIB="$SDK/platforms/android-36/android.jar"
export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@17}"
export PATH="$JAVA_HOME/bin:$PATH"

mkdir -p build
# A throwaway key: Android won't install an unsigned app.
[ -f build/demo.keystore ] || keytool -genkeypair -keystore build/demo.keystore -storepass android -alias demo \
  -keyalg RSA -validity 3650 -dname "CN=Demo" 2>/dev/null

for app in store max; do
  out="build/$app"
  rm -rf "$out" && mkdir -p "$out/classes" "$out/gen"
  "$TOOLS/aapt2" compile --dir "$app/res" -o "$out/res.zip"
  "$TOOLS/aapt2" link -o "$out/app.apk" -I "$LIB" --manifest "$app/AndroidManifest.xml" --java "$out/gen" \
    --min-sdk-version 33 --target-sdk-version 34 "$out/res.zip"
  find "$app/src" "$out/gen" -name "*.java" -print0 | xargs -0 javac --release 17 -Xlint:all,-options -cp "$LIB" -d "$out/classes"
  find "$out/classes" -name "*.class" -print0 | xargs -0 "$TOOLS/d8" --release --min-api 33 --lib "$LIB" --output "$out"
  (cd "$out" && zip -qj app.apk classes.dex)
  "$TOOLS/zipalign" -f 4 "$out/app.apk" "$out/aligned.apk"
  "$TOOLS/apksigner" sign --ks build/demo.keystore --ks-pass pass:android --out "build/$app.apk" "$out/aligned.apk"
  echo "built build/$app.apk"
done
