#!/usr/bin/env bash
# Build the firmware as a desktop program for protocol testing (no board needed).
#   ./build.sh                                   -> ./fw_host
#   ./build.sh fw_host_hi -DRELAY_ACTIVE_LOW=0   -> ./fw_host_hi with extra build flags
#   echo '{"id":1,"op":"describe"}' | ./fw_host
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/../../src/main.cpp"
OUT="$HERE/${1:-fw_host}"
shift || true
AJ="${ARDUINOJSON_DIR:-$HERE/.deps/ArduinoJson}"
if [ ! -f "$AJ/src/ArduinoJson.h" ]; then
  echo "Fetching ArduinoJson v7..." >&2
  git clone -q --depth 1 --branch v7.4.2 https://github.com/bblanchon/ArduinoJson.git "$AJ"
fi
"${CXX:-g++}" -std=c++17 -Wall -Wextra -O1 \
  -DLED_PIN=2 -DRELAY_PIN=26 -DBUTTON_PIN=0 "$@" \
  -I"$HERE" -I"$AJ/src" \
  -include "$HERE/Arduino.h" \
  "$HERE/host_main.cpp" "$SRC" -o "$OUT"
echo "built $OUT" >&2
