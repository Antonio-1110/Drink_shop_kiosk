"""Holding stock for unpaid orders and turning payments into paid orders.

The rules:
- Placing an order takes its ingredients off sellable stock (a StockHold per ingredient).
- The hold lasts while the order has an open PaymentAttempt, until that attempt expires. Each
  payment method sets its own time limit. With no open attempt (not started yet, or the last one
  failed), the customer gets PAYMENT_START_GRACE_MINUTES to start one. ORDER_MAX_HOLD_MINUTES caps
  the whole thing so an order can't hold stock forever.
- Cancelling (customer taps Cancel, or the hold runs out) puts the stock back.
- Before an expired attempt is given up on, the payment method is asked whether it was paid after
  all, so a missed notification never cancels a paid order.
- Every payment method confirms payment through confirm_payment. A payment that arrives after its
  order was cancelled gets the stock back if there is still enough, and is refunded if not.
"""
import logging
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import Exists, Max, OuterRef, Q
from django.utils import timezone

from operation.availability import locked_ingredient_ids
from operation.models import Inventory, StockMovement
from ordering.models import Order
from ordering.models import OrderItemIngredient
from ordering.status import change_status
from ordering.utils import add_needs, check_needs, menu_needs
from .models import PaymentAttempt, StockHold
from .providers import PROVIDERS, SUCCEEDED, FAILED

logger = logging.getLogger(__name__)

PAID = Order.Status.PAID
# attempts money has already been accounted for on (a repeat notification changes nothing)
SETTLED = [PaymentAttempt.Status.SUCCEEDED, PaymentAttempt.Status.REFUND_NEEDED, PaymentAttempt.Status.REFUNDED]
UNSETTLED = [PaymentAttempt.Status.OPEN, PaymentAttempt.Status.EXPIRED, PaymentAttempt.Status.CANCELLED,
             PaymentAttempt.Status.FAILED]

TOKEN_SALT = 'checkout.order'


class CheckoutError(Exception):
    pass


# --- order tokens: proof that the caller placed the order (order IDs are guessable) ---

def order_token(order):
    return signing.dumps(order.pk, salt=TOKEN_SALT)


def check_order_token(order, token):
    try:
        return signing.loads(token or '', salt=TOKEN_SALT) == order.pk
    except signing.BadSignature:
        return False


# --- stock holds ---

def order_needs(order):
    """{ingredient_id: amount} for everything in the order, menu and designer drinks alike."""
    menu = order.items.filter(drink__isnull=False).values_list('drink_id', 'size', 'sugar', 'ice')
    custom = OrderItemIngredient.objects.filter(order_item__order=order).values_list('ingredient_id', 'amount')
    return add_needs(menu_needs(menu), *({i: a} for i, a in custom))


def hold_stock(order, needed=None):
    """Takes the order's ingredients off sellable stock. Call inside a transaction, after locking
    the shop's inventory rows and checking there is enough."""
    needed = order_needs(order) if needed is None else needed
    inventories = Inventory.objects.filter(shop=order.shop, ingredient_id__in=needed)
    for inventory in inventories:
        quantity = needed[inventory.ingredient_id]
        if not quantity:
            continue  # e.g. no syrup in a 0% sugar drink
        inventory.adjust_stock(-quantity, StockMovement.Reason.ORDER, order=order)
        StockHold.objects.create(order=order, inventory=inventory, quantity=quantity)


def release_stock(order):
    for hold in order.stock_holds.select_for_update().filter(status=StockHold.Status.HELD):
        hold.inventory.adjust_stock(hold.quantity, StockMovement.Reason.RELEASE, order=order)
        hold.status = StockHold.Status.RELEASED
        hold.save(update_fields=['status', 'updated_at'])


def consume_stock(order):
    order.stock_holds.filter(status=StockHold.Status.HELD).update(
        status=StockHold.Status.CONSUMED, updated_at=timezone.now())


def hold_expires_at(order):
    """When the order's stock is released if it still isn't paid."""
    attempts = order.payment_attempts.all()
    open_until = attempts.filter(status=PaymentAttempt.Status.OPEN).aggregate(t=Max('expires_at'))['t']
    if open_until is None:
        # not started yet, or the last try failed: a short while to start (another) payment.
        # An attempt that simply expired earns no extra time.
        failed_at = attempts.filter(status=PaymentAttempt.Status.FAILED).aggregate(t=Max('updated_at'))['t']
        start = max(order.time, failed_at) if failed_at else order.time
        open_until = start + timedelta(minutes=settings.PAYMENT_START_GRACE_MINUTES)
    return min(open_until, order.time + timedelta(minutes=settings.ORDER_MAX_HOLD_MINUTES))


# --- payments ---

def start_payment(order, method, base_url=''):
    """Opens (or reuses) a payment attempt; returns (attempt, what the customer needs to pay).
    base_url: this backend's address as the customer's phone sees it, for methods that send the
    customer to a page. May raise CheckoutError, or PaymentUnavailable from the method."""
    provider = PROVIDERS[method]
    now = timezone.now()
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status != Order.Status.PENDING:
            raise CheckoutError("This order is no longer waiting for payment.")
        attempt = order.payment_attempts.filter(
            method=method, status=PaymentAttempt.Status.OPEN, expires_at__gt=now).first()
        if attempt is None:
            limit = order.time + timedelta(minutes=settings.ORDER_MAX_HOLD_MINUTES)
            expires_at = min(now + timedelta(minutes=provider.hold_minutes), limit)
            if expires_at <= now:
                raise CheckoutError("This order has run out of time to be paid.")
            attempt = PaymentAttempt.objects.create(
                order=order, method=method, amount=order.revenue, expires_at=expires_at)
    return attempt, provider.start(attempt, base_url)


def cancel_order(order, reason='', actor='system'):
    """Cancels an unpaid order and puts its stock back. False if it wasn't pending."""
    with transaction.atomic():
        if not change_status(order, Order.Status.CANCELLED, actor=actor, reason=reason):
            return False
        for attempt in order.payment_attempts.filter(status=PaymentAttempt.Status.OPEN):
            PROVIDERS[attempt.method].cancel(attempt)
            attempt.status = PaymentAttempt.Status.CANCELLED
            attempt.note = reason[:200]
            attempt.save(update_fields=['status', 'note', 'updated_at'])
        release_stock(order)
    return True


def confirm_payment(order, method, amount, provider_ref='', actor=None):
    """Records that money arrived. The one path every payment method uses. Safe to call twice
    for the same provider_ref. Returns the attempt; its status says what happened:
    SUCCEEDED (order is paid) or REFUND_NEEDED / REFUNDED (we couldn't take the payment)."""
    PROVIDERS[method]  # an unknown method fails here, before anything is written
    amount = Decimal(str(amount))
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        attempt = None
        if provider_ref:
            attempt = (PaymentAttempt.objects.select_for_update()
                       .filter(method=method, provider_ref=provider_ref).first())
            if attempt and attempt.status in SETTLED:
                return attempt  # a repeated notification
            if attempt and attempt.order_id != order.pk:
                raise CheckoutError(f"{method} payment {provider_ref} belongs to order {attempt.order_id}, not {order.pk}.")
        if attempt is None:
            # the attempt the payment method gave this reference to, if any; else the latest
            # one still waiting (or given up on: the money can arrive after we stop waiting)
            attempt = (order.payment_attempts.select_for_update()
                       .filter(method=method, status__in=UNSETTLED)
                       .filter(Q(provider_ref='') | Q(provider_ref=provider_ref))
                       .order_by('-created_at').first())
        if attempt is None:
            attempt = PaymentAttempt(order=order, method=method, amount=order.revenue, expires_at=timezone.now())
        attempt.amount = amount
        attempt.provider_ref = provider_ref

        problem = None
        paid = dict(actor=actor or f"payment:{method}", reason=f"Paid {amount} by {method}.",
                    payment_reference=provider_ref[:100])
        if amount != order.revenue:
            problem = f"Paid {amount}, order total is {order.revenue}."
        elif order.status == Order.Status.PENDING:
            change_status(order, PAID, **paid)
            consume_stock(order)
        elif order.status == Order.Status.CANCELLED:
            # paid after the hold ran out: take the order if the stock is still there
            list(Inventory.objects.select_for_update().filter(shop=order.shop))
            needed = order_needs(order)
            # ingredients under the dairy lock are off sale, so they count as sold out too
            if not check_needs(order.shop, needed) and not locked_ingredient_ids(order.shop) & set(needed):
                hold_stock(order, needed)
                change_status(order, PAID, **{**paid, 'reason': paid['reason'] + " Arrived after the order was cancelled."})
                consume_stock(order)
            else:
                problem = "Paid after the order was cancelled, and the ingredients have sold out or are off sale."
        else:
            problem = f"Order was already {order.get_status_display().lower()}."

        if problem is None:
            attempt.status = PaymentAttempt.Status.SUCCEEDED
        else:
            attempt.status = PaymentAttempt.Status.REFUND_NEEDED
            attempt.note = problem
        attempt.save()

    if attempt.status == PaymentAttempt.Status.REFUND_NEEDED:
        refund(attempt)
    return attempt


def refund_failed_order(order, reason='', actor='system'):
    """Gives the money back for a drink the machine couldn't make (FAILED -> REFUND_NEEDED).
    False if the order wasn't FAILED. The ingredients aren't put back: some may have been used,
    and staff count what's left."""
    with transaction.atomic():
        if not change_status(order, Order.Status.REFUND_NEEDED, actor=actor, reason=reason,
                             only_from=Order.Status.FAILED):
            return False
        attempts = list(order.payment_attempts.select_for_update().filter(status=PaymentAttempt.Status.SUCCEEDED))
        for attempt in attempts:
            attempt.status = PaymentAttempt.Status.REFUND_NEEDED
            attempt.note = (f"Drink couldn't be made. {reason}".strip())[:200]
            attempt.save(update_fields=['status', 'note', 'updated_at'])
    for attempt in attempts:
        refund(attempt)
    return True


def refund_unmade_order(order, reason='', actor='system'):
    """Gives the money back for a paid order the machine never started (PAID -> REFUND_NEEDED),
    e.g. when the shop couldn't make drinks for too long. Nothing was used, so its ingredients go
    back on sale. False if the order wasn't PAID (the machine took it in the meantime)."""
    with transaction.atomic():
        if not change_status(order, Order.Status.REFUND_NEEDED, actor=actor, reason=reason,
                             only_from=Order.Status.PAID):
            return False
        for hold in order.stock_holds.select_for_update().filter(status=StockHold.Status.CONSUMED):
            hold.inventory.adjust_stock(hold.quantity, StockMovement.Reason.RELEASE, order=order,
                                        note="Paid order refunded before it was made.")
            hold.status = StockHold.Status.RELEASED
            hold.save(update_fields=['status', 'updated_at'])
        attempts = list(order.payment_attempts.select_for_update().filter(status=PaymentAttempt.Status.SUCCEEDED))
        for attempt in attempts:
            attempt.status = PaymentAttempt.Status.REFUND_NEEDED
            attempt.note = (f"Drink wasn't made. {reason}".strip())[:200]
            attempt.save(update_fields=['status', 'note', 'updated_at'])
    for attempt in attempts:
        refund(attempt)
    return True


def refund_complaint(order, reason, actor):
    """Gives the money back for an order the customer already collected (a complaint: wrong or bad
    drink). The order keeps its COLLECTED status, since the drink was handed over; its payments
    become REFUND_NEEDED with the reason, then refunded like any other. Returns the attempts
    refunded, empty if nothing was paid or it isn't COLLECTED."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status != Order.Status.COLLECTED:
            return []
        attempts = list(order.payment_attempts.select_for_update().filter(status=PaymentAttempt.Status.SUCCEEDED)
                        .exclude(amount=0))
        for attempt in attempts:
            attempt.status = PaymentAttempt.Status.REFUND_NEEDED
            attempt.note = f"Complaint, refunded by {actor}: {reason}"[:200]
            attempt.save(update_fields=['status', 'note', 'updated_at'])
    for attempt in attempts:
        refund(attempt)
    return attempts


def refund(attempt):
    try:
        refunded = PROVIDERS[attempt.method].refund(attempt)
    except Exception:
        logger.exception("Refund failed for payment attempt %s", attempt.pk)
        refunded = False
    if refunded:
        PaymentAttempt.objects.filter(pk=attempt.pk).update(status=PaymentAttempt.Status.REFUNDED)
        attempt.status = PaymentAttempt.Status.REFUNDED
    else:
        # tried again every REFUND_RETRY_MINUTES (operation/recovery.py); staff see these in the admin
        # under Payment attempts, "Paid, needs refund", and get a "Refunds to make by hand" alert
        PaymentAttempt.objects.filter(pk=attempt.pk).update(updated_at=timezone.now())
        logger.error("Order %s: payment %s needs a refund by staff: %s",
                     attempt.order_id, attempt.pk, attempt.note)


def payment_failed(order, method, provider_ref=''):
    """The customer's payment didn't go through (declined, gave up). The order stays open for a
    short while (PAYMENT_START_GRACE_MINUTES) to try again."""
    attempts = PaymentAttempt.objects.filter(order=order, method=method, status=PaymentAttempt.Status.OPEN)
    if provider_ref and attempts.filter(provider_ref=provider_ref).exists():
        attempts.filter(provider_ref=provider_ref).update(
            status=PaymentAttempt.Status.FAILED, updated_at=timezone.now())
    else:
        attempts.filter(provider_ref='').update(
            status=PaymentAttempt.Status.FAILED, provider_ref=provider_ref, updated_at=timezone.now())


def _may_be_due(now):
    """Only the unpaid orders that could have run out by now, so the sweep every kiosk request
    makes doesn't look at each customer still paying (see hold_expires_at for the rules):
    one with an open payment past its expiry, one past ORDER_MAX_HOLD_MINUTES, or one with no
    open payment that is older than PAYMENT_START_GRACE_MINUTES."""
    attempts = PaymentAttempt.objects.filter(order=OuterRef('pk'), status=PaymentAttempt.Status.OPEN)
    grace = min(settings.PAYMENT_START_GRACE_MINUTES, settings.ORDER_MAX_HOLD_MINUTES)
    return (Exists(attempts.filter(expires_at__lte=now))
            | Q(time__lte=now - timedelta(minutes=settings.ORDER_MAX_HOLD_MINUTES))
            | (~Exists(attempts.filter(expires_at__gt=now)) & Q(time__lte=now - timedelta(minutes=grace))))


def expire_unpaid_orders(shop=None):
    """Cancels unpaid orders whose hold has run out and returns their stock. Checks with each
    payment method first, so a payment we weren't told about still counts. Returns how many
    orders were cancelled."""
    now = timezone.now()
    pending = Order.objects.filter(status=Order.Status.PENDING).filter(_may_be_due(now))
    if shop is not None:
        pending = pending.filter(shop=shop)
    cancelled = 0
    for order in pending:
        for attempt in order.payment_attempts.filter(status=PaymentAttempt.Status.OPEN, expires_at__lte=now):
            result = PROVIDERS[attempt.method].check_status(attempt)
            if result == SUCCEEDED:
                confirm_payment(order, attempt.method, attempt.amount, attempt.provider_ref)
            elif result == FAILED:
                payment_failed(order, attempt.method)
            else:
                if PaymentAttempt.objects.filter(pk=attempt.pk, status=PaymentAttempt.Status.OPEN).update(
                        status=PaymentAttempt.Status.EXPIRED, updated_at=now):
                    # stop the QR code / payment page taking money we've stopped waiting for
                    try:
                        PROVIDERS[attempt.method].cancel(attempt)
                    except Exception:
                        logger.exception("Couldn't cancel expired payment attempt %s", attempt.pk)
        order.refresh_from_db()
        if order.status == Order.Status.PENDING and hold_expires_at(order) <= now:
            cancelled += cancel_order(order, reason="Not paid in time.", actor="system")
    return cancelled
