#!/usr/bin/env bash
# Try the kiosk against a practice copy of the shared base (in the POS repo: sh backend/demo.sh).
#   ./demo.sh         build the screens and start them, with a simulated drink machine
#   ./demo.sh stop
# Kiosk screen: http://localhost:8098   pickup screen: http://localhost:8098/pickup
# Phone site: the base's own takeout site with our pieces from site/: http://localhost:8097/order/demo-kiosk
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_REPO="${BASE_REPO:-$HOME/pos/backend}"
RUN="$ROOT/edge/edge-data/demo"
stop() { for f in "$RUN"/*.pid; do [ -f "$f" ] && kill "$(cat "$f")" 2>/dev/null; rm -f "$f"; done; true; }
stop
[ "${1:-}" = stop ] && exit 0
# it may have been restarted a moment ago, so give it a few seconds
curl -fsS -o /dev/null --retry 15 --retry-delay 1 --retry-all-errors http://localhost:8097/healthz 2>/dev/null || { echo "Start the base first: sh $BASE_REPO/demo.sh"; exit 1; }
RUNS="$(git -C "$BASE_REPO" describe --tags --match 'base-*' 2>/dev/null || echo unknown)"
WANT="$(cat "$ROOT/BASE_VERSION")"
[ "$RUNS" = "$WANT" ] || echo "Note: the base here is at $RUNS; this repo was checked with $WANT (base-test/run.sh)."
# the phone site needs our pieces: give them to the practice base if it doesn't have them yet (its data stays)
if ! curl -fsS http://localhost:8097/order/demo-kiosk | grep -q /site/demo-kiosk/site.js; then
  SITES_DIR="$ROOT/site" sh "$BASE_REPO/demo.sh" update
  for _ in $(seq 40); do curl -fsS -o /dev/null http://localhost:8097/healthz 2>/dev/null && break; sleep 0.5; done
fi
mkdir -p "$RUN"
# again when a pull brought newer packages
[ "$ROOT/kiosk-app/node_modules/.package-lock.json" -nt "$ROOT/kiosk-app/package-lock.json" ] || (cd "$ROOT/kiosk-app" && npm ci --no-audit --no-fund)
(cd "$ROOT/kiosk-app" && npx vite build --outDir "$RUN/kiosk" --emptyOutDir >/dev/null)
# a new key each time; only its fingerprint is kept by the base
KEY="$(sh "$BASE_REPO/demo.sh" manage machine_key tampines-1 --shop "$(curl -fsS 'http://localhost:8097/v1/shops?business=demo-kiosk' |
  python3 -c 'import json,sys; print(next(s["id"] for s in json.load(sys.stdin) if s["slug"] == "tampines"))')" 2>/dev/null | grep -o 'mac_[A-Za-z0-9_-]*' | head -1)"
cd "$ROOT/edge"
MACHINE_KEY="$KEY" nohup python3 -m edge_service --port 8098 --ui-dir "$RUN/kiosk" --data-dir "$RUN" --heartbeat-seconds 20 >"$RUN/kiosk.log" 2>&1 &
echo $! >"$RUN/kiosk.pid"
sleep 3
kill -0 "$(cat "$RUN/kiosk.pid")" || { tail "$RUN"/*.log; exit 1; }
echo "Kiosk: http://localhost:8098   pickup screen: http://localhost:8098/pickup   phone site: http://localhost:8097/order/demo-kiosk"
