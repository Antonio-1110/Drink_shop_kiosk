#!/usr/bin/env bash
# How the kiosk is swapped for a newer version on the server. The POS repo's deploy/server/update.sh calls it with
# prepare | save <dir> | start | check | restore <dir>; that file and the README beside it explain the steps.
#   deploy/live.sh install     the first time: set it up from this folder
#
# It runs the screens (systemd service `kiosk-screens`, port 8098) and their own copy of the shared base, with test
# payments, at exactly the version in BASE_VERSION (containers `kiosk-base-*`, port 8099: the phone site). So a newer
# base on the same computer never reaches the kiosk before this repo was checked with it.
# The old backend (kiosk_backend/, port 8000) is not touched.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
LIVE_FOLDER="${LIVE_FOLDER:-$PWD}"
BASE_REPO="${BASE_REPO:-$HOME/pos/backend}"
DATA="${KIOSK_LIVE_DATA:-$HOME/.local/share/kiosk-live}"
BASE_PORT="${KIOSK_BASE_PORT:-8099}" SCREEN_PORT="${KIOSK_SCREEN_PORT:-8098}"
BASE_URL="http://127.0.0.1:$BASE_PORT"
# shellcheck source=/dev/null  # in the POS repo: say, touched, wait_for, still_up, save_db, load_db, demo_*
. "${LIVE_LIB:-$BASE_REPO/../deploy/server/lib.sh}"

changed() { touched BASE_VERSION site kiosk-app edge deploy/live.sh; }

base() {      # base [command]: the pinned base's own demo.sh, as our own copy
  DEMO_NAME=kiosk-base DEMO_PORT="$BASE_PORT" SITES_DIR="$LIVE_FOLDER/site" ALLOWED_HOSTS="${KIOSK_ALLOWED_HOSTS:-}" \
    sh "$DATA/base/$(cat BASE_VERSION)/backend/demo.sh" "$@"
}

build() {     # build <version>: the screens, and the files of the base they need
  local want pos
  want="$(cat BASE_VERSION)"
  if [ ! -e "$DATA/base/$want/backend/demo.sh" ]; then
    pos="$(git -C "$BASE_REPO" rev-parse --show-toplevel)"
    git -C "$pos" rev-parse -q --verify "refs/tags/$want" >/dev/null || git -C "$pos" fetch -q origin tag "$want"
    mkdir -p "$DATA/base/$want"
    git -C "$pos" archive "refs/tags/$want" backend web sites | tar -x -C "$DATA/base/$want"
  fi
  (cd kiosk-app && npm ci --no-audit --no-fund --silent && npx vite build --outDir "$DATA/ui/$1" --emptyOutDir --logLevel error)
}

run() {       # run <version>: start the base with its data kept (or make it), then the screens
  local shop key
  if docker container inspect kiosk-base-db >/dev/null 2>&1; then base update; else base start >/dev/null; fi
  demo_keep_running kiosk-base
  wait_for "$BASE_URL/healthz" ok
  shop="$(curl -fsS "$BASE_URL/v1/shops?business=demo-kiosk" |
    python3 -c 'import json,sys; print(next(s["id"] for s in json.load(sys.stdin) if s["slug"] == "tampines"))')"
  # a new key each time; the base keeps only its fingerprint
  key="$(base manage machine_key tampines-1 --shop "$shop" 2>/dev/null | grep -o 'mac_[A-Za-z0-9_-]*' | head -1)"
  mkdir -p "$DATA/edge"
  (umask 077; cat > "$DATA/screens.env" <<ENV
MACHINE_KEY=$key
EDGE_BACKEND_URL=$BASE_URL
EDGE_PORT=$SCREEN_PORT
EDGE_UI_DIR=$DATA/ui/$1
EDGE_DATA_DIR=$DATA/edge
EDGE_HEARTBEAT_SECONDS=20
ENV
  )
  systemctl --user restart kiosk-screens.service
}

prepare() { if changed; then build "$NEW"; fi; }

save() {
  if changed; then
    touch "$1/stopped"
    systemctl --user stop kiosk-screens.service
    docker stop kiosk-base-web kiosk-base-jobs >/dev/null
    save_db kiosk-base-db demo demo "$1/base.dump"
  fi
}

start() { if changed; then run "$NEW"; fi; }

check() {
  if changed; then
    wait_for "$BASE_URL/order/demo-kiosk" /site/demo-kiosk/site.js
    wait_for "http://127.0.0.1:$SCREEN_PORT/" '<div id="root"'
    wait_for "http://127.0.0.1:$SCREEN_PORT/pickup"
    wait_for "http://127.0.0.1:$SCREEN_PORT/edge/status" '"online": true'
    still_up kiosk-base-jobs
  fi
}

restore() {
  if [ -e "$1/stopped" ]; then
    systemctl --user stop kiosk-screens.service
    docker stop kiosk-base-web kiosk-base-jobs >/dev/null 2>&1 || true
    if [ -e "$1/base.dump" ]; then load_db kiosk-base-db demo demo "$1/base.dump"; fi
    run "$OLD"
  fi
}

install() {
  mkdir -p "$HOME/.config/systemd/user"
  cp deploy/kiosk-screens.service "$HOME/.config/systemd/user/"
  systemctl --user daemon-reload
  build "$(git rev-parse HEAD)"
  run "$(git rev-parse HEAD)"
  systemctl --user enable kiosk-screens.service
  changed() { true; }
  check
  say "Kiosk: http://localhost:$SCREEN_PORT   pickup: http://localhost:$SCREEN_PORT/pickup   phone site: $BASE_URL/order/demo-kiosk"
}

"$@"
