---
type: object
cluster: orders
universe: live
status: verified 2026-12-05 f0cc720
entity: kiosk_backend/checkout/models.py
description: One try at paying for an order with one method; holds stock until it expires
---

# PaymentAttempt

One try at paying an order with one method (`checkout.PaymentAttempt`).

## Why this shape

Payment notices can arrive twice, late, or for the wrong amount. A unique (method, provider_ref) and one confirm path make repeats harmless, and a late payment either takes the order or is refunded automatically.

## Shape

- Status OPEN, SUCCEEDED, FAILED, EXPIRED, CANCELLED, REFUND_NEEDED, REFUNDED: `kiosk_backend/checkout/models.py:37`
- `expires_at` set by the method; stock stays held until then: `kiosk_backend/checkout/services.py:96`
- Unique provider_ref per method: `kiosk_backend/checkout/models.py:57`
- Methods: `PROVIDERS` `kiosk_backend/checkout/providers.py:124`; Stripe PayNow/GrabPay: `kiosk_backend/checkout/stripe_gateway.py`

## Connected to

- **owned-by:** [Order](order.md)
- **joins:** [StockHold](stock-hold.md) through the order
- **looks-like-but-is-not:** `Order.payment_reference` is a copy of the winning provider_ref, not the record

## If you change this

- **Hits:** `confirm_payment` `kiosk_backend/checkout/services.py:147`, refunds `kiosk_backend/checkout/services.py:250`, webhooks `kiosk_backend/checkout/views.py`, daily reconciliation (`check_orders`), [business plan](../../../business/CONTEXT.md) fee assumptions if methods change
- **Does not hit:** Order status rules (it calls `change_status`, never writes status)

## Surfaces

| Surface | Role |
|---|---|
| payment providers (webhooks) | write through `confirm_payment` |
| kiosk-app, mobile-app | start a payment, poll status |

## See

- Source: `kiosk_backend/checkout/models.py`, [docs/payments.md](../../../payments.md)
