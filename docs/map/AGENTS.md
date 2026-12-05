# Repo map - what the backend's nouns are and what moves when you change one

A system map of `kiosk_backend/` and `edge/`, verified 2026-12-05 at commit f0cc720. The code is the source of truth; cards cite it and never restate it.

## Words that collide

| You will read | It means |
|---|---|
| Kiosk (model) | the **drink machine** behind a shop (`operation.Kiosk`), not the ordering screen |
| kiosk-app | the **ordering touchscreen** UI |
| Inventory | one ingredient's stock **at one shop** |
| Order.revenue | the order's **total price** |
| Drink designer | build-your-own drink; its items have no `drink`, only ingredient lines |
| PIN / pickup token | the 6-digit code / the QR token a customer collects with |
| dairy lock / sfa_locked | food-safety stop on chilled ingredients after a warm reading |

## Where to go

| To | Open |
|---|---|
| understand a noun | [objects/](objects/CONTEXT.md), then the cluster's `_index.md` |
| follow a flow (order, payment, machine, jobs) | [processes/](processes/CONTEXT.md) |
| plan a change | [effects/](effects/CONTEXT.md) |
| learn the universes and card rules | [CONTEXT.md](CONTEXT.md) |
