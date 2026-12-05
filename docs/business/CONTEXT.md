# business - the business plan and its cost model

One job: keep the business plan's numbers true to one set of assumptions, and the plan readable by a person deciding where to spend money.

## Inputs
- Reference (every run): `assumptions.toml` (every price, fee, cost and scenario; the only home of numbers)
- Reference (every run): `../../kiosk_backend/operation/management/commands/seed_demo.py` (menu prices and recipes the assumptions copy)
- Reference (every run): `../hardware-spec.md` (equipment and open decisions behind the capex lines)

Do NOT load: the app code beyond `seed_demo.py`, the map, other docs.

## Process
1. If a price, fee or menu item changed, edit `assumptions.toml` (and its `source` note). Prices with `est.` are estimates; replace them with quotes when you have them.
2. Run `python docs/business/model.py` from the repo root (Python 3.11+, `pip install matplotlib`).
3. Update the figures quoted in `business-plan.md` from the regenerated `numbers.md`. numbers.md wins where they differ.

## Outputs
- `numbers.md` (generated tables; never edit by hand)
- `charts/*.png` (generated)
- `business-plan.md` (the narrative; edited by hand)

## Check
A person reads `business-plan.md` against `numbers.md`: every S$ figure in the plan appears in numbers.md, and the "checked" date in `assumptions.toml` is recent. When menu prices in `seed_demo.py` or the admin change, the plan is stale until the model is rerun.
