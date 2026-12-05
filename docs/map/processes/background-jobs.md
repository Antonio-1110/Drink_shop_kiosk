---
type: process
status: verified 2026-12-05 f0cc720
consumes: [../objects/orders/order.md, ../objects/shops-machines/shop-kiosk.md]
produces: [../objects/shops-machines/alert.md]
description: run_jobs worker - expire orders, recover shops, alerts, daily check
---

# background-jobs

The worker that keeps an unstaffed shop honest.

## Input → Movement → Output

`manage.py run_jobs` loops: every minute it cancels expired unpaid orders and runs shop recovery and alerts; once a day it reconciles orders, stock and payments and emails staff.

## Why this shape

Nothing else notices a silent machine or a stuck drink when nobody is on site.

## Steps

1. Loop and schedule: `kiosk_backend/ordering/management/commands/run_jobs.py:40`
2. Every minute: `expire_orders`, then `recover_shops` = `recover` `kiosk_backend/operation/recovery.py:120` (fail stuck drinks, refund failed or long-waiting orders, retry refunds) + `sync_alerts` `kiosk_backend/operation/alerts.py:81`
3. Machines silent past 3 minutes go offline: `kiosk_backend/operation/machine.py:207`
4. Daily: `check_orders --email`

## If you change this

- **Hits:** Docker `worker` service (`docker-compose.yml`), staff emails, refunds
- **Does not hit:** request handling

## See

- Objects: [Alert](../objects/shops-machines/alert.md), [Shop + Kiosk](../objects/shops-machines/shop-kiosk.md)
- Source: `kiosk_backend/operation/recovery.py`
