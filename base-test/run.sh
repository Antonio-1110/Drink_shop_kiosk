#!/usr/bin/env bash
# Checks this repo against the shared base (the POS repo), at the exact version named in BASE_VERSION.
#   base-test/run.sh           the version we build on
#   base-test/run.sh base-2    try another one; if it passes, put its name in BASE_VERSION
# It starts its own throwaway copy of the base (port 8197) and removes it, so the practice copy on 8097 isn't touched.
# Needs Docker and a clone of the POS repo (BASE_REPO, default ~/pos/backend). CI can't run it: that repo is private.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE_REPO="${BASE_REPO:-$HOME/pos/backend}"
VERSION="${1:-$(cat "$ROOT/BASE_VERSION")}"
export DEMO_NAME=kiosk-base-test DEMO_PORT="${BASE_TEST_PORT:-8197}" SITES_DIR="$ROOT/site"
POS="$(git -C "$BASE_REPO" rev-parse --show-toplevel)"
git -C "$POS" rev-parse -q --verify "refs/tags/$VERSION" >/dev/null || git -C "$POS" fetch -q origin tag "$VERSION" ||
  { echo "The POS repo has no version called $VERSION."; exit 1; }
COPY="$(mktemp -d)"
clean() { sh "$COPY/backend/demo.sh" stop || true; rm -rf "$COPY"; }
trap clean EXIT
git -C "$POS" archive "refs/tags/$VERSION" backend web sites | tar -x -C "$COPY"
echo "Starting $VERSION of the base..."
sh "$COPY/backend/demo.sh" >/dev/null
BASE_URL="http://127.0.0.1:$DEMO_PORT"
for _ in $(seq 60); do curl -fsS -o /dev/null "$BASE_URL/healthz" 2>/dev/null && break; sleep 0.5; done
SHOP="$(curl -fsS "$BASE_URL/v1/shops?business=demo-kiosk" | python3 -c 'import json,sys; print(next(s["id"] for s in json.load(sys.stdin) if s["slug"] == "tampines"))')"
MACHINE_KEY="$(sh "$COPY/backend/demo.sh" manage machine_key base-test --shop "$SHOP" 2>/dev/null | grep -o 'mac_[A-Za-z0-9_-]*' | head -1)"
export BASE_URL MACHINE_KEY
PYTHONPATH="$ROOT/edge" PYTHONDONTWRITEBYTECODE=1 python3 "$ROOT/base-test/test_base.py" -v
echo "This repo works with $VERSION of the base."
