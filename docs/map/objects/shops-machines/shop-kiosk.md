---
type: object
cluster: shops-machines
universe: live
status: verified 2026-12-05 f0cc720
entity: kiosk_backend/operation/models.py
description: Shop and its one drink machine (Kiosk model) with heartbeat, modules and dairy lock
---

# Shop + Kiosk

A selling location (`operation.Shop`) and the drink machine behind it (`operation.Kiosk`, one per shop).

## Why this shape

With no staff, the shop must close itself: a machine that stops checking in, reports a part empty, fails drinks in a row, or trips the dairy lock takes the shop off sale.

## Shape

- Shop: `kiosk_backend/operation/models.py:10`; Kiosk status, `sfa_locked`, `last_heartbeat`, `module_states`, `api_key_hash`, `consecutive_failures`: `kiosk_backend/operation/models.py:24`
- Why a shop is closed: `closed_reason` `kiosk_backend/operation/availability.py:50`
- Machine API: heartbeat `kiosk_backend/operation/machine.py:82`, temperatures `:115`, next order `:185`
- Key auth: `kiosk_backend/operation/kiosk_auth.py`

## Connected to

- **owns:** [Inventory](../menu-stock/inventory.md), [Alert](alert.md), [Order](../orders/order.md)
- **looks-like-but-is-not:** "kiosk" in `kiosk-app` is the ordering screen

## If you change this

- **Hits:** edge service client `edge/edge_service/backend.py`, availability on the menu, alerts, recovery, `simulate_machine` / `simulate_day`
- **Does not hit:** payment flow

## Surfaces

| Surface | Role |
|---|---|
| edge service | writes heartbeat, temps, statuses |
| staff admin | clears dairy lock, maintenance |

## See

- Source: `kiosk_backend/operation/models.py`, [edge README](../../../../edge/README.md), [hardware spec](../../../hardware-spec.md)
