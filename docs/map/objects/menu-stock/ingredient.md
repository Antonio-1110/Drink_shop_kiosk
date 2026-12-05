---
type: object
cluster: menu-stock
universe: live
status: verified 2026-12-05 f0cc720
entity: kiosk_backend/operation/models.py
description: Ingredient with unit, nutrition, viscosity and designer settings; no cost field yet
---

# Ingredient

One ingredient (`operation.Ingredient`): unit, nutrition for Nutri-Grade, pump viscosity, designer options.

## Why this shape

One record feeds three users: Nutri-Grade (sugar, saturated fat per 100), the machine (viscosity, density for g to mL) and the drink designer (code, share, colour, price).

## Shape

- Fields: `kiosk_backend/operation/models.py:79`
- g to mL by density: `kiosk_backend/operation/models.py:111`
- **ghost:** cost and supplier ("cost/supplier in the future", `kiosk_backend/operation/models.py:110`). Costs live only in the [business plan assumptions](../../../business/CONTEXT.md) today.

## Connected to

- **owned-by:** none (shared by all shops)
- **joins:** [Inventory](inventory.md), [Drink](drink.md) recipes, designer lines

## If you change this

- **Hits:** Nutri-Grade grades, designer options endpoint, machine recipe, QR drink codes (`code`)
- **Does not hit:** per-shop stock levels (that is Inventory)

## Surfaces

| Surface | Role |
|---|---|
| staff admin | write |
| designer screens | read |

## See

- Source: `kiosk_backend/operation/models.py`
