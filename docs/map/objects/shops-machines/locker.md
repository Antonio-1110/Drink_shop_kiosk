---
type: object
cluster: shops-machines
universe: live
status: verified 2026-12-10 2bb2d6d
entity: kiosk_backend/operation/models.py
description: Pickup locker compartments and every request to open one (QR/PIN pickup)
---

# Locker + LockerUnlock

A pickup compartment at a shop (`operation.Locker`, numbered as on its door) and each request to open its door (`operation.LockerUnlock`), like a parcel locker.

## Why this shape

The shop has no staff, so the order becomes COLLECTED only when the machine says the door really opened, not when the code was typed. Each unlock is its own row so a door that didn't open is visible, retried by the customer and alerted to staff.

## Shape

- Locker: shop + number unique, state FREE / HOLDING / OUT_OF_SERVICE, the order inside: `kiosk_backend/operation/models.py:307`
- LockerUnlock: UUID id (the pickup screen polls it), PENDING / OPENED / FAILED, requested_by `pickup:PIN`, `pickup:QR code`, `pickup:reopen` or `staff:<user>`: `kiosk_backend/operation/models.py:333`
- Rules: `kiosk_backend/operation/lockers.py` (load on READY, request_unlock, finish_unlock collects, door_report frees, problems for alerts)
- Settings: LOCKER_UNLOCK_TIMEOUT_SECONDS (20), LOCKER_REOPEN_MINUTES (10), LOCKER_ALERT_WINDOW_MINUTES (30)

## Connected to

- **owned-by:** [Shop + Kiosk](shop-kiosk.md)
- **joins:** [Order](../orders/order.md) (the order inside; COLLECTED is still set only through `status.py`)
- **looks-like-but-is-not:** the machine's internal pickup slot; the edge's `PickupSlots` driver *is* the locker wall

## If you change this

- **Hits:** `POST /ordering/pickup/`, `GET /ordering/pickup/unlocks/<id>/`, machine API `/operation/machine/lockers/...`, edge `service.check_lockers`, the pickup station (`kiosk-app/src/pickup/`), LOCKER_PROBLEM alerts
- **Does not hit:** payments, stock

## Surfaces

| Surface | Role |
|---|---|
| edge service | writes (READY locker, door opened/closed/empty) |
| pickup station screen | creates unlocks with a code, reads their status |
| staff admin | open door, mark empty, out of service |

## See

- Process: [order-to-cup](../../processes/order-to-cup.md) step 4
- Source: `kiosk_backend/operation/lockers.py`
