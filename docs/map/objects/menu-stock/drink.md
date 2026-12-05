---
type: object
cluster: menu-stock
universe: live
status: verified 2026-12-05 f0cc720
entity: kiosk_backend/operation/models.py
description: Menu drink with small/large price and recipe lines (DrinkIngredient)
---

# Drink

A menu drink (`operation.Drink`) with its recipe (`DrinkIngredient`); build-your-own prices live in `DesignerConfig`.

## Why this shape

The machine needs millilitres, not names: a recipe is ingredient amounts for 100% sugar and ice, and lines marked SUGAR or ICE scale with the customer's choice. Retired drinks are hidden with `is_active`, never deleted, so old orders keep their drink.

## Shape

- `s_price`, `l_price`, `category`, `is_active`: `kiosk_backend/operation/models.py:191`
- Recipe line + scaling FIXED/SUGAR/ICE: `kiosk_backend/operation/models.py:171`
- Designer prices and per-size amounts: `kiosk_backend/operation/models.py:243`
- Nutri-Grade from the recipe: `kiosk_backend/operation/health_metrics.py:120`
- Demo menu: `kiosk_backend/operation/management/commands/seed_demo.py:39`

## Connected to

- **owns:** DrinkIngredient
- **joins:** [Ingredient](ingredient.md), OrderItem in [Order](../orders/order.md)

## If you change this

- **Hits:** menu endpoint `kiosk_backend/ordering/views.py:51`, Nutri-Grade, machine recipe `kiosk_backend/operation/machine.py:144`, stock needs, [business plan](../../../business/CONTEXT.md) (menu prices and recipes are copied into its assumptions)
- **Does not hit:** past orders (they keep `unit_price` and the grade at sale)

## Surfaces

| Surface | Role |
|---|---|
| staff admin | write |
| kiosk-app, mobile-app | read menu |
| machine | reads recipe per order |

## See

- Source: `kiosk_backend/operation/models.py`
