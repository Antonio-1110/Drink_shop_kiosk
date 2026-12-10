# effects - open these cards before a change

| If you are changing | Open first | Also check |
|---|---|---|
| an order status or move | [Order](../objects/orders/order.md), [order-to-cup](../processes/order-to-cup.md) | dashboard sold/awaiting lists; technician app actions (`kiosk_backend/technician/services.py`); kiosk-app/mobile-app status screens (screens work owns them) |
| a payment method or fee | [PaymentAttempt](../objects/orders/payment-attempt.md) | [business plan assumptions](../../business/CONTEXT.md), [payments doc](../../payments.md) |
| menu prices or recipes | [Drink](../objects/menu-stock/drink.md) | rerun the [business model](../../business/CONTEXT.md); Nutri-Grade tests |
| an ingredient field (nutrition, unit, cost) | [Ingredient](../objects/menu-stock/ingredient.md) | Nutri-Grade, designer, machine recipe |
| stock rules | [Inventory](../objects/menu-stock/inventory.md), [StockHold](../objects/orders/stock-hold.md) | late-payment path |
| the machine API | [Shop + Kiosk](../objects/shops-machines/shop-kiosk.md) | `edge/edge_service/backend.py`, `simulate_machine` |
| pickup lockers or the pickup screen | [Locker](../objects/shops-machines/locker.md), [order-to-cup](../processes/order-to-cup.md) | edge `check_lockers`, `kiosk-app/src/pickup/`, `/pickup` route in `edge/edge_service/server.py` |
| alerts or recovery timing | [background-jobs](../processes/background-jobs.md), [Alert](../objects/shops-machines/alert.md) | Docker worker |
| equipment choices | [hardware spec](../../hardware-spec.md) | business plan capex and power lines |

## Pointing in from outside the repo

These depend on paths here and break silently if they move:

- The project's Claude Doc master of the hardware spec (docs/hardware-spec.md is its snapshot).
- Kiosk edge computers serve `kiosk-app/dist` (`EDGE_UI_DIR`).
- GitHub issues #12 and #26-#62 name files by path.
