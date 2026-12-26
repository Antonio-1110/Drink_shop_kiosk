"""The real edge service (edge/edge_service) against this backend's machine API, end to end, with the
simulator driver. The edge's HTTP calls go through Django's test client instead of the network."""
import os
import sys
import unittest

from ordering.models import Order
from .models import Kiosk, Locker
from .test_machine import MachineTestBase

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'edge'))
from edge_service.backend import BackendClient  # noqa: E402
from edge_service.hardware import load_driver  # noqa: E402
from edge_service.outbox import Outbox  # noqa: E402
from edge_service.service import EdgeService  # noqa: E402

S = Order.Status


@unittest.skip('edge/ now talks to the shared base (pos/backend), not to this backend')
class EdgeServiceEndToEndTests(MachineTestBase):
    def edge(self, faults=(), **options):
        def transport(method, url, headers, body, timeout):
            res = self.client.generic(method, url[len('http://backend'):], data=body or b'',
                                      content_type='application/json', HTTP_AUTHORIZATION=headers['Authorization'])
            return res.status_code, res.content
        hardware = load_driver('simulator', faults=faults, sleep=lambda s: None, **options)
        return EdgeService(BackendClient('http://backend', self.key, transport=transport), hardware, Outbox())

    def test_paid_orders_are_made_and_collected(self):
        edge = self.edge()
        edge.tick()  # first check-in opens the shop
        a, b = self.paid_order(self.green_tea), self.paid_order(self.milk_tea)
        made = edge.tick()
        self.assertEqual(made, [(a.pk, 'READY'), (b.pk, 'READY')])
        b.refresh_from_db()
        self.assertEqual(b.status, S.READY)
        self.assertEqual(b.events.last().actor, 'machine:M-1')
        self.assertTrue(any('Milk' in step for step in edge.hw.sim.actions))
        self.kiosk.refresh_from_db()
        self.assertEqual(self.kiosk.operational_status, Kiosk.Status.ONLINE)
        self.assertEqual(self.kiosk.module_states['sealer'], 'ok')
        self.assertEqual(self.milk_stock.temperature_readings.count(), 1)
        # the machine reported which pickup locker each order is in
        self.assertEqual([(lk.number, lk.order_id) for lk in Locker.objects.filter(shop=self.shop)],
                         [(1, a.pk), (2, b.pk)])
        # the customer's PIN asks the machine to open locker 2; the order is collected once it has
        res = self.client.post('/ordering/pickup/', {'shop': self.shop.pk, 'code': b.pickup_pin}, format='json')
        self.assertEqual(res.data['status'], 'READY')
        [unlock] = res.data['unlocks']
        self.assertEqual(unlock['locker'], 2)
        self.assertEqual(edge.check_lockers(), [2])
        self.assertEqual(self.client.get(f"/ordering/pickup/unlocks/{unlock['id']}/").data['status'], 'OPENED')
        b.refresh_from_db()
        self.assertEqual(b.status, S.COLLECTED)
        self.assertEqual(b.events.last().reason, "Locker 2 opened with PIN.")
        # the pretend customer takes the cup and shuts the door: locker 2 is free again
        edge.hw.sim.door_seconds = 0
        edge.check_lockers()
        self.assertEqual(Locker.objects.get(shop=self.shop, number=2).state, Locker.State.FREE)

    def test_failed_drink_goes_to_failed_with_the_reason(self):
        edge = self.edge(fail_rate=1.0)
        edge.tick()
        order = self.paid_order(self.green_tea)
        self.assertEqual(edge.tick(), [(order.pk, 'FAILED')])
        order.refresh_from_db()
        self.assertEqual(order.status, S.FAILED)
        self.assertIn('random fault', order.events.last().reason)

    def test_out_of_cups_closes_the_shop_and_paid_orders_wait(self):
        edge = self.edge()
        edge.tick()
        order = self.paid_order(self.green_tea)
        edge.hw.sim.faults.add('out-of-cups')
        edge.next_heartbeat = 0
        self.assertEqual(edge.tick(), [])  # its check-in said cups are empty, so it isn't given the order
        self.assertEqual(self.status(order), S.PAID)
        self.assertEqual(self.order((self.green_tea, 0)).data['reason'], 'machine_not_ready')
        edge.hw.sim.faults.discard('out-of-cups')  # refilled
        edge.next_heartbeat = 0
        self.assertEqual(edge.tick(), [(order.pk, 'READY')])

    def test_warm_fridge_locks_dairy_and_milk_orders_are_not_made(self):
        edge = self.edge()
        edge.tick()
        order = self.paid_order(self.milk_tea)
        edge.hw.sim.faults.add('warm-fridge')
        edge.next_temps = 0
        edge.tick()
        self.kiosk.refresh_from_db()
        self.assertTrue(self.kiosk.sfa_locked)
        self.assertTrue(edge.lock.tripped)
        order.refresh_from_db()
        self.assertEqual(order.status, S.FAILED)
        self.assertIn('dairy lock', order.events.last().reason)

    def test_maintenance_closes_the_shop(self):
        edge = self.edge()
        edge.maintenance = True
        edge.tick()
        self.assertEqual(self.menu(), set())
