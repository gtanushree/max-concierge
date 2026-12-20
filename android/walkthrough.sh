#!/bin/bash
# Installs both apps on a running emulator and walks through one order. Pass the emulator's serial and a folder for pictures.
set -euo pipefail
cd "$(dirname "$0")"
SERIAL="${1:?emulator serial, such as emulator-5580}"; OUT="${2:?folder for pictures}"
adb() { "${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb" -s "$SERIAL" "$@"; }
API=http://localhost:8000/account
SERVICE=demo.max/demo.max.OrderProofService

# Fixed places on a Pixel 8 screen (1080 x 2400). Looking a button up with uiautomator would pause the very service being shown.
tap() { adb shell input tap 540 "$1"; sleep 1.5; }
shot() { sleep 1.5; adb exec-out screencap -p > "$OUT/$1.png"; }
saved() { curl -s $API | python3 -c 'import json,sys; print([(o["number"], o["amount"], o["cashback"], o["proof"]) for o in json.load(sys.stdin)["orders"] if o["brand"] == "flipkart"])'; }
curl -s -X POST $API/reset >/dev/null
# off before installing: Android marks a service as crashed if its app is replaced while it runs
adb shell settings delete secure enabled_accessibility_services >/dev/null
adb install -r build/store.apk >/dev/null; adb install -r build/max.apk >/dev/null
adb shell pm clear demo.max >/dev/null
adb shell am force-stop demo.samplestore

adb shell am start -n demo.max/.HomeActivity >/dev/null; sleep 3; shot step-1-permission
adb shell settings put secure enabled_accessibility_services $SERVICE
sleep 1
tap 1163; shot step-2-home
tap 585; shot step-3-store
tap 897; shot step-4-payment
echo "saved on the payment screen: $(saved)"
tap 873; shot step-5-proof
echo "saved after confirmation: $(saved)"
tap 2245 # Close

# the same store, opened without Maximize: nothing may be saved
adb shell am force-stop demo.samplestore
adb shell am start -n demo.samplestore/.StoreActivity >/dev/null; sleep 3
tap 897; tap 873; shot step-6-direct
echo "saved from a direct visit (still one order): $(saved)"
