"""Pickup lockers: the machine puts a READY order in a locker, the customer's PIN or QR code asks the
machine to open it, and the order is COLLECTED once the door has really opened."""
from datetime import timedelta

from django.contrib.admin.sites import site
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import RequestFactory, override_settings
from django.utils import timezone

from checkout.test_making import MakingTestBase
from ordering.models import Order
from . import alerts, lockers
from .admin import LockerAdmin
from .kiosk_auth import new_key
from .models import Alert, Kiosk, Locker, LockerUnlock, Shop

S = Order.Status
U = LockerUnlock.Status


class LockerTestBase(MakingTestBase):
    def setUp(self):
        super().setUp()
        cache.clear()  # pickup rate limits
        for number in (1, 2, 3):
            Locker.objects.create(shop=self.shop, number=number)

    def machine(self, method, path, body=None, key=None):
        call = getattr(self.client, method)
        return call(path, body, format='json', HTTP_AUTHORIZATION=f"Kiosk {key or self.key}")

    def ready_order(self, lockers_=(2,)):
        order = self.paid_order()
        self.assertEqual(self.report(order, 'PREPARING').status_code, 200)
        res = self.client.post(f"/ordering/orders/{order.pk}/progress/", {'status': 'READY', 'lockers': list(lockers_)},
                               format='json', HTTP_AUTHORIZATION=f"Kiosk {self.key}")
        self.assertEqual(res.status_code, 200, res.data)
        order.refresh_from_db()
        return order

    def pickup(self, code, shop=None):
        return self.client.post("/ordering/pickup/", {'shop': shop or self.shop.pk, 'code': code}, format='json')

    def to_open(self):
        return self.machine('get', '/operation/machine/lockers/').data['unlocks']

    def answer(self, unlock_id, status, reason=''):
        return self.machine('post', f"/operation/machine/lockers/unlocks/{unlock_id}/", {'status': status, 'reason': reason})

    def door(self, number, **body):
        return self.machine('post', f"/operation/machine/lockers/{number}/", body)

    def poll(self, unlock_id):
        return self.client.get(f"/ordering/pickup/unlocks/{unlock_id}/")


class LockerPickupTests(LockerTestBase):
    def test_ready_order_goes_in_the_locker_the_machine_names(self):
        order = self.ready_order([2])
        locker = Locker.objects.get(shop=self.shop, number=2)
        self.assertEqual((locker.state, locker.order_id), (Locker.State.HOLDING, order.pk))

    def test_pin_opens_the_locker_and_the_door_opening_collects_the_order(self):
        order = self.ready_order([2])
        res = self.pickup(order.pickup_pin)
        self.assertEqual(res.status_code, 200)
        # the code is right, but the order is only collected once the door has opened
        self.assertEqual(res.data['status'], S.READY)
        [unlock] = res.data['unlocks']
        self.assertEqual((unlock['locker'], unlock['status']), (2, U.PENDING))
        self.assertFalse(res.data['reopened'])
        self.assertEqual(self.poll(unlock['id']).data['status'], U.PENDING)

        # the machine sees the request, opens the door and says so
        self.assertEqual(self.to_open(), [{'id': unlock['id'], 'locker': 2, 'order': order.pk}])
        self.assertEqual(self.answer(unlock['id'], 'OPENED').status_code, 200)
        self.assertEqual(self.poll(unlock['id']).data['status'], U.OPENED)
        self.assertEqual(self.to_open(), [])
        order.refresh_from_db()
        self.assertEqual(order.status, S.COLLECTED)
        self.assertIsNotNone(order.collected_at)
        last = order.events.last()
        self.assertEqual((last.to_status, last.actor, last.reason),
                         (S.COLLECTED, 'machine:K-1', "Locker 2 opened with PIN."))

        # the customer takes the cup and closes the door: the locker is free for the next order
        self.door(2, door_open=True)
        self.door(2, door_open=False, empty=True)
        locker = Locker.objects.get(shop=self.shop, number=2)
        self.assertEqual((locker.state, locker.order_id, locker.door_open), (Locker.State.FREE, None, False))

    def test_qr_code_opens_the_locker_too(self):
        order = self.ready_order([1])
        res = self.pickup(order.pickup_token)
        self.answer(res.data['unlocks'][0]['id'], 'OPENED')
        self.assertEqual(order.events.last().reason, "Locker 1 opened with QR code.")

    def test_door_that_doesnt_open_leaves_the_order_ready_to_try_again(self):
        order = self.ready_order([3])
        first = self.pickup(order.pickup_pin).data['unlocks'][0]
        self.answer(first['id'], 'FAILED', 'latch jammed')
        reply = self.poll(first['id']).data
        self.assertEqual((reply['status'], reply['reason']), (U.FAILED, 'latch jammed'))
        order.refresh_from_db()
        self.assertEqual(order.status, S.READY)
        # staff hear about it
        self.assertIn("locker 3 didn't open", alerts.current_problems(timezone.now())[
            Alert.Kind.LOCKER_PROBLEM, self.shop.pk])
        second = self.pickup(order.pickup_pin).data['unlocks'][0]
        self.assertNotEqual(second['id'], first['id'])
        self.answer(second['id'], 'OPENED')
        order.refresh_from_db()
        self.assertEqual(order.status, S.COLLECTED)
        # opened later, so the alert clears
        self.assertNotIn((Alert.Kind.LOCKER_PROBLEM, self.shop.pk), alerts.current_problems(timezone.now()))

    def test_two_taps_while_waiting_share_one_request(self):
        order = self.ready_order([1])
        a = self.pickup(order.pickup_pin).data['unlocks'][0]['id']
        b = self.pickup(order.pickup_pin).data['unlocks'][0]['id']
        self.assertEqual(a, b)
        self.assertEqual(len(self.to_open()), 1)

    def test_machine_that_doesnt_answer_times_out(self):
        order = self.ready_order([1])
        unlock_id = self.pickup(order.pickup_pin).data['unlocks'][0]['id']
        LockerUnlock.objects.filter(pk=unlock_id).update(requested_at=timezone.now() - timedelta(minutes=1))
        reply = self.poll(unlock_id).data
        self.assertEqual(reply['status'], U.FAILED)
        self.assertIn("didn't answer", reply['reason'])
        # the machine won't open a door nobody is waiting at any more
        self.assertEqual(self.to_open(), [])
        # but if it did open it after all, that counts: it knows what it did
        self.answer(unlock_id, 'OPENED')
        order.refresh_from_db()
        self.assertEqual(order.status, S.COLLECTED)

    def test_repeated_answer_is_harmless(self):
        order = self.ready_order([1])
        unlock_id = self.pickup(order.pickup_pin).data['unlocks'][0]['id']
        self.answer(unlock_id, 'OPENED')
        self.assertEqual(self.answer(unlock_id, 'OPENED').data['status'], U.OPENED)
        self.assertEqual(self.answer(unlock_id, 'FAILED').data['status'], U.OPENED)
        self.assertEqual(order.events.filter(to_status=S.COLLECTED).count(), 1)

    def test_cup_left_inside_can_be_reopened_for_a_while_then_staff_are_told(self):
        order = self.ready_order([2])
        self.answer(self.pickup(order.pickup_pin).data['unlocks'][0]['id'], 'OPENED')
        self.door(2, door_open=False, empty=False)  # closed with the cup still in
        again = self.pickup(order.pickup_pin)
        self.assertEqual(again.status_code, 200)
        self.assertTrue(again.data['reopened'])
        self.assertEqual(again.data['unlocks'][0]['locker'], 2)
        self.answer(again.data['unlocks'][0]['id'], 'OPENED')
        self.door(2, door_open=False, empty=False)
        # long after: no more reopening, and staff are asked to empty it
        Order.objects.filter(pk=order.pk).update(collected_at=timezone.now() - timedelta(minutes=30))
        late = self.pickup(order.pickup_pin)
        self.assertEqual((late.status_code, late.data['reason']), (409, 'already_collected'))
        self.assertIn("still has a cup", alerts.current_problems(timezone.now())[
            Alert.Kind.LOCKER_PROBLEM, self.shop.pk])

    def test_emptied_locker_cant_be_reopened(self):
        order = self.ready_order([2])
        self.answer(self.pickup(order.pickup_pin).data['unlocks'][0]['id'], 'OPENED')
        self.door(2, door_open=False, empty=True)
        self.assertEqual(self.pickup(order.pickup_pin).data['reason'], 'already_collected')

    def test_not_ready_and_wrong_codes_open_nothing(self):
        order = self.paid_order()
        self.assertEqual(self.pickup(order.pickup_pin).data['reason'], 'preparing')
        self.assertEqual(self.pickup('000000' if order.pickup_pin != '000000' else '111111').status_code, 404)
        self.assertEqual(LockerUnlock.objects.count(), 0)

    def test_wrong_pins_are_rate_limited(self):
        self.ready_order([1])
        codes = [self.pickup(f"{n:06d}").status_code for n in range(12)]
        self.assertIn(429, codes)

    def test_order_with_several_lockers_opens_them_all(self):
        order = self.ready_order([1, 3])
        res = self.pickup(order.pickup_pin)
        self.assertEqual(sorted(u['locker'] for u in res.data['unlocks']), [1, 3])

    def test_unknown_locker_number_is_added(self):
        self.ready_order([9])
        self.assertTrue(Locker.objects.filter(shop=self.shop, number=9, state=Locker.State.HOLDING).exists())

    def test_ready_without_locker_numbers_takes_the_lowest_free_one(self):
        Locker.objects.filter(number=1).update(state=Locker.State.OUT_OF_SERVICE)
        order = self.ready_order([])
        self.assertEqual([lk.number for lk in order.lockers.all()], [2])

    def test_shop_without_lockers_hands_over_directly(self):
        Locker.objects.all().delete()
        order = self.ready_order([])
        res = self.pickup(order.pickup_pin)
        self.assertEqual((res.data['status'], res.data['unlocks']), (S.COLLECTED, []))

    def test_bad_locker_numbers_are_refused(self):
        order = self.paid_order()
        self.report(order, 'PREPARING')
        for bad in (['2'], [0], 5, [True]):
            res = self.client.post(f"/ordering/orders/{order.pk}/progress/", {'status': 'READY', 'lockers': bad},
                                   format='json', HTTP_AUTHORIZATION=f"Kiosk {self.key}")
            self.assertEqual(res.status_code, 400, bad)

    def test_machine_sees_only_its_own_shops_lockers(self):
        order = self.ready_order([1])
        unlock_id = self.pickup(order.pickup_pin).data['unlocks'][0]['id']
        other = Shop.objects.create(name="Other", address="x")
        other_key = new_key(Kiosk.objects.create(shop=other, machine_id='K-2', last_heartbeat=timezone.now()))
        self.assertEqual(self.machine('get', '/operation/machine/lockers/', key=other_key).data['unlocks'], [])
        self.assertEqual(self.machine('post', f"/operation/machine/lockers/unlocks/{unlock_id}/",
                                      {'status': 'OPENED'}, key=other_key).status_code, 404)
        self.assertEqual(self.client.get('/operation/machine/lockers/').status_code, 401)

    def test_locker_fault_takes_it_out_of_service(self):
        self.door(1, door_open=False, fault='door sensor stuck')
        self.assertEqual(Locker.objects.get(shop=self.shop, number=1).state, Locker.State.OUT_OF_SERVICE)
        self.assertIn("out of service", alerts.current_problems(timezone.now())[Alert.Kind.LOCKER_PROBLEM, self.shop.pk])
        order = self.ready_order([])
        self.assertEqual([lk.number for lk in order.lockers.all()], [2])

    def test_unknown_unlock_is_404(self):
        self.assertEqual(self.poll('00000000-0000-0000-0000-000000000000').status_code, 404)


@override_settings(MACHINE_SIMULATOR=True)
class SimulatedLockerTests(LockerTestBase):
    def test_simulator_makes_the_drink_puts_it_in_a_locker_and_opens_it(self):
        order = self.paid_order()
        res = self.pickup(order.pickup_pin)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['status'], S.COLLECTED)
        self.assertEqual([(u['locker'], u['status']) for u in res.data['unlocks']], [(1, U.OPENED)])
        self.assertEqual(order.events.last().actor, 'simulator')


class LockerAdminTests(LockerTestBase):
    def test_staff_open_doesnt_collect_and_mark_empty_frees(self):
        order = self.ready_order([2])
        staff = get_user_model().objects.create_superuser('boss', 'b@example.com', 'pw')
        request = RequestFactory().post('/')
        request.user = staff
        request._messages = type('M', (), {'add': lambda *a, **k: None})()
        admin = LockerAdmin(Locker, site)
        lockers_qs = Locker.objects.filter(shop=self.shop, number=2)
        admin.open_door(request, lockers_qs)
        [unlock] = self.to_open()
        self.answer(unlock['id'], 'OPENED')
        order.refresh_from_db()
        self.assertEqual(order.status, S.READY)  # staff checking a locker isn't the customer collecting
        self.assertEqual(LockerUnlock.objects.get(pk=unlock['id']).requested_by, 'staff:boss')
        admin.mark_empty(request, lockers_qs)
        self.assertEqual(lockers_qs.get().state, Locker.State.FREE)
        admin.out_of_service(request, lockers_qs)
        admin.back_in_service(request, lockers_qs)
        self.assertEqual(lockers_qs.get().state, Locker.State.FREE)

    def test_problems_helper_is_empty_when_all_is_well(self):
        self.assertEqual(lockers.problems(timezone.now()), {})
