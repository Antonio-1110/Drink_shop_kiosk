#!/usr/bin/env bash
# Try the kiosk against a practice copy of the shared base (in the POS repo: sh backend/demo.sh).
#   ./demo.sh         build the screens and start them, with a simulated drink machine
#   ./demo.sh stop
# Kiosk screen: http://localhost:8098   pickup screen: http://localhost:8098/pickup   phone site: http://localhost:8099
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_REPO="${BASE_REPO:-$HOME/pos/backend}"
RUN="$ROOT/edge/edge-data/demo"
stop() { for f in "$RUN"/*.pid; do [ -f "$f" ] && kill "$(cat "$f")" 2>/dev/null; rm -f "$f"; done; true; }
stop
[ "${1:-}" = stop ] && exit 0
curl -fsS -o /dev/null http://localhost:8097/healthz || { echo "Start the base first: sh $BASE_REPO/demo.sh"; exit 1; }
mkdir -p "$RUN"
[ -d "$ROOT/kiosk-app/node_modules" ] || (cd "$ROOT/kiosk-app" && npm ci --no-audit --no-fund)
[ -d "$ROOT/mobile-app/node_modules" ] || (cd "$ROOT/mobile-app" && npm ci --no-audit --no-fund)
(cd "$ROOT/kiosk-app" && npx vite build --outDir "$RUN/kiosk" --emptyOutDir >/dev/null)
(cd "$ROOT/mobile-app" && CI=1 npx expo export --platform web --output-dir "$RUN/phone" >/dev/null)
# a new key each time; only its fingerprint is kept by the base
KEY="$(sh "$BASE_REPO/demo.sh" manage machine_key tampines-1 --shop "$(curl -fsS 'http://localhost:8097/v1/shops?business=demo-kiosk' |
  python3 -c 'import json,sys; print(next(s["id"] for s in json.load(sys.stdin) if s["slug"] == "tampines"))')" 2>/dev/null | grep -o 'mac_[A-Za-z0-9_-]*' | head -1)"
cd "$ROOT/edge"
MACHINE_KEY="$KEY" nohup python3 -m edge_service --port 8098 --ui-dir "$RUN/kiosk" --data-dir "$RUN" --heartbeat-seconds 20 >"$RUN/kiosk.log" 2>&1 &
echo $! >"$RUN/kiosk.pid"
nohup python3 -c 'import sys; from edge_service.server import serve; serve("127.0.0.1", 8099, "http://127.0.0.1:8097", sys.argv[1]).serve_forever()' "$RUN/phone" >"$RUN/phone.log" 2>&1 &
echo $! >"$RUN/phone.pid"
sleep 3
kill -0 "$(cat "$RUN/kiosk.pid")" "$(cat "$RUN/phone.pid")" || { tail "$RUN"/*.log; exit 1; }
echo "Kiosk: http://localhost:8098   pickup screen: http://localhost:8098/pickup   phone site: http://localhost:8099"
