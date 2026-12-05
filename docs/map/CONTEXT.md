# Repo map - how to walk it

Cards are short and cite `path:line`. Status is the card's front matter: `verified` (with date and commit), `stale`, or `stub`.

| Universe | Meaning |
|---|---|
| live | in force; build against it |
| leftover | still present, not the main path (e.g. `ordering/pickup.py` `simulate_machine`, the old pickup simulator) |
| ghost | named but not wired (e.g. `Ingredient` "cost/supplier in the future") |

Clusters (by how an editor asks, not by Django app):

- `objects/orders/`: Order, PaymentAttempt, StockHold
- `objects/menu-stock/`: Drink, Ingredient, Inventory
- `objects/shops-machines/`: Shop + Kiosk, Alert

Schema: [_meta/schema.md](_meta/schema.md). New card: copy `_templates/object.md` or `_templates/process.md`, then run `python -I _tools/index.py docs/map/objects/<cluster>` from the repo root.

Not mapped (own their docs): `kiosk-app/`, `mobile-app/` (screen code, owned by the redesign work), `dashboard/` (reads orders, writes only through the services the cards name).

## Check
`python -I _tools/links.py` passes, and a card's citations still point at the lines they name. A card whose code moved is set to `stale` until re-verified.
