"""The technician app: phone-sized pages for staff who look after the unstaffed shops, at /tech/.

Signed-in staff only (the admin's login, with its lockout). Each page offers only what the staff
member's admin permissions allow. Changes are made in services.py."""
from datetime import datetime, time, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from checkout.models import PaymentAttempt
from operation import lockers as locker_rules
from operation.availability import closed_reason, heartbeat_fresh, modules_down
from operation.models import Alert, Drink, Inventory, Kiosk, Locker, LockerUnlock, Shop, StockMovement
from ordering import pickup
from ordering.models import Order

from . import services
from .i18n import LANGS, lang_of, tr
from .models import Entry

S = Order.Status
LANG_COOKIE = 'tech_lang'

CAN = {
    'orders': 'ordering.change_order',
    'refunds': 'checkout.change_paymentattempt',
    'stock': 'operation.change_inventory',
    'menu': 'operation.change_drink',
    'lockers': 'operation.change_locker',
    'machine': 'operation.change_kiosk',
    'log': 'technician.add_entry',
}


def _page(request, template, title, **context):
    lang = lang_of(request)
    return render(request, f"technician/{template}", {
        'lang': lang, 'langs': LANGS, 'title': tr(lang, title), 'now': timezone.now(),
        'can': {name: request.user.has_perm(perm) for name, perm in CAN.items()},
        'shops': Shop.objects.order_by('name'), **context})


def _need(request, what):
    if not request.user.has_perm(CAN[what]):
        raise PermissionDenied


def _say(request, result):
    lang = lang_of(request)
    text = tr(lang, result.message).format(**result.values)
    (messages.success if result.ok else messages.error)(request, text)


def _back(request, fallback):
    url = request.POST.get('next', '')
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}):
        return redirect(url)
    return redirect(fallback)


def set_language(request, code):
    if code not in LANGS:
        raise Http404
    response = _back(request, reverse('tech-home')) if request.method == 'POST' else redirect(
        request.GET.get('next') if url_has_allowed_host_and_scheme(request.GET.get('next', ''), {request.get_host()})
        else reverse('tech-home'))
    response.set_cookie(LANG_COOKIE, code, max_age=365 * 24 * 3600, samesite='Lax')
    return response


# --- home: what needs someone now ---

def _shop_state(shop, now):
    kiosk = Kiosk.objects.filter(shop=shop).first()
    closed = closed_reason(shop)
    return {
        'shop': shop, 'kiosk': kiosk, 'closed': closed[1] if closed else None,
        'online': bool(kiosk and heartbeat_fresh(kiosk, now)),
        'parts_down': modules_down(kiosk) if kiosk else [],
        'dairy_lock': bool(kiosk and kiosk.sfa_locked),
        'paused': bool(kiosk and kiosk.consecutive_failures),
    }


def home(request):
    now = timezone.now()
    problem_orders = (Order.objects.filter(Q(status=S.FAILED) | Q(status=S.REFUND_NEEDED,
                      payment_attempts__status=PaymentAttempt.Status.REFUND_NEEDED))
                      .select_related('shop').distinct().order_by('-time')[:20])
    waiting = (Order.objects.filter(status=S.READY, time__lt=now - timedelta(minutes=30))
               .select_related('shop').order_by('time')[:20])
    return _page(request, 'home.html', 'Today',
                 states=[_shop_state(shop, now) for shop in Shop.objects.order_by('name')],
                 alerts=Alert.objects.filter(resolved_at=None).select_related('shop'),
                 problem_orders=problem_orders, waiting=waiting,
                 open_entries=Entry.objects.filter(kind__in=Entry.OPENABLE, resolved_at=None)
                 .select_related('shop', 'order')[:20],
                 locker_problems=[(Shop.objects.filter(pk=shop_id).first(), lines)
                                  for shop_id, lines in locker_rules.problems(now).items()])


# --- orders ---

def orders(request):
    """Find an order: by number, pickup PIN, payment reference or customer id, plus shop/status/day."""
    q = request.GET.get('q', '').strip()
    found = Order.objects.select_related('shop').order_by('-time')
    if q:
        match = Q(payment_reference__iexact=q) | Q(payment_attempts__provider_ref__iexact=q) | Q(user_id__iexact=q)
        digits = q.lstrip('#')
        if digits.isdigit():
            match |= Q(pk=int(digits)) if len(digits) < 10 else Q()
            if len(digits) == 6:
                match |= Q(pickup_pin=digits)
        found = found.filter(match).distinct()
    shop = request.GET.get('shop', '')
    if shop.isdigit():
        found = found.filter(shop_id=int(shop))
    status = request.GET.get('status', '')
    if status in S.values:
        found = found.filter(status=status)
    day = request.GET.get('day', '')
    try:
        start = timezone.make_aware(datetime.combine(datetime.strptime(day, '%Y-%m-%d').date(), time.min))
        found = found.filter(time__gte=start, time__lt=start + timedelta(days=1))
    except ValueError:
        day = ''
    results = list(found[:50])
    if len(results) == 1 and q:
        return redirect('tech-order', results[0].pk)
    return _page(request, 'orders.html', 'Orders', results=results, q=q, shop_id=shop, status=status, day=day,
                 statuses=S.choices)


def _timeline(order):
    """Everything that happened to an order, oldest first: status changes, payments, locker doors and
    staff notes, each with who did it."""
    rows = [{'at': e.at, 'kind': 'status', 'title': e.get_to_status_display(), 'from': e.from_status,
             'who': e.actor or '-', 'detail': e.reason} for e in order.events.all()]
    for a in order.payment_attempts.all():
        rows.append({'at': a.created_at, 'kind': 'payment', 'title': f"{a.method} {a.amount}",
                     'who': 'payment', 'detail': a.get_status_display() + (f" · {a.note}" if a.note else '')})
    for u in LockerUnlock.objects.filter(order=order).select_related('locker'):
        rows.append({'at': u.requested_at, 'kind': 'locker', 'title': f"Locker {u.locker.number}",
                     'who': u.requested_by, 'detail': u.get_status_display() + (f" · {u.reason}" if u.reason else '')})
    for n in order.log_entries.all():
        rows.append({'at': n.at, 'kind': 'note', 'title': n.get_kind_display(), 'who': n.author_name,
                     'detail': n.text, 'entry': n})
    return sorted(rows, key=lambda r: r['at'])


def order(request, pk):
    order = get_object_or_404(Order.objects.select_related('shop'), pk=pk)
    items = order.items.select_related('drink').prefetch_related('custom_ingredients__ingredient')
    holding = locker_rules.lockers_of(order)
    open_for_pickup = order.status in (S.PAID, S.PREPARING, S.READY)
    return _page(request, 'order.html', 'Order', order=order, items=items, timeline=_timeline(order),
                 attempts=order.payment_attempts.order_by('created_at'), holding=holding,
                 show_code=open_for_pickup, qr=pickup.pickup_qr(order) if open_for_pickup and order.pickup_token else '',
                 can_refund=order.status in (S.FAILED, S.PAID, S.COLLECTED)
                 and order.payment_attempts.filter(status=PaymentAttempt.Status.SUCCEEDED).exclude(amount=0).exists(),
                 can_remake=order.status in services.REMAKE_FROM,
                 can_hand_over=open_for_pickup, can_pay=order.status in (S.PENDING, S.CANCELLED),
                 can_cancel=order.status == S.PENDING, remade=order.log_entries.filter(details__has_key='remake'),
                 entry_kinds=[(k, v) for k, v in Entry.Kind.choices if k in (Entry.Kind.NOTE, Entry.Kind.COMPLAINT)])


@require_POST
def order_act(request, pk):
    order = get_object_or_404(Order, pk=pk)
    what, note = request.POST.get('what'), request.POST.get('note', '').strip()
    user = request.user
    if what == 'note':
        _need(request, 'log')
        kind = request.POST.get('kind')
        if kind not in (Entry.Kind.NOTE, Entry.Kind.COMPLAINT) or not note:
            _say(request, services.Result(False, "Write the note first."))
        else:
            services.log(user, kind, note, order=order)
            _say(request, services.Result(True, "Note saved."))
    elif what == 'refunded':
        _need(request, 'refunds')
        attempt = get_object_or_404(PaymentAttempt, pk=request.POST.get('attempt'), order=order)
        _say(request, services.refunded_by_hand(attempt, user, note))
    elif what == 'refund':
        _need(request, 'refunds')
        _say(request, services.refund(order, user, note))
    elif what in ('mark_paid', 'cancel', 'remake', 'new_code', 'hand_over'):
        _need(request, 'orders')
        do = {'mark_paid': services.mark_paid, 'cancel': services.cancel, 'remake': services.remake,
              'new_code': services.new_pickup_code, 'hand_over': services.hand_over}[what]
        result = do(order, user, note)
        _say(request, result)
        if what == 'remake' and result:
            return redirect('tech-order', result.values['new'])
    else:
        _say(request, services.Result(False, "Unknown change."))
    return redirect('tech-order', order.pk)


# --- a shop: machine, lockers, fridges ---

def shop(request, pk):
    shop = get_object_or_404(Shop, pk=pk)
    now = timezone.now()
    chilled = (Inventory.objects.filter(shop=shop).select_related('ingredient')
               .exclude(min_safe_temp_c=None, max_safe_temp_c=None).order_by('ingredient__name'))
    return _page(request, 'shop.html', shop.name, s=_shop_state(shop, now),
                 lockers=Locker.objects.filter(shop=shop).select_related('order'),
                 chilled=chilled, lines=Inventory.objects.filter(shop=shop).select_related('ingredient')
                 .order_by('ingredient__name'),
                 alerts=Alert.objects.filter(shop=shop, resolved_at=None),
                 entries=Entry.objects.filter(shop=shop).select_related('order')[:15])


@require_POST
def shop_act(request, pk):
    shop = get_object_or_404(Shop, pk=pk)
    what, note, user = request.POST.get('what'), request.POST.get('note', '').strip(), request.user
    if what in ('clear_lock', 'resume'):
        _need(request, 'machine')
        kiosk = get_object_or_404(Kiosk, shop=shop)
        _say(request, (services.clear_dairy_lock if what == 'clear_lock' else services.resume_selling)(kiosk, user, note))
    elif what == 'locker':
        _need(request, 'lockers')
        locker = get_object_or_404(Locker, shop=shop, pk=request.POST.get('locker'))
        _say(request, services.locker_action(locker, request.POST.get('do'), user, note))
    elif what == 'temp':
        _need(request, 'log')
        inventory = get_object_or_404(Inventory, shop=shop, pk=request.POST.get('inventory'))
        _say(request, services.temperature_check(inventory, request.POST.get('temp', ''), user, note))
    elif what == 'cleaned':
        _need(request, 'log')
        inv = request.POST.get('inventory', '')
        inventory = get_object_or_404(Inventory, shop=shop, pk=inv) if inv else None
        _say(request, services.cleaned(shop, user, inventory, note))
    else:
        _say(request, services.Result(False, "Unknown change."))
    return redirect('tech-shop', shop.pk)


# --- stock ---

def stock(request):
    shops = Shop.objects.order_by('name')
    chosen = request.GET.get('shop', '')
    shop = shops.filter(pk=chosen).first() if chosen.isdigit() else shops.first()
    rows = (Inventory.objects.filter(shop=shop).select_related('ingredient').order_by('ingredient__name')
            if shop else Inventory.objects.none())
    movements = (StockMovement.objects.filter(inventory__shop=shop).select_related('inventory__ingredient', 'created_by')[:25]
                 if shop else [])
    return _page(request, 'stock.html', 'Stock', shop=shop, rows=rows, movements=movements)


@require_POST
def stock_act(request):
    _need(request, 'stock')
    inventory = get_object_or_404(Inventory.objects.select_related('ingredient', 'shop'), pk=request.POST.get('inventory'))
    _say(request, services.stock(inventory, request.POST.get('kind'), request.POST.get('amount', ''),
                                 request.user, request.POST.get('note', '')))
    return redirect(f"{reverse('tech-stock')}?shop={inventory.shop_id}#inv-{inventory.pk}")


# --- menu ---

def menu(request):
    drinks = Drink.objects.order_by('-is_active', 'category', 'name')
    return _page(request, 'menu.html', 'Menu', drinks=drinks,
                 changes=Entry.objects.filter(kind=Entry.Kind.CHANGE, details__has_key='drink')[:15])


@require_POST
def menu_act(request):
    _need(request, 'menu')
    drink = get_object_or_404(Drink, pk=request.POST.get('drink'))
    _say(request, services.edit_drink(drink, request.user, s_price=request.POST.get('s_price', ''),
                                      l_price=request.POST.get('l_price', ''),
                                      is_active=request.POST.get('is_active') == 'on', note=request.POST.get('note', '')))
    return redirect(f"{reverse('tech-menu')}#drink-{drink.pk}")


# --- logbook ---

LOG_KINDS = [k for k in Entry.Kind.values if k != Entry.Kind.CHANGE]


def logbook(request):
    entries = Entry.objects.select_related('shop', 'order', 'inventory__ingredient')
    kind, shop_id = request.GET.get('kind', ''), request.GET.get('shop', '')
    if kind in Entry.Kind.values:
        entries = entries.filter(kind=kind)
    if shop_id.isdigit():
        entries = entries.filter(shop_id=int(shop_id))
    if request.GET.get('open'):
        entries = entries.filter(kind__in=Entry.OPENABLE, resolved_at=None)
    return _page(request, 'log.html', 'Logbook', entries=entries[:100], kind=kind, shop_id=shop_id,
                 open_only=bool(request.GET.get('open')), kinds=Entry.Kind.choices,
                 new_kinds=[(k, v) for k, v in Entry.Kind.choices if k in LOG_KINDS])


@require_POST
def log_act(request):
    _need(request, 'log')
    user, what = request.user, request.POST.get('what')
    if what == 'resolve':
        entry = get_object_or_404(Entry, pk=request.POST.get('entry'))
        _say(request, services.resolve(entry, user, request.POST.get('note', '')))
        return _back(request, reverse('tech-log'))
    kind, text = request.POST.get('kind'), request.POST.get('note', '').strip()
    shop = Shop.objects.filter(pk=request.POST.get('shop') or None).first() if request.POST.get('shop', '').isdigit() else None
    if kind not in LOG_KINDS or not text:
        _say(request, services.Result(False, "Write the note first."))
    else:
        services.log(user, kind, text, shop=shop)
        _say(request, services.Result(True, "Note saved."))
    return _back(request, reverse('tech-log'))
