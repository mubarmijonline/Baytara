#!/usr/bin/env bash
# Takes the App Store screenshots on an iPhone 6.9" and an iPad 13" simulator.
# Needs a Mac; GitHub runs it (.github/workflows/ios-screenshots.yml).
# Output: shots/iphone-6.9/*.png (1320x2868) and shots/ipad-13/*.png (2064x2752).
set -euo pipefail
cd "$(dirname "$0")/.."
BUNDLE=app.baytara.app
OUT=$PWD/shots

flutter build ios --simulator --debug -t lib/shots_main.dart
APP=build/ios/iphonesimulator/Runner.app

# The course page shows the first free course, whatever it is called today.
SLUG=$(curl -fsS 'https://baytara.app/api/v1/courses?reader=1' | python3 -c \
  'import sys,json,urllib.parse as u; print(u.quote(json.load(sys.stdin)["courses"][0]["slug"]))')

ROUTES=(
  "01-home /"
  "02-courses /courses"
  "03-course /courses/$SLUG"
  "04-videos /videos"
  "05-content /content"
  "06-library /library"
  "check-sign-in /auth"   # for us, not for the store
)

# The app asks here which page to show; see lib/shots_main.dart.
SERVE=$(mktemp -d)
echo / > "$SERVE/route"
python3 -m http.server 8099 --bind 127.0.0.1 --directory "$SERVE" >/dev/null 2>&1 &
trap 'kill %1 2>/dev/null || true' EXIT

pick() {  # newest device type whose name matches any of the patterns, in order
  local p
  for p in "$@"; do
    local id
    id=$(xcrun simctl list devicetypes | grep -F "$p (" | tail -1 |
         sed -E 's/.*\((com\.apple[^)]*)\).*/\1/')
    [ -n "$id" ] && { echo "$id"; return; }
  done
  echo "no device type for: $*" >&2; return 1
}

shoot() {  # folder, device type, expected size
  local dir=$OUT/$1 size=$3 udid
  mkdir -p "$dir"
  udid=$(xcrun simctl create "shots-$1" "$2")
  xcrun simctl boot "$udid"
  xcrun simctl bootstatus "$udid" -b
  xcrun simctl status_bar "$udid" override --time 9:41 --batteryState discharging \
    --batteryLevel 100 --wifiBars 3 --cellularBars 4
  xcrun simctl install "$udid" "$APP"
  echo / > "$SERVE/route"
  xcrun simctl launch "$udid" "$BUNDLE" >/dev/null
  sleep 45   # the first launch after boot is slow, and pictures have to arrive
  local entry previous=""
  for entry in "${ROUTES[@]}"; do
    echo "${entry#* }" > "$SERVE/route"
    sleep 14
    xcrun simctl io "$udid" screenshot --type=png "$dir/${entry%% *}.png"
    # Two identical pictures mean the app did not move.
    if [ -n "$previous" ] && cmp -s "$previous" "$dir/${entry%% *}.png"; then
      echo "${entry%% *} is the same picture as the one before" >&2; exit 1
    fi
    previous="$dir/${entry%% *}.png"
  done
  xcrun simctl shutdown "$udid"
  for f in "$dir"/*.png; do
    local got
    got=$(sips -g pixelWidth -g pixelHeight "$f" | awk '/pixel/{print $2}' | paste -sdx -)
    [ "$got" = "$size" ] || { echo "$f is $got, App Store wants $size" >&2; exit 1; }
  done
}

shoot iphone-6.9 "$(pick 'iPhone 17 Pro Max' 'iPhone 16 Pro Max')" 1320x2868
shoot ipad-13 "$(pick 'iPad Pro 13-inch (M5)' 'iPad Pro 13-inch (M4)')" 2064x2752
