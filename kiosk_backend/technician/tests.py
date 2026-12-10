import re
from decimal import Decimal
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import Client, override_settings

from checkout.models import PaymentAttempt
from checkout.services import confirm_payment
from operation import lockers
from operation.models import Alert, Drink, Kiosk, Locker, LockerUnlock, StockMovement
from ordering.models import Order, OrderEvent
from ordering.status import change_status
from ordering.tests import OrderingTestBase

from . import services
from .i18n import ZH
from .models import Entry

S = Order.Status
HERE = Path(__file__).parent


class TechBase(OrderingTestBase):
    def setUp(self):
        super().setUp()
        self.boss = get_user_model().objects.create_superuser('sam', password='pw')
        self.web = Client()
        self.web.force_login(self.boss)

    def place(self, drink=None, paid=False, ref=None):
        res = self.order((drink or self.green_tea, 0))
        self.assertEqual(res.status_code, 201, res.data)
        order = Order.objects.get(pk=res.data['id'])
        if paid:
            confirm_payment(order, 'paynow', order.revenue, provider_ref=ref or f"ref-{order.pk}")
            order.refresh_from_db()
        return order

    def made(self, order, to=S.READY):
        for step in (S.PREPARING, S.READY, S.COLLECTED):
            change_status(order, step, actor='machine:M1')
            if step == to:
                break
        return order

    def act(self, order, what, **data):
        return self.web.post(f'/tech/orders/{order.pk}/act/', {'what': what, **data}, follow=True)

    def said(self, response):
        return [str(m) for m in response.context['messages']]


class AccessTests(TechBase):
    def test_needs_a_staff_login(self):
        res = Client().get('/tech/')
        self.assertEqual(res.status_code, 302)
        self.assertIn('/admin/login/', res['Location'])

    def test_staff_without_permissions_see_pages_but_cannot_change_anything(self):
        clerk = get_user_model().objects.create_user('kim', password='pw', is_staff=True)
        web = Client()
        web.force_login(clerk)
        order = self.place(paid=True)
        page = web.get(f'/tech/orders/{order.pk}/')
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="what" value="refund"')
        for url, data in [(f'/tech/orders/{order.pk}/act/', {'what': 'refund', 'note': 'x'}),
                          (f'/tech/orders/{order.pk}/act/', {'what': 'hand_over'}),
                          ('/tech/stock/act/', {'inventory': self.tea_stock.pk, 'kind': 'restock', 'amount': '5'}),
                          ('/tech/menu/act/', {'drink': self.green_tea.pk, 's_price': '1', 'l_price': '2'}),
                          ('/tech/log/act/', {'kind': 'NOTE', 'note': 'hi'})]:
            self.assertEqual(web.post(url, data).status_code, 403, url)
        order.refresh_from_db()
        self.assertEqual(order.status, S.PAID)

    def test_every_page_opens(self):
        Kiosk.objects.create(shop=self.shop, machine_id='M1')
        order = self.place()
        for url in ['/tech/', '/tech/orders/', f'/tech/orders/{order.pk}/', f'/tech/shops/{self.shop.pk}/',
                    '/tech/stock/', f'/tech/stock/?shop={self.shop.pk}', '/tech/menu/', '/tech/log/',
                    '/tech/log/?open=1&kind=COMPLAINT&shop=1']:
            self.assertEqual(self.web.get(url).status_code, 200, url)


class LanguageTests(TechBase):
    def test_switch_to_chinese_and_back(self):
        res = self.web.get('/tech/lang/zh/?next=/tech/orders/')
        self.assertEqual(res['Location'], '/tech/orders/')
        self.assertContains(self.web.get('/tech/'), '需要处理')
        self.web.get('/tech/lang/en/?next=https://evil.example/')
        self.assertContains(self.web.get('/tech/'), 'Needs attention')
        self.assertEqual(self.web.get('/tech/lang/fr/').status_code, 404)

    def test_chinese_browser_starts_in_chinese(self):
        self.assertContains(self.web.get('/tech/', HTTP_ACCEPT_LANGUAGE='zh-CN,zh;q=0.9'), '今日')

    def test_messages_are_translated(self):
        self.web.cookies['tech_lang'] = 'zh'
        order = self.place()
        res = self.act(order, 'cancel')
        self.assertIn(f'订单 {order.pk} 已取消，库存已退回。', self.said(res))

    def test_every_string_has_a_chinese_translation(self):
        used = set()
        for template in (HERE / 'templates' / 'technician').glob('*.html'):
            used |= {m[1] for m in re.findall(r"""\{% t (["'])(.*?)\1 %\}""", template.read_text())}
        source = (HERE / 'services.py').read_text() + (HERE / 'views.py').read_text()
        for message in re.findall(r'Result\((?:True|False), ((?:"[^"]*"\s*)+)', source):
            used.add(''.join(re.findall(r'"([^"]*)"', message)))
        used |= {label for model in (Order.Status, Entry.Kind, Alert.Kind, Locker.State, PaymentAttempt.Status,
                                     StockMovement.Reason, Kiosk.Status, Drink.Category)
                 for label in model.labels}
        self.assertEqual(sorted(used - set(ZH)), [])


class FindOrderTests(TechBase):
    def test_find_by_number_pin_or_payment_reference(self):
        order = self.place(paid=True, ref='PAYNOW-778')
        other = self.place()
        for q in (str(order.pk), f'#{order.pk}', order.pickup_pin, 'paynow-778'):
            res = self.web.get('/tech/orders/', {'q': q})
            self.assertRedirects(res, f'/tech/orders/{order.pk}/', msg_prefix=q)
        res = self.web.get('/tech/orders/', {'status': 'PENDING', 'shop': self.shop.pk,
                                             'day': other.time.astimezone().strftime('%Y-%m-%d')})
        self.assertEqual([o.pk for o in res.context['results']], [other.pk])
        res = self.web.get('/tech/orders/', {'q': 'nobody', 'day': 'not-a-day'})
        self.assertEqual(res.context['results'], [])

    def test_order_page_shows_timeline_and_pickup_code(self):
        order = self.place(paid=True)
        services.log(self.boss, Entry.Kind.COMPLAINT, "Says it's too sweet", order=order)
        page = self.web.get(f'/tech/orders/{order.pk}/')
        kinds = [row['kind'] for row in page.context['timeline']]
        self.assertEqual(kinds[:1], ['status'])
        self.assertIn('payment', kinds)
        self.assertIn('note', kinds)
        self.assertContains(page, order.pickup_pin)
        self.assertContains(page, "too sweet")
        self.assertContains(self.web.get('/tech/'), "too sweet")  # open complaints are on the home page

    def test_pickup_code_hidden_once_collected(self):
        order = self.made(self.place(paid=True), S.COLLECTED)
        self.assertNotContains(self.web.get(f'/tech/orders/{order.pk}/'), order.pickup_pin)


class CustomerServiceTests(TechBase):
    def test_refund_a_failed_drink(self):
        order = self.place(paid=True)
        change_status(order, S.PREPARING, actor='machine')
        change_status(order, S.FAILED, actor='machine', reason='Sealer jammed')
        self.assertContains(self.web.get('/tech/'), f'#{order.pk}')
        self.assertIn("Say why the order is refunded.", self.said(self.act(order, 'refund', note=' ')))
        res = self.act(order, 'refund', note='Sealer jammed, customer waited')
        order.refresh_from_db()
        self.assertEqual(order.status, S.REFUND_NEEDED)
        self.assertEqual(order.events.last().actor, 'staff:sam')
        # PayNow can't refund by itself, so staff pay back by hand and say so
        self.assertIn('pay the customer back by hand', self.said(res)[0])
        attempt = order.payment_attempts.get()
        self.assertEqual(attempt.status, PaymentAttempt.Status.REFUND_NEEDED)
        res = self.act(order, 'refunded', attempt=attempt.pk, note='PayNow back to 9xxx')
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, PaymentAttempt.Status.REFUNDED)
        self.assertIn("That payment doesn't need a refund.",
                      self.said(self.act(order, 'refunded', attempt=attempt.pk)))
        self.assertEqual(Entry.objects.filter(order=order, kind=Entry.Kind.CHANGE).count(), 2)

    def test_refund_a_paid_order_not_made_returns_the_stock(self):
        order = self.place(paid=True)
        self.tea_stock.refresh_from_db()
        before = self.tea_stock.current_stock
        self.act(order, 'refund', note='Shop closed, customer left')
        order.refresh_from_db()
        self.tea_stock.refresh_from_db()
        self.assertEqual(order.status, S.REFUND_NEEDED)
        self.assertEqual(self.tea_stock.current_stock, before + 300)

    def test_complaint_refund_keeps_the_order_collected(self):
        order = self.made(self.place(paid=True), S.COLLECTED)
        self.act(order, 'refund', note='Wrong drink')
        order.refresh_from_db()
        self.assertEqual(order.status, S.COLLECTED)
        attempt = order.payment_attempts.get()
        self.assertEqual(attempt.status, PaymentAttempt.Status.REFUND_NEEDED)
        self.assertIn('Wrong drink', attempt.note)

    def test_cannot_refund_an_unpaid_order(self):
        order = self.place()
        res = self.act(order, 'refund', note='why not')
        self.assertIn(f"Order {order.pk} can't be refunded now (Waiting for payment).", self.said(res))

    def test_remake_a_collected_drink_for_free(self):
        order = self.made(self.place(self.milk_tea, paid=True), S.COLLECTED)
        self.milk_stock.adjust_stock(500, StockMovement.Reason.RESTOCK)
        self.assertIn("Say why the order is remade.", self.said(self.act(order, 'remake')))
        res = self.act(order, 'remake', note='Pearls were hard')
        new = Order.objects.exclude(pk=order.pk).get()
        self.assertRedirects(res, f'/tech/orders/{new.pk}/')
        self.assertEqual((new.status, new.revenue, new.shop_id), (S.PAID, Decimal('0'), order.shop_id))
        self.assertEqual(new.events.first().actor, 'staff:sam')
        self.assertTrue(new.pickup_pin)
        self.assertIn(new.pickup_pin, self.said(res)[0])
        self.assertEqual(new.stock_holds.count(), 2)
        self.assertEqual(new.items.get().drink, self.milk_tea)
        self.assertContains(self.web.get(f'/tech/orders/{order.pk}/'), f'/tech/orders/{new.pk}/')

    def test_remake_needs_stock_and_a_finished_order(self):
        order = self.made(self.place(self.milk_tea, paid=True), S.COLLECTED)
        self.assertIn("Only a collected or refunded order can be remade (this one is Waiting for payment).",
                      self.said(self.act(self.place(), 'remake', note='x')))
        self.milk_stock.adjust_stock(-self.milk_stock.current_stock, StockMovement.Reason.WASTE)
        self.assertIn("Not enough Milk at the shop to remake it.", self.said(self.act(order, 'remake', note='x')))

    def test_new_pickup_code(self):
        order = self.place(paid=True)
        old = order.pickup_pin
        res = self.act(order, 'new_code', note='Lost the receipt')
        order.refresh_from_db()
        self.assertNotEqual(order.pickup_pin, old)
        self.assertIn(order.pickup_pin, self.said(res)[0])
        cancelled = self.place()
        self.act(cancelled, 'cancel')
        self.assertIn(f"Order {cancelled.pk} isn't waiting for pickup.", self.said(self.act(cancelled, 'new_code')))

    def test_hand_over_without_a_locker(self):
        order = self.place(paid=True)
        self.act(order, 'hand_over', note='Gave it at the counter')
        order.refresh_from_db()
        self.assertEqual(order.status, S.COLLECTED)
        self.assertEqual(list(order.events.values_list('to_status', 'actor'))[-3:],
                         [(S.PREPARING, 'staff:sam'), (S.READY, 'staff:sam'), (S.COLLECTED, 'staff:sam')])
        self.assertIn(f"Order {order.pk} isn't paid and waiting, so it can't be handed over.",
                      self.said(self.act(order, 'hand_over')))

    @override_settings(MACHINE_SIMULATOR=False)
    def test_open_the_customers_locker(self):
        Locker.objects.create(shop=self.shop, number=4)
        order = self.made(self.place(paid=True))
        lockers.load(order)
        res = self.act(order, 'hand_over', note='PIN not accepted')
        self.assertIn("Asked the machine to open locker 4.", self.said(res)[0])
        unlock = LockerUnlock.objects.get()
        self.assertEqual(unlock.requested_by, 'staff-handover:sam')
        order.refresh_from_db()
        self.assertEqual(order.status, S.READY)  # not until the door opens
        lockers.finish_unlock(unlock, True, actor='machine:M1')
        order.refresh_from_db()
        self.assertEqual(order.status, S.COLLECTED)
        self.assertIn('by staff (sam) for the customer', order.events.last().reason)

    @override_settings(MACHINE_SIMULATOR=True)
    def test_open_the_customers_locker_with_the_simulator(self):
        Locker.objects.create(shop=self.shop, number=2)
        order = self.made(self.place(paid=True))
        lockers.load(order)
        res = self.act(order, 'hand_over')
        self.assertIn(f"Locker 2 opened; order {order.pk} collected.", self.said(res))

    def test_mark_paid_and_cancel(self):
        order = self.place()
        self.act(order, 'mark_paid', note='Cash')
        order.refresh_from_db()
        self.assertEqual(order.status, S.PAID)
        self.assertIn(f"Order {order.pk} isn't waiting for payment.", self.said(self.act(order, 'mark_paid')))
        self.assertIn(f"Order {order.pk} isn't waiting for payment, so it can't be cancelled.",
                      self.said(self.act(order, 'cancel')))
        other = self.place()
        self.act(other, 'cancel', note='Customer changed their mind')
        other.refresh_from_db()
        self.assertEqual(other.status, S.CANCELLED)

    def test_mark_paid_reports_when_the_stock_is_gone(self):
        order = self.place(self.milk_tea)
        self.act(order, 'cancel')
        self.milk_stock.adjust_stock(-self.milk_stock.current_stock, StockMovement.Reason.WASTE)
        res = self.act(order, 'mark_paid')
        self.assertIn(f"Order {order.pk} couldn't be marked paid", self.said(res)[0])

    def test_notes_and_complaints_on_an_order(self):
        order = self.place()
        self.assertIn("Write the note first.", self.said(self.act(order, 'note', kind='NOTE', note='')))
        self.act(order, 'note', kind='COMPLAINT', note='Cup was leaking')
        entry = Entry.objects.get(kind=Entry.Kind.COMPLAINT)
        self.assertEqual((entry.order, entry.shop, entry.author_name), (order, self.shop, 'sam'))
        self.assertTrue(entry.is_open)
        self.assertIn("Unknown change.", self.said(self.act(order, 'teleport')))


@override_settings(MACHINE_SIMULATOR=False)
class ShopTests(TechBase):
    def setUp(self):
        super().setUp()
        self.kiosk = Kiosk.objects.create(shop=self.shop, machine_id='M1')
        self.milk_stock.max_safe_temp_c = Decimal('4.0')
        self.milk_stock.save()

    def shop_act(self, what, **data):
        return self.web.post(f'/tech/shops/{self.shop.pk}/act/', {'what': what, **data}, follow=True)

    def test_dairy_lock_clears_only_once_the_fridge_is_cold(self):
        res = self.shop_act('temp', inventory=self.milk_stock.pk, temp='7.5')
        self.assertIn("Milk at 7.5 °C is outside its safe range: dairy drinks are locked.", self.said(res))
        self.kiosk.refresh_from_db()
        self.assertTrue(self.kiosk.sfa_locked)
        self.assertContains(self.web.get('/tech/'), 'Dairy lock on')
        self.assertIn("Still outside the safe range: Milk. Record a new reading first.",
                      self.said(self.shop_act('clear_lock')))
        self.assertIn("Enter the temperature in °C.", self.said(self.shop_act('temp', inventory=self.milk_stock.pk, temp='cold')))
        self.shop_act('temp', inventory=self.milk_stock.pk, temp='3.1', note='Door was ajar')
        self.assertIn("Dairy lock cleared; chilled drinks are on sale again.",
                      self.said(self.shop_act('clear_lock', note='Closed the door')))
        self.kiosk.refresh_from_db()
        self.assertFalse(self.kiosk.sfa_locked)
        self.assertIn("The dairy lock isn't on.", self.said(self.shop_act('clear_lock')))
        self.assertEqual(Entry.objects.filter(kind=Entry.Kind.TEMP_CHECK).count(), 2)
        self.assertTrue(Entry.objects.filter(kind=Entry.Kind.CHANGE, text__startswith='Dairy lock cleared').exists())

    def test_resume_selling_after_failed_drinks(self):
        self.kiosk.consecutive_failures = 3
        self.kiosk.save()
        self.assertIn("The machine can take orders again.", self.said(self.shop_act('resume')))
        self.kiosk.refresh_from_db()
        self.assertEqual(self.kiosk.consecutive_failures, 0)
        self.assertIn("The machine isn't paused for failed drinks.", self.said(self.shop_act('resume')))

    def test_locker_actions(self):
        locker = Locker.objects.create(shop=self.shop, number=1)
        order = self.made(self.place(paid=True))
        lockers.load(order)
        self.shop_act('locker', locker=locker.pk, do='open')
        self.assertEqual(LockerUnlock.objects.get().requested_by, 'staff:sam')
        self.shop_act('locker', locker=locker.pk, do='empty')
        locker.refresh_from_db()
        self.assertEqual((locker.state, locker.order), (Locker.State.FREE, None))
        self.shop_act('locker', locker=locker.pk, do='out', note='Door hinge broken')
        locker.refresh_from_db()
        self.assertEqual(locker.state, Locker.State.OUT_OF_SERVICE)
        self.assertContains(self.web.get(f'/tech/shops/{self.shop.pk}/'), 'Out of service')
        self.assertIn("Locker 1 is Out of service, so that doesn't apply.",
                      self.said(self.shop_act('locker', locker=locker.pk, do='empty')))
        self.shop_act('locker', locker=locker.pk, do='back')
        locker.refresh_from_db()
        self.assertEqual(locker.state, Locker.State.FREE)
        self.assertIn("Unknown change.", self.said(self.shop_act('locker', locker=locker.pk, do='explode')))
        self.assertEqual(Entry.objects.filter(kind=Entry.Kind.CHANGE, shop=self.shop).count(), 4)

    def test_cleaning(self):
        self.shop_act('cleaned', inventory=self.milk_stock.pk)
        self.milk_stock.refresh_from_db()
        self.assertIsNotNone(self.milk_stock.last_cip_cleaned_at)
        self.assertIn("Say what was cleaned.", self.said(self.shop_act('cleaned')))
        self.shop_act('cleaned', note='Wiped the pickup area')
        self.assertEqual(Entry.objects.filter(kind=Entry.Kind.CLEANING).count(), 2)
        self.assertIn("Unknown change.", self.said(self.shop_act('dance')))

    def test_home_lists_alerts_and_locker_problems(self):
        Alert.objects.create(kind=Alert.Kind.LOW_STOCK, shop=self.shop, message='Milk low')
        Locker.objects.create(shop=self.shop, number=9, state=Locker.State.OUT_OF_SERVICE, note='Jammed')
        page = self.web.get('/tech/')
        self.assertContains(page, 'Milk low')
        self.assertContains(page, 'locker 9 out of service')


class RecordTests(TechBase):
    def stock(self, kind, amount, inventory=None):
        return self.web.post('/tech/stock/act/', {'inventory': (inventory or self.tea_stock).pk, 'kind': kind,
                                                  'amount': amount, 'note': 'Weekly visit'}, follow=True)

    def test_restock_waste_and_count(self):
        self.stock('restock', '500')
        self.stock('waste', '100')
        res = self.stock('count', '1250')
        self.assertIn("Tea: -150.00 mL, now 1250.00.", self.said(res))
        self.tea_stock.refresh_from_db()
        self.assertEqual(self.tea_stock.current_stock, Decimal('1250'))
        moves = list(self.tea_stock.movements.order_by('created_at', 'pk').values_list('reason', 'change', 'created_by'))
        self.assertEqual(moves, [('RESTOCK', Decimal('500'), self.boss.pk), ('WASTE', Decimal('-100'), self.boss.pk),
                                 ('ADJUST', Decimal('-150'), self.boss.pk)])
        self.assertIn("Enter an amount of 0 or more.", self.said(self.stock('restock', '-1')))
        self.assertIn("Enter an amount of 0 or more.", self.said(self.stock('restock', 'lots')))
        self.assertIn("Tea is already at 1250.00.", self.said(self.stock('count', '1250')))
        self.assertIn("There is only 1250.00 of Tea.", self.said(self.stock('waste', '5000')))

    def test_edit_menu_prices_and_take_a_drink_off_sale(self):
        res = self.web.post('/tech/menu/act/', {'drink': self.green_tea.pk, 's_price': '2.80', 'l_price': '3.00',
                                                'note': 'Tea price up'}, follow=True)
        self.assertIn("Green Tea updated.", self.said(res))
        self.green_tea.refresh_from_db()
        self.assertEqual((self.green_tea.s_price, self.green_tea.is_active), (Decimal('2.80'), False))
        entry = Entry.objects.get(kind=Entry.Kind.CHANGE)
        self.assertEqual(entry.details['s_price'], ['2.50', '2.80'])
        self.assertEqual(entry.details['is_active'], ['True', 'False'])
        self.assertContains(self.web.get('/tech/menu/'), 'Tea price up')
        same = {'drink': self.green_tea.pk, 's_price': '2.80', 'l_price': '3.00'}
        self.assertIn("Nothing changed for Green Tea.", self.said(self.web.post('/tech/menu/act/', same, follow=True)))
        bad = {**same, 's_price': '0'}
        self.assertIn("Prices must be between 0 and 100.", self.said(self.web.post('/tech/menu/act/', bad, follow=True)))

    def test_logbook_write_filter_and_resolve(self):
        res = self.web.post('/tech/log/act/', {'kind': 'INCIDENT', 'shop': self.shop.pk, 'note': 'Water on the floor',
                                               'next': '/tech/log/'}, follow=True)
        self.assertIn("Note saved.", self.said(res))
        self.web.post('/tech/log/act/', {'kind': 'VISIT', 'note': 'Weekly visit'})
        self.assertIn("Write the note first.",
                      self.said(self.web.post('/tech/log/act/', {'kind': 'CHANGE', 'note': 'sneaky'}, follow=True)))
        incident = Entry.objects.get(kind=Entry.Kind.INCIDENT)
        page = self.web.get('/tech/log/', {'open': '1'})
        self.assertEqual(list(page.context['entries']), [incident])
        self.assertIn("Say how it was resolved.", self.said(self.web.post(
            '/tech/log/act/', {'what': 'resolve', 'entry': incident.pk, 'note': ''}, follow=True)))
        self.web.post('/tech/log/act/', {'what': 'resolve', 'entry': incident.pk, 'note': 'Mopped, pipe tightened',
                                         'next': 'https://evil.example/'})
        incident.refresh_from_db()
        self.assertEqual((incident.is_open, incident.resolved_by), (False, 'sam'))
        self.assertIn("That entry isn't open.", self.said(self.web.post(
            '/tech/log/act/', {'what': 'resolve', 'entry': incident.pk, 'note': 'again'}, follow=True)))
        self.assertEqual(len(self.web.get('/tech/log/', {'kind': 'VISIT'}).context['entries']), 1)
        self.assertEqual(len(self.web.get('/tech/log/', {'shop': self.shop.pk}).context['entries']), 1)


class EntryAdminTests(TechBase):
    def test_logbook_is_read_only_in_the_admin(self):
        entry = services.log(self.boss, Entry.Kind.NOTE, 'hello', inventory=self.tea_stock)
        self.assertEqual(entry.shop, self.shop)
        self.assertEqual(self.web.get('/admin/technician/entry/').status_code, 200)
        self.assertEqual(self.web.get('/admin/technician/entry/add/').status_code, 403)
        self.assertEqual(self.web.post(f'/admin/technician/entry/{entry.pk}/delete/').status_code, 403)
        self.assertIn('hello', str(entry))


class LockerHelperTests(TechBase):
    def test_staff_hand_over_needs_a_ready_order_in_a_locker(self):
        order = self.place(paid=True)
        self.assertEqual(lockers.staff_hand_over(order, 'sam'), [])
        self.made(order)
        self.assertEqual(lockers.staff_hand_over(order, 'sam'), [])

    @override_settings(MACHINE_SIMULATOR=False)
    def test_a_door_staff_open_to_check_does_not_collect(self):
        Locker.objects.create(shop=self.shop, number=1)
        order = self.made(self.place(paid=True))
        lockers.load(order)
        unlock = lockers.staff_open(Locker.objects.get(), 'sam')
        lockers.finish_unlock(unlock, True, actor='machine:M1')
        order.refresh_from_db()
        self.assertEqual(order.status, S.READY)
        self.assertFalse(OrderEvent.objects.filter(order=order, to_status=S.COLLECTED).exists())
