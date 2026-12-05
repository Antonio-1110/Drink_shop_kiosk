---
type: object
cluster: orders
universe: live
status: verified 2026-12-05 f0cc720
entity: kiosk_backend/ordering/models.py
description: Order, OrderItem, OrderEvent - one customer purchase and its history
---

# Order

One purchase at one shop (`ordering.Order`), with its cups (`OrderItem`) and every status change (`OrderEvent`).

## Why this shape

An unstaffed shop must explain every order after the fact, so status changes go through one function that checks the move and writes an event with actor and reason. `Order.shop` and `OrderItem.drink` are PROTECT so sales history survives menu changes.

## Shape

- Status: PENDING, PAID, PREPARING, READY, FAILED, REFUND_NEEDED, COLLECTED, CANCELLED: `kiosk_backend/ordering/models.py:12`
- Allowed moves: `kiosk_backend/ordering/status.py:10`; the only writer: `change_status` `kiosk_backend/ordering/status.py:31`
- `revenue` = order total; `pickup_pin` / `pickup_token` for collection: `kiosk_backend/ordering/models.py:29`
- OrderItem: size, sugar, ice levels, `unit_price` at time of sale, Nutri-Grade snapshot: `kiosk_backend/ordering/models.py:46`
- Designer drinks: `drink` empty, lines in `OrderItemIngredient`: `kiosk_backend/ordering/models.py:89`

## Connected to

- **owns:** OrderItem, OrderItemIngredient, OrderEvent
- **owned-by:** [Shop + Kiosk](../shops-machines/shop-kiosk.md)
- **joins:** [PaymentAttempt](payment-attempt.md), [StockHold](stock-hold.md), [Drink](../menu-stock/drink.md)
- **looks-like-but-is-not:** PaymentAttempt.status (money) is not Order.status (the drink)

## If you change this

- **Hits:** `TRANSITIONS`, `OPEN`, `PAID_FOR` in `status.py`; the dashboard's sold/awaiting lists (`kiosk_backend/dashboard/data.py`); kiosk-app and mobile-app status screens (owned by the screens work); `check_orders` reconciliation; `openapi.yaml`
- **Does not hit:** Inventory directly (stock moves through StockHold and `adjust_stock`)

## Surfaces

| Surface | Role |
|---|---|
| kiosk-app, mobile-app | create, read status |
| machine (edge) | PAID → PREPARING → READY/FAILED |
| payments | PENDING → PAID |
| staff dashboard | reads; acts through services |

## See

- Source: `kiosk_backend/ordering/models.py`, `kiosk_backend/ordering/status.py`
