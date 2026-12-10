"""Pickup lockers: how a finished drink waits for its customer and how their code opens the door.

Like a parcel locker:

1. The machine makes the order, puts its cups in a compartment and reports READY with the locker
   number(s) (POST /ordering/orders/<id>/progress/ with "lockers": [3]). load() records that.
2. The customer types their PIN or scans their QR code at the pickup screen (POST /ordering/pickup/).
   The code is checked (ordering/pickup.py) and request_unlock() asks the machine to open the door.
3. The machine's edge service picks up the request (GET /operation/machine/lockers/), opens the door
   and reports OPENED or FAILED. The order becomes COLLECTED only once its door has really opened.
   The pickup screen follows the request by its id (GET /ordering/pickup/unlocks/<id>/).
4. When the door closes the machine says whether the compartment is empty. Empty frees the locker;
   a cup still inside keeps it, and the customer can open it again with the same code for
   LOCKER_REOPEN_MINUTES. After that staff are alerted to check it.

A shop without lockers (none configured and the machine reports none) hands orders over directly,
as before. With MACHINE_SIMULATOR on, the backend plays the machine: doors "open" at once.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ordering.models import Order
from ordering.status import change_status
from .models import Locker, LockerUnlock

logger = logging.getLogger(__name__)

L = Locker.State
U = LockerUnlock.Status


def load(order, numbers=None, actor='machine'):
    """Puts a READY order in the lockers the machine named. Without numbers (the simulator, or a
    machine that doesn't report them) it takes the shop's lowest free locker, if the shop has any.
    Returns the lockers used; empty means the order is handed over without a locker."""
    now = timezone.now()
    used = []
    with transaction.atomic():
        if numbers:
            for number in sorted(set(numbers)):
                locker, _ = Locker.objects.select_for_update().get_or_create(shop_id=order.shop_id, number=number)
                if locker.order_id not in (None, order.pk) and locker.state == L.HOLDING:
                    # the machine knows what's physically there; the old order's cups must be gone
                    logger.warning("%s still listed order %s; the machine put order %s in it",
                                   locker, locker.order_id, order.pk)
                used.append(locker)
        else:
            locker = (Locker.objects.select_for_update()
                      .filter(shop_id=order.shop_id, state=L.FREE).order_by('number').first())
            if locker:
                used.append(locker)
            elif Locker.objects.filter(shop_id=order.shop_id).exists():
                logger.warning("No free locker at shop %s for order %s; it will be handed over directly",
                               order.shop_id, order.pk)
        for locker in used:
            locker.state, locker.order, locker.loaded_at, locker.door_open = L.HOLDING, order, now, False
            locker.save(update_fields=['state', 'order', 'loaded_at', 'door_open'])
    if used:
        logger.info("Order %s in locker %s (%s)", order.pk, ', '.join(str(lk.number) for lk in used), actor)
    return used


def lockers_of(order):
    return list(Locker.objects.filter(order=order, state=L.HOLDING).order_by('number'))


def expire_stale(shop_id=None):
    """Requests the machine didn't answer in LOCKER_UNLOCK_TIMEOUT_SECONDS count as failed, so the
    customer is told and can try again, and the machine won't open a door nobody is waiting at."""
    cutoff = timezone.now() - timedelta(seconds=settings.LOCKER_UNLOCK_TIMEOUT_SECONDS)
    stale = LockerUnlock.objects.filter(status=U.PENDING, requested_at__lt=cutoff)
    if shop_id is not None:
        stale = stale.filter(locker__shop_id=shop_id)
    for unlock in stale.select_related('locker'):
        logger.error("Locker %s at shop %s: the machine didn't answer the request to open it",
                     unlock.locker.number, unlock.locker.shop_id)
    return stale.update(status=U.FAILED, done_at=timezone.now(), reason="The machine didn't answer in time.")


def _open_all(order, lockers, requested_by):
    unlocks = []
    for locker in lockers:
        # a second tap while the first request is still waiting gets the same request
        pending = LockerUnlock.objects.filter(locker=locker, order=order, status=U.PENDING).first()
        unlocks.append(pending or LockerUnlock.objects.create(locker=locker, order=order, requested_by=requested_by))
    if settings.MACHINE_SIMULATOR:
        unlocks = [finish_unlock(u, True, actor='simulator', reason="No machine connected; opened at once.")
                   for u in unlocks]
    return unlocks


def request_unlock(order, how):
    """Asks the machine to open the order's lockers for the customer (how: 'PIN' or 'QR code').
    Returns the unlock requests; empty when the order has no locker."""
    expire_stale(order.shop_id)
    lockers = lockers_of(order)
    return _open_all(order, lockers, f"pickup:{how}") if lockers else []


def can_reopen(order):
    """A customer whose door closed before they took everything may open it again for a while."""
    return (order.status == Order.Status.COLLECTED and order.collected_at is not None
            and timezone.now() - order.collected_at <= timedelta(minutes=settings.LOCKER_REOPEN_MINUTES)
            and bool(lockers_of(order)))


def reopen(order):
    expire_stale(order.shop_id)
    return _open_all(order, lockers_of(order), "pickup:reopen")


def staff_open(locker, username):
    """Staff open a door from the admin (to check or empty it). The order isn't marked collected."""
    unlock = LockerUnlock.objects.create(locker=locker, order=locker.order, requested_by=f"staff:{username}")
    if settings.MACHINE_SIMULATOR:
        finish_unlock(unlock, True, actor='simulator', reason="No machine connected; opened at once.")
    return unlock


def staff_hand_over(order, username):
    """Staff open an order's lockers for its customer (e.g. their code won't work). Unlike
    staff_open, the order becomes COLLECTED once the door has opened, as with the customer's code.
    Returns the unlock requests; empty when the order isn't READY in a locker."""
    if order.status != Order.Status.READY:
        return []
    expire_stale(order.shop_id)
    lockers = lockers_of(order)
    return _open_all(order, lockers, f"{HANDOVER_PREFIX}{username}") if lockers else []


# requested_by for a door staff open on the customer's behalf; counts as the customer collecting
HANDOVER_PREFIX = 'staff-handover:'


def mark_empty(lockers):
    """Staff emptied these compartments: free them for the next order. Returns how many."""
    return lockers.exclude(state=L.OUT_OF_SERVICE).update(state=L.FREE, order=None, loaded_at=None)


def take_out_of_service(lockers, username):
    return lockers.update(state=L.OUT_OF_SERVICE, note=f"Taken out of service by {username}"[:200])


def back_in_service(lockers):
    """A locker that still lists an order keeps it until it's emptied. Returns how many."""
    held = lockers.filter(state=L.OUT_OF_SERVICE).exclude(order=None).update(state=L.HOLDING, note='')
    free = lockers.filter(state=L.OUT_OF_SERVICE, order=None).update(state=L.FREE, note='')
    return held + free


def finish_unlock(unlock, opened, *, actor, reason=''):
    """Records the machine's answer. An opened door for a customer's request collects the order.
    Returns the unlock. Repeating the same answer changes nothing; a door that opened after the
    request had timed out still counts, since the machine knows best what it did."""
    with transaction.atomic():
        unlock = LockerUnlock.objects.select_for_update().select_related('locker').get(pk=unlock.pk)
        to = U.OPENED if opened else U.FAILED
        if unlock.status == to or unlock.status == U.OPENED:
            return unlock
        unlock.status, unlock.done_at, unlock.reason = to, timezone.now(), reason[:200]
        unlock.save(update_fields=['status', 'done_at', 'reason'])
        locker = unlock.locker
        if opened:
            Locker.objects.filter(pk=locker.pk).update(door_open=True)
            locker.door_open = True
        else:
            logger.error("Locker %s at shop %s didn't open: %s", locker.number, locker.shop_id, reason or "no reason")
    order = unlock.order
    if opened and order is not None and order.status == Order.Status.READY:
        if unlock.requested_by.startswith('pickup:'):
            how = f"with {unlock.requested_by.split(':', 1)[1]}"
        elif unlock.requested_by.startswith(HANDOVER_PREFIX):
            how = f"by staff ({unlock.requested_by[len(HANDOVER_PREFIX):]}) for the customer"
        else:
            return unlock
        change_status(order, Order.Status.COLLECTED, actor=actor,
                      reason=f"Locker {locker.number} opened {how}.", collected_at=timezone.now())
    return unlock


def door_report(locker, *, door_open, empty=None, fault=''):
    """What the machine says about a compartment after its door moved: closed and empty frees it;
    a fault takes it out of service until staff put it back."""
    fields = {'door_open': bool(door_open)}
    if fault:
        fields.update(state=L.OUT_OF_SERVICE, note=fault[:200])
        logger.error("%s out of service: %s", locker, fault)
    elif not door_open and empty and locker.state == L.HOLDING:
        fields.update(state=L.FREE, order=None, loaded_at=None)
    Locker.objects.filter(pk=locker.pk).update(**fields)
    for name, value in fields.items():
        setattr(locker, name, value)
    return locker


def unlock_view(unlock):
    """How an unlock request looks to the pickup screen."""
    return {'id': str(unlock.id), 'locker': unlock.locker.number, 'status': unlock.status,
            'order': unlock.order_id, 'reason': unlock.reason if unlock.status == U.FAILED else ''}


def problems(now):
    """{shop id: [what's wrong]} for the staff alerts: doors that didn't open, lockers out of service,
    and cups left behind in a locker after the customer collected."""
    found = {}
    since = now - timedelta(minutes=settings.LOCKER_ALERT_WINDOW_MINUTES)
    for unlock in (LockerUnlock.objects.filter(status=U.FAILED, done_at__gte=since).select_related('locker')
                   .order_by('done_at')):
        later_ok = LockerUnlock.objects.filter(locker=unlock.locker, status=U.OPENED,
                                               requested_at__gt=unlock.requested_at).exists()
        if not later_ok:
            found.setdefault(unlock.locker.shop_id, []).append(
                f"locker {unlock.locker.number} didn't open for order {unlock.order_id or '-'} ({unlock.reason})")
    for locker in Locker.objects.filter(state=L.OUT_OF_SERVICE):
        found.setdefault(locker.shop_id, []).append(f"locker {locker.number} out of service ({locker.note or 'no reason'})")
    left_before = now - timedelta(minutes=settings.LOCKER_REOPEN_MINUTES)
    for locker in Locker.objects.filter(state=L.HOLDING, order__status=Order.Status.COLLECTED,
                                        order__collected_at__lt=left_before):
        found.setdefault(locker.shop_id, []).append(
            f"locker {locker.number} still has a cup from collected order {locker.order_id}; check and empty it")
    return found
