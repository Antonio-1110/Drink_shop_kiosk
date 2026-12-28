# Drink_shop_kiosk

An unstaffed bubble tea kiosk for Singapore: customers order on a touchscreen or phone, a machine makes the cup, a Django backend keeps orders, payments, stock and food safety in order. This file only routes; it holds no content.

## Where things live

| Folder | What it holds |
|---|---|
| `kiosk_backend/` | Django + DRF backend: `ordering/`, `checkout/` (payments), `operation/` (shops, machines, stock), `dashboard/` (staff charts), `technician/` (staff phone app at /tech/, logbook) |
| `edge/` | Python service on each shop's edge computer: machine driver, fridge probes, outbox |
| `kiosk-app/` | React + Vite touchscreen ordering UI |
| `site/` | Our own pieces of the shared base's phone ordering site |
| `BASE_VERSION`, `base-test/` | The base version this repo was checked with, and the check |
| `deploy/`, `docker-compose.yml` | Docker + Postgres deployment, backups |
| `test-cases/` | Plain-language test cases the backend tests follow |
| `docs/` | Reference docs: [hardware spec](docs/hardware-spec.md), [payments](docs/payments.md), [business plan](docs/business/CONTEXT.md), [repo map](docs/map/AGENTS.md) |
| `_tools/` | `links.py` checks every markdown link resolves; `index.py` rebuilds map indexes |

## Route by task

| If you are | Go to | Then stop at |
|---|---|---|
| changing any backend model or flow | [repo map](docs/map/AGENTS.md), then [what a change hits](docs/map/effects/CONTEXT.md) | `./dev.sh --check` passes |
| running the app locally | [README](README.md) | `./dev.sh` starts both sides |
| working on the kiosk screens | `kiosk-app/` | lint, tests and build pass |
| working on the phone ordering site | `site/`; the site itself is in the POS repo (`web/order.*`) | kiosk tests and `base-test/run.sh` pass |
| taking a newer base | [README](README.md#built-on-the-shared-base) | `base-test/run.sh <version>` passes, `BASE_VERSION` changed |
| working on the machine side | [edge README](edge/README.md) | `./dev.sh --backend --edge` runs a drink |
| pricing, costs, payment fees, break-even | [business plan contract](docs/business/CONTEXT.md) | model rerun, plan updated |
| deploying | [deploy README](deploy/README.md) | staging healthy |
| buying hardware | [hardware spec](docs/hardware-spec.md) | open decisions answered |

## House rules

- Commit and push straight to `main`; no pull requests (owner's rule since 2026-10-24). Run the checks first, since no PR CI gate runs before main. The owner updates the server by hand (see the README); automatic updates (`deploy/live.sh`) exist but are not switched on.
- Order status changes only through `kiosk_backend/ordering/status.py`; stock only through `Inventory.adjust_stock`.
- After adding or moving docs, run `python -I _tools/links.py`.
