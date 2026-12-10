"""What staff can do from the technician app. Each change goes through the code the rest of the
backend uses, so the house rules hold: order status only through ordering.status / checkout.services
(an OrderEvent names the staff member), stock only through Inventory.adjust_stock (a StockMovement),
fridge readings through Inventory.record_temperature. Every change is also written to the logbook
(technician.Entry, kind CHANGE) with who did it and what changed, so the app's actions are one
record.

Functions return (ok, message); the message is English, the view translates it. Messages with
{placeholders} are formatted after translating."""
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from checkout.models import PaymentAttempt
from checkout.services import (cancel_order, confirm_payment, hold_stock, order_needs, refund_complaint,
                               refund_failed_order, refund_unmade_order)
from operation import lockers
from operation.availability import locked_ingredient_ids
from operation.models import Drink, Inventory, Kiosk, Locker, StockMovement
from ordering import pickup
from ordering.models import Order, OrderItem, OrderItemIngredient
from ordering.status import change_status, record_placed
from ordering.utils import check_needs

from .models import Entry

S = Order.Status


class Result:
    """What an action did: ok, an English message with {placeholders}, and the values for them."""
    def __init__(self, ok, message, **values):
        self.ok, self.message, self.values = ok, message, values

    def __bool__(self):
        return self.ok


def actor(user):
    return f"staff:{user.get_username()}"


def log(user, kind, text, *, shop=None, order=None, inventory=None, details=None):
    return Entry.objects.create(
        kind=kind, text=text[:1000], shop=shop or (order.shop if order else inventory.shop if inventory else None),
        order=order, inventory=inventory, details=details or {}, author=user, author_name=user.get_username())


def change(user, text, **kwargs):
    return log(user, Entry.Kind.CHANGE, text, **kwargs)


# --- orders: customer service ---

def mark_paid(order, user, note=''):
    """The customer paid some other way (cash, a transfer staff checked)."""
    if order.status not in (S.PENDING, S.CANCELLED):
        return Result(False, "Order {order} isn't waiting for payment.", order=order.pk)
    attempt = confirm_payment(order, 'staff', order.revenue, provider_ref=f"staff-order-{order.pk}",
                              actor=actor(user))
    if attempt.status != PaymentAttempt.Status.SUCCEEDED:
        return Result(False, "Order {order} couldn't be marked paid: {why}", order=order.pk,
                      why=attempt.note or attempt.get_status_display())
    change(user, f"Marked paid. {note}".strip(), order=order)
    return Result(True, "Order {order} marked as paid.", order=order.pk)


def cancel(order, user, note=''):
    if not cancel_order(order, reason=f"Cancelled by staff. {note}".strip(), actor=actor(user)):
        return Result(False, "Order {order} isn't waiting for payment, so it can't be cancelled.", order=order.pk)
    change(user, f"Cancelled, stock returned. {note}".strip(), order=order)
    return Result(True, "Order {order} cancelled and its stock returned.", order=order.pk)


def refund(order, user, reason):
    """Gives the customer their money back, whatever stage the order is at:
    FAILED (not made) and PAID (not started) move to REFUND_NEEDED; a COLLECTED order is a
    complaint and keeps its status. The payment method refunds by itself where it can; otherwise the
    payment waits in 'refunds to make by hand'."""
    if not reason.strip():
        return Result(False, "Say why the order is refunded.")
    who = actor(user)
    if order.status == S.FAILED:
        done = refund_failed_order(order, reason=reason, actor=who)
    elif order.status == S.PAID:
        done = refund_unmade_order(order, reason=reason, actor=who)
    elif order.status == S.COLLECTED:
        done = bool(refund_complaint(order, reason=reason, actor=who))
    else:
        done = False
    if not done:
        return Result(False, "Order {order} can't be refunded now ({status}).", order=order.pk,
                      status=order.get_status_display())
    change(user, f"Refund started: {reason}", order=order)
    if order.payment_attempts.filter(status=PaymentAttempt.Status.REFUND_NEEDED).exists():
        return Result(True, "Refund recorded for order {order}. The payment method couldn't refund it by itself: "
                            "pay the customer back by hand, then press 'Refunded by hand'.", order=order.pk)
    return Result(True, "Order {order} refunded.", order=order.pk)


def refunded_by_hand(attempt, user, note=''):
    if not PaymentAttempt.objects.filter(pk=attempt.pk, status=PaymentAttempt.Status.REFUND_NEEDED).update(
            status=PaymentAttempt.Status.REFUNDED, updated_at=timezone.now()):
        return Result(False, "That payment doesn't need a refund.")
    change(user, f"Paid {attempt.amount} back by hand ({attempt.method}). {note}".strip(), order=attempt.order)
    return Result(True, "Payment for order {order} marked as refunded.", order=attempt.order_id)


# drinks staff can remake for free: handed over and complained about, or never made and refunded
REMAKE_FROM = (S.COLLECTED, S.REFUND_NEEDED)


def remake(order, user, reason):
    """A new, free order with the same drinks, at the same shop, for the same customer. The machine
    makes it like any paid order; the customer collects it with the new PIN. The original order is
    left as it is (refund it separately if the customer should also get their money back)."""
    if not reason.strip():
        return Result(False, "Say why the order is remade.")
    if order.status not in REMAKE_FROM:
        return Result(False, "Only a collected or refunded order can be remade (this one is {status}).",
                      status=order.get_status_display())
    who = actor(user)
    with transaction.atomic():
        list(Inventory.objects.select_for_update().filter(shop=order.shop))
        needed = order_needs(order)
        short = set(check_needs(order.shop, needed)) | (locked_ingredient_ids(order.shop) & set(needed))
        if short:
            names = ', '.join(sorted(Inventory.objects.filter(shop=order.shop, ingredient_id__in=short)
                                     .values_list('ingredient__name', flat=True))) or 'ingredients'
            return Result(False, "Not enough {names} at the shop to remake it.", names=names)
        new = Order.objects.create(shop=order.shop, user_id=order.user_id, revenue=Decimal('0'),
                                   item_quantity=order.item_quantity)
        for item in order.items.all():
            lines = list(item.custom_ingredients.all())
            copy = OrderItem.objects.create(
                order=new, drink=item.drink, size=item.size, sugar=item.sugar, ice=item.ice, unit_price=Decimal('0'),
                custom_settings={**item.custom_settings, 'remake_of': order.pk}, nutri_grade=item.nutri_grade,
                sugar_g_per_100ml=item.sugar_g_per_100ml, saturated_fat_g_per_100ml=item.saturated_fat_g_per_100ml)
            OrderItemIngredient.objects.bulk_create(
                OrderItemIngredient(order_item=copy, ingredient_id=line.ingredient_id, amount=line.amount,
                                    unit_price=Decimal('0')) for line in lines)
        record_placed(new, actor=who)
        hold_stock(new, needed)
        pickup.assign_pickup_codes(new)
    confirm_payment(new, 'staff', Decimal('0'), provider_ref=f"remake-{new.pk}", actor=who)
    change(user, f"Remade for free as order {new.pk}: {reason}", order=order, details={'remake': new.pk})
    change(user, f"Free remake of order {order.pk}: {reason}", order=new, details={'remake_of': order.pk})
    return Result(True, "Order {new} placed to remake order {order}. Give the customer PIN {pin}.",
                  new=new.pk, order=order.pk, pin=new.pickup_pin)


def new_pickup_code(order, user, note=''):
    """The customer lost their PIN or QR code: give the order new ones. The old ones stop working."""
    if order.status not in (S.PAID, S.PREPARING, S.READY):
        return Result(False, "Order {order} isn't waiting for pickup.", order=order.pk)
    pickup.assign_pickup_codes(order)
    change(user, f"New pickup code made. {note}".strip(), order=order)
    return Result(True, "New PIN for order {order}: {pin}. The old code no longer works.",
                  order=order.pk, pin=order.pickup_pin)


# the steps a paid order still has to go through before staff hand it over themselves
HAND_OVER_STEPS = {S.PAID: [S.PREPARING, S.READY], S.PREPARING: [S.READY], S.READY: []}


def hand_over(order, user, note=''):
    """The customer can't get their drink with their code. A READY order in a locker: ask the machine
    to open the door, and the order is collected when it opens. Otherwise (no locker, or staff are at
    the shop and gave the drink by hand) each remaining step is recorded as the staff member's."""
    who = actor(user)
    if order.status == S.READY and lockers.lockers_of(order):
        unlocks = lockers.staff_hand_over(order, user.get_username())
        numbers = ', '.join(str(u.locker.number) for u in unlocks)
        change(user, f"Opened locker {numbers} for the customer. {note}".strip(), order=order)
        order.refresh_from_db()
        if order.status == S.COLLECTED:
            return Result(True, "Locker {numbers} opened; order {order} collected.", numbers=numbers, order=order.pk)
        return Result(True, "Asked the machine to open locker {numbers}. The order is collected once it opens.",
                      numbers=numbers)
    steps = HAND_OVER_STEPS.get(order.status)
    if steps is None:
        return Result(False, "Order {order} isn't paid and waiting, so it can't be handed over.", order=order.pk)
    for step in steps:
        if not change_status(order, step, actor=who, reason="Made by staff."):
            return Result(False, "Order {order} changed meanwhile; look again.", order=order.pk)
    if not change_status(order, S.COLLECTED, actor=who, reason=f"Handed over by staff. {note}".strip()[:200],
                         collected_at=timezone.now()):
        return Result(False, "Order {order} changed meanwhile; look again.", order=order.pk)
    change(user, f"Handed over by hand. {note}".strip(), order=order)
    return Result(True, "Order {order} marked as collected.", order=order.pk)


# --- shops: machine and lockers ---

def clear_dairy_lock(kiosk, user, note=''):
    """Takes the dairy lock off once every chilled ingredient's last reading is safe again."""
    if not kiosk.sfa_locked:
        return Result(False, "The dairy lock isn't on.")
    warm = [str(inv.ingredient) for inv in Inventory.objects.filter(shop=kiosk.shop).select_related('ingredient')
            .exclude(min_safe_temp_c=None, max_safe_temp_c=None) if not inv.temperature_ok()]
    if warm:
        return Result(False, "Still outside the safe range: {names}. Record a new reading first.", names=', '.join(warm))
    old = kiosk.sfa_lock_reason
    Kiosk.objects.filter(pk=kiosk.pk).update(sfa_locked=False, sfa_lock_reason='')
    change(user, f"Dairy lock cleared (was: {old}). {note}".strip(), shop=kiosk.shop, details={'sfa_lock_reason': [old, '']})
    return Result(True, "Dairy lock cleared; chilled drinks are on sale again.")


def resume_selling(kiosk, user, note=''):
    if not kiosk.consecutive_failures:
        return Result(False, "The machine isn't paused for failed drinks.")
    Kiosk.objects.filter(pk=kiosk.pk).update(consecutive_failures=0)
    change(user, f"Machine checked, selling resumed after {kiosk.consecutive_failures} failed drinks. {note}".strip(),
           shop=kiosk.shop)
    return Result(True, "The machine can take orders again.")


LOCKER_ACTIONS = {
    'open': "Door opened to check or empty it",
    'empty': "Emptied, free for the next order",
    'out': "Taken out of service",
    'back': "Back in service",
}


def locker_action(locker, what, user, note=''):
    one = Locker.objects.filter(pk=locker.pk)
    if what == 'open':
        lockers.staff_open(locker, user.get_username())
        done = 1
    elif what == 'empty':
        done = lockers.mark_empty(one)
    elif what == 'out':
        done = lockers.take_out_of_service(one, user.get_username())
    elif what == 'back':
        done = lockers.back_in_service(one)
    else:
        return Result(False, "Unknown change.")
    if not done:
        return Result(False, "Locker {number} is {state}, so that doesn't apply.", number=locker.number,
                      state=locker.get_state_display())
    change(user, f"Locker {locker.number}: {LOCKER_ACTIONS[what]}. {note}".strip(), shop=locker.shop,
           order=locker.order, details={'locker': locker.number, 'action': what})
    return Result(True, "Locker {number}: done.", number=locker.number)


# --- records: stock, fridges, cleaning, menu ---

STOCK_KINDS = {
    'restock': (StockMovement.Reason.RESTOCK, 1),
    'waste': (StockMovement.Reason.WASTE, -1),
    'count': (StockMovement.Reason.ADJUSTMENT, None),  # the amount is the new level
}


def _decimal(value):
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


def stock(inventory, kind, amount, user, note=''):
    amount = _decimal(amount)
    if kind not in STOCK_KINDS or amount is None or amount < 0:
        return Result(False, "Enter an amount of 0 or more.")
    reason, sign = STOCK_KINDS[kind]
    delta = amount * sign if sign else amount - inventory.current_stock
    if not delta:
        return Result(False, "{name} is already at {level}.", name=str(inventory.ingredient), level=inventory.current_stock)
    if inventory.current_stock + delta < 0:
        return Result(False, "There is only {level} of {name}.", name=str(inventory.ingredient), level=inventory.current_stock)
    inventory.adjust_stock(delta, reason, note=f"Technician app. {note}".strip()[:200], user=user)
    return Result(True, "{name}: {delta:+} {unit}, now {level}.", name=str(inventory.ingredient), delta=delta,
                  unit=inventory.ingredient.unit_of_measure, level=inventory.current_stock)


def temperature_check(inventory, temp, user, note=''):
    """A reading staff took by hand. An unsafe one locks dairy drinks, like a probe reading."""
    temp = _decimal(temp)
    if temp is None or not Decimal('-40') <= temp <= Decimal('99'):
        return Result(False, "Enter the temperature in °C.")
    reading = inventory.record_temperature(temp)
    log(user, Entry.Kind.TEMP_CHECK, f"{inventory.ingredient}: {reading.temp_c} °C. {note}".strip(),
        inventory=inventory, details={'temp_c': str(reading.temp_c), 'within_bounds': reading.within_bounds})
    if not reading.within_bounds:
        return Result(False, "{name} at {temp} °C is outside its safe range: dairy drinks are locked.",
                      name=str(inventory.ingredient), temp=reading.temp_c)
    return Result(True, "{name}: {temp} °C recorded.", name=str(inventory.ingredient), temp=reading.temp_c)


def cleaned(shop, user, inventory=None, note=''):
    """A cleaning: of one ingredient's line (clean-in-place, dates it) or of the shop in general."""
    if inventory is not None:
        Inventory.objects.filter(pk=inventory.pk).update(last_cip_cleaned_at=timezone.now())
        text = f"Cleaned the {inventory.ingredient} line. {note}".strip()
    elif note.strip():
        text = note.strip()
    else:
        return Result(False, "Say what was cleaned.")
    log(user, Entry.Kind.CLEANING, text, shop=shop, inventory=inventory)
    return Result(True, "Cleaning recorded.")


MENU_FIELDS = ('s_price', 'l_price', 'is_active')


def edit_drink(drink, user, *, s_price, l_price, is_active, note=''):
    prices = {'s_price': _decimal(s_price), 'l_price': _decimal(l_price)}
    if any(p is None or not Decimal('0') < p < Decimal('100') for p in prices.values()):
        return Result(False, "Prices must be between 0 and 100.")
    new = {**{k: v.quantize(Decimal('0.01')) for k, v in prices.items()}, 'is_active': bool(is_active)}
    changed = {k: [str(getattr(drink, k)), str(v)] for k, v in new.items() if getattr(drink, k) != v}
    if not changed:
        return Result(False, "Nothing changed for {name}.", name=drink.name)
    Drink.objects.filter(pk=drink.pk).update(**{k: new[k] for k in changed})
    words = {'s_price': 'small', 'l_price': 'large', 'is_active': 'on sale'}
    change(user, f"Menu: {drink.name} " + ', '.join(f"{words[k]} {a} → {b}" for k, (a, b) in changed.items())
           + (f". {note}" if note.strip() else ''), details={'drink': drink.pk, **changed})
    return Result(True, "{name} updated.", name=drink.name)


def resolve(entry, user, resolution):
    if not entry.is_open:
        return Result(False, "That entry isn't open.")
    if not resolution.strip():
        return Result(False, "Say how it was resolved.")
    Entry.objects.filter(pk=entry.pk, resolved_at=None).update(
        resolved_at=timezone.now(), resolved_by=user.get_username(), resolution=resolution.strip()[:500])
    return Result(True, "Marked as resolved.")
