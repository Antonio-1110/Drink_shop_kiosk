---
type: object
cluster: menu-stock
universe: live
status: verified 2026-12-05 f0cc720
entity: kiosk_backend/operation/models.py
description: One ingredient's stock at one shop, with safe temperature range (dairy lock)
---

# Inventory

One ingredient's stock at one shop (`operation.Inventory`), with its safe temperature range.

## Why this shape

Every stock change is logged (`StockMovement`) so counts can be reconciled without staff; a temperature reading outside the range locks the shop's chilled drinks until a person clears it.

## Shape

- `current_stock`, safe range, `last_cip_cleaned_at`: `kiosk_backend/operation/models.py:119`
- The only stock writer: `adjust_stock` `kiosk_backend/operation/models.py:143`
- Temperature + dairy lock: `record_temperature` `kiosk_backend/operation/models.py:153`
- Off-sale ingredients under lock: `kiosk_backend/operation/availability.py:64`

## Connected to

- **owned-by:** [Shop + Kiosk](../shops-machines/shop-kiosk.md)
- **joins:** [Ingredient](ingredient.md), [StockHold](../orders/stock-hold.md)

## If you change this

- **Hits:** sold-out logic on the menu, StockHold, LOW_STOCK alerts, dashboard run-out and fridge charts
- **Does not hit:** Drink recipes

## Surfaces

| Surface | Role |
|---|---|
| checkout | holds/consumes |
| machine (edge) | sends temperatures |
| staff dashboard | restock / waste / count |

## See

- Source: `kiosk_backend/operation/models.py`
