---
type: object
cluster: shops-machines
universe: live
status: verified 2026-12-05 f0cc720
entity: kiosk_backend/operation/models.py
description: Open problem at a shop that needs a person; raised, reminded and cleared by jobs
---

# Alert

Something at a shop that needs a person (`operation.Alert`), at most one open per kind per shop.

## Why this shape

Staff are not on site, so the jobs raise, email, remind and clear alerts themselves; the unique open-per-kind rule stops duplicate emails.

## Shape

- Kinds: MACHINE_OFFLINE, MACHINE_NOT_READY, MACHINE_FAILING, DAIRY_LOCK, LOW_STOCK, REFUND_BY_HAND, LOCKER_PROBLEM: `kiosk_backend/operation/models.py:57`
- Raised/cleared: `sync_alerts` `kiosk_backend/operation/alerts.py:81`; emails `kiosk_backend/operation/alerts.py:114`

## Connected to

- **owned-by:** [Shop + Kiosk](shop-kiosk.md)

## If you change this

- **Hits:** `recover_shops` job, staff emails, dashboard needs-attention list
- **Does not hit:** order statuses

## Surfaces

| Surface | Role |
|---|---|
| background jobs | write |
| staff | read email, dashboard |

## See

- Source: `kiosk_backend/operation/alerts.py`
