---
type: process
status: verified 2026-12-05 f0cc720
consumes: [../objects/menu-stock/drink.md, ../objects/menu-stock/inventory.md]
produces: [../objects/orders/order.md, ../objects/orders/payment-attempt.md, ../objects/orders/stock-hold.md]
description: An order from tap to collected cup
---

# order-to-cup

A customer's order moves from screen to sealed cup.

## Input → Movement → Output

A cart from kiosk-app or mobile-app becomes a PENDING order with stock held. A payment confirmation makes it PAID; the machine takes it, makes it and reports READY or FAILED. The customer's PIN or QR opens their pickup locker, which collects it, or the order is refunded.

## Why this shape

Each step is a checked status move with an actor, so an order with nobody watching can always be explained, retried or refunded.

## Steps

1. Place: `key_in_order` `kiosk_backend/ordering/views.py:135` → stock held `kiosk_backend/checkout/services.py:71`, PIN/QR `kiosk_backend/ordering/pickup.py:21`
2. Pay: `start_payment` `kiosk_backend/checkout/services.py:111` → provider → `confirm_payment` `kiosk_backend/checkout/services.py:147` (PENDING → PAID, stock consumed)
3. Make: edge polls `next_order` `kiosk_backend/operation/machine.py:185` (PAID → PREPARING), reports via `report_progress` `kiosk_backend/ordering/views.py:230` (READY or FAILED)
4. Collect: the machine reports the [locker](../objects/shops-machines/locker.md) with READY; at the pickup station `collect` `kiosk_backend/ordering/pickup.py` checks the PIN/QR and `request_unlock` asks the edge to open the door; `finish_unlock` `kiosk_backend/operation/lockers.py` makes it COLLECTED once the door opened (a shop without lockers collects at once)
5. Not paid in time: `expire_unpaid_orders` `kiosk_backend/checkout/services.py:291` (→ CANCELLED, stock released)

## If you change this

- **Hits:** every [order](../objects/orders/order.md) status screen, test-cases/, `simulate_day`, edge `edge/edge_service/service.py`
- **Does not hit:** menu and Nutri-Grade

## See

- Objects: [Order](../objects/orders/order.md), [PaymentAttempt](../objects/orders/payment-attempt.md), [StockHold](../objects/orders/stock-hold.md)
- Source: `kiosk_backend/ordering/status.py`
