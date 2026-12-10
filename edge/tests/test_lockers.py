"""The edge side of locker pickup: READY reports name the locker, customers' requests open doors,
and closed doors are reported with whether the locker is empty."""
import unittest

from edge_service.hardware import load_driver
from edge_service.outbox import Outbox
from edge_service.service import EdgeService

from fakes import Clock, FakeBackend, job


def service(backend, faults=(), door_seconds=5.0):
    clock = Clock()
    hw = load_driver('simulator', faults=faults, sleep=lambda s: None, clock=clock, door_seconds=door_seconds)
    svc = EdgeService(backend, hw, Outbox(), clock=clock, wall=lambda: '2026-12-10T15:00:00+00:00')
    return svc, hw, clock


class LockerTests(unittest.TestCase):
    def test_ready_report_names_the_locker_and_an_orders_cups_share_one(self):
        backend = FakeBackend([job(1, milk=False, cups=2), job(2, milk=False)])
        svc, hw, _ = service(backend)
        self.assertEqual(svc.tick(), [(1, 'READY'), (2, 'READY')])
        self.assertEqual(backend.ready_lockers, {1: [1], 2: [2]})
        self.assertEqual(hw.pickup.cups, {1: 2, 2: 1})

    def test_customer_request_opens_the_door_then_closing_frees_it(self):
        backend = FakeBackend([job(1, milk=False)])
        svc, hw, clock = service(backend)
        svc.tick()
        backend.unlocks.append({'id': 'u-1', 'locker': 1, 'order': 1})
        self.assertEqual(svc.check_lockers(), [1])
        self.assertEqual(backend.unlock_results, [('u-1', 'OPENED', '')])
        self.assertEqual(svc.status()['open_lockers'], [1])
        self.assertIn('pickup: locker 1 door open', hw.sim.actions)
        # still open a moment later: nothing to report
        clock.now += 2
        svc.check_lockers()
        self.assertEqual(backend.doors, [])
        # the pretend customer takes the cup and closes the door
        clock.now += 5
        svc.check_lockers()
        self.assertEqual(backend.doors, [(1, False, True)])
        self.assertEqual(svc.status()['open_lockers'], [])
        self.assertNotIn(1, hw.pickup.held)

    def test_cup_left_inside_is_reported(self):
        backend = FakeBackend([job(1, milk=False)])
        svc, _, clock = service(backend, faults=['cup-left'])
        svc.tick()
        backend.unlocks.append({'id': 'u-1', 'locker': 1, 'order': 1})
        svc.check_lockers()
        clock.now += 10
        svc.check_lockers()
        self.assertEqual(backend.doors, [(1, False, False)])

    def test_jammed_latch_is_reported_failed(self):
        backend = FakeBackend()
        svc, hw, _ = service(backend, faults=['locker-jam'])
        backend.unlocks.append({'id': 'u-1', 'locker': 3, 'order': 7})
        self.assertEqual(svc.check_lockers(), [])
        [(unlock_id, status, reason)] = backend.unlock_results
        self.assertEqual((unlock_id, status), ('u-1', 'FAILED'))
        self.assertIn("latch didn't release", reason)
        self.assertEqual(hw.module_states()['pickup'], 'fault')

    def test_offline_door_report_waits_in_the_outbox(self):
        backend = FakeBackend()
        svc, _, clock = service(backend)
        backend.unlocks.append({'id': 'u-1', 'locker': 2, 'order': 5})
        svc.check_lockers()
        backend.down = True
        clock.now += 10
        svc.check_lockers()  # the door closed while the backend was unreachable
        self.assertEqual(len(svc.outbox), 1)
        backend.down = False
        svc.check_lockers()
        self.assertEqual(backend.doors, [(2, False, True)])
        self.assertEqual(len(svc.outbox), 0)

    def test_lockers_checked_from_two_threads_dont_overlap(self):
        backend = FakeBackend()
        svc, _, _ = service(backend)
        backend.unlocks.append({'id': 'u-1', 'locker': 1, 'order': 1})
        with svc.lockers_lock:  # the other thread is busy
            self.assertEqual(svc.check_lockers(), [])
        self.assertEqual(svc.check_lockers(), [1])


if __name__ == '__main__':
    unittest.main()
