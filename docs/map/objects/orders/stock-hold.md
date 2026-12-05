---
type: object
cluster: orders
universe: live
status: verified 2026-12-05 f0cc720
entity: kiosk_backend/checkout/models.py
description: Ingredients taken off sellable stock for one unpaid order
---

# StockHold

Ingredients reserved for one order (`checkout.StockHold`), so two customers can't buy the last milk.

## Why this shape

Stock is deducted when the order is placed, released exactly if it is never paid, and consumed once paid. This keeps the screen's "sold out" honest without staff.

## Shape

- HELD, CONSUMED, RELEASED: `kiosk_backend/checkout/models.py:14`
- hold / release / consume: `kiosk_backend/checkout/services.py:71`, `:84`, `:91`
- Every change goes through `Inventory.adjust_stock` `kiosk_backend/operation/models.py:143`

## Connected to

- **owned-by:** [Order](order.md)
- **joins:** [Inventory](../menu-stock/inventory.md)

## If you change this

- **Hits:** `expire_unpaid_orders` `kiosk_backend/checkout/services.py:291`, late-payment path in `confirm_payment`, StockMovement log
- **Does not hit:** Drink recipes (amounts come from `order_needs` `kiosk_backend/checkout/services.py:64`)

## Surfaces

| Surface | Role |
|---|---|
| checkout services | write |
| dashboard | reads stock movements |

## See

- Source: `kiosk_backend/checkout/services.py`
