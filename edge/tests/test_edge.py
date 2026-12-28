import http.client
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from edge_service.backend import BackendClient, BackendRefused, BackendUnavailable
from edge_service.hardware import Hardware, HardwareFault, load_driver
from edge_service.maker import Maker, dispenser_for, load_dispensers, steps
from edge_service.outbox import Outbox
from edge_service.server import serve
from edge_service.service import EdgeService

from fakes import Clock, FakeBackend, job


def service(backend, faults=(), outbox=None, **kw):
    hw = load_driver('simulator', faults=faults, sleep=lambda s: None)
    clock = Clock()
    svc = EdgeService(backend, hw, Outbox() if outbox is None else outbox, clock=clock, wall=lambda: '2026-11-12T15:00:00+00:00', **kw)
    return svc, hw, clock


class StepsTest(unittest.TestCase):
    def test_order_of_stations(self):
        plan = steps(job(1)['cups'][0])
        self.assertEqual([s[0] for s in plan], ['cup', 'ice', 'topping', 'liquid', 'liquid', 'seal'])
        self.assertEqual(plan[0][2], 'Large')  # from the option in group `size`
        self.assertEqual(plan[1][2], 150.0)
        # zero amounts (0% sugar) are skipped
        self.assertNotIn('Brown sugar syrup', [s[1].name for s in plan if s[1]])

    def test_size_defaults_when_no_size_option(self):
        cup = job(1)['cups'][0]
        cup['options'] = []
        self.assertEqual(steps(cup)[0], ('cup', None, 'Regular'))

    def test_dispenser_decided_by_unit_and_code(self):
        line = lambda code, unit: {'ingredient': 1, 'code': code, 'name': code, 'unit': unit, 'amount': '5'}  # noqa: E731
        self.assertEqual(dispenser_for(line('ice', 'g')), 'ice')
        self.assertEqual(dispenser_for(line('jasmine-tea', 'ml')), 'liquid')
        self.assertEqual(dispenser_for(line('pearls', 'g')), 'topping')
        self.assertEqual(dispenser_for(line('lychee-jelly', 'pc')), 'topping')

    def test_unknown_unit_fails_the_drink_instead_of_guessing(self):
        cup = job(1)['cups'][0]
        cup['ingredients'].append({'ingredient': 9, 'code': 'x', 'name': 'Mystery', 'unit': 'cup', 'amount': '1'})
        hw = load_driver('simulator', sleep=lambda s: None)
        result = Maker(hw).make({'id': 'o', 'cups': [cup]})
        self.assertFalse(result.ok)
        self.assertIn('Mystery', result.reason)
        self.assertEqual(hw.sim.actions, [])  # nothing was dropped or poured

    def test_machine_settings_override_the_default(self):
        cup = job(1)['cups'][0]
        plan = steps(cup, {'brown-sugar': 'skip', 'black-tea': 'topping', 'pearls': 'liquid'})
        self.assertEqual([(s[0], s[1].name if s[1] else None) for s in plan],
                         [('cup', None), ('ice', None), ('topping', 'Black tea'), ('liquid', 'Tapioca pearls'), ('liquid', 'Fresh milk'),
                          ('seal', None)])

    def test_dispenser_settings_load_from_json_or_a_file(self):
        self.assertEqual(load_dispensers('{"water": "skip"}'), {'water': 'skip'})
        self.assertEqual(load_dispensers(''), {})
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            f.write('{"honey": "liquid"}')
        self.addCleanup(os.unlink, f.name)
        self.assertEqual(load_dispensers(f.name), {'honey': 'liquid'})
        with self.assertRaises(ValueError):
            load_dispensers('{"honey": "pump"}')


class MakerTest(unittest.TestCase):
    def test_retry_once_then_fail_and_waste_cups(self):
        hw = load_driver('simulator', faults=['seal-jam'], sleep=lambda s: None)
        result = Maker(hw).make(job(7, cups=2))
        self.assertFalse(result.ok)
        self.assertIn('seal failed', result.reason)
        self.assertEqual(hw.sim.actions.count('cups: drop Large cup'), 2)  # first try + one retry
        self.assertEqual(hw.sim.actions.count('cups: cup to waste'), 2)

    def test_no_retry_when_it_cannot_help(self):
        hw = load_driver('simulator', faults=['out-of-cups'], sleep=lambda s: None)
        result = Maker(hw).make(job(7))
        self.assertFalse(result.ok)
        self.assertIn('no cups left', result.reason)

    def test_second_cup_failing_wastes_the_first(self):
        hw = load_driver('simulator', sleep=lambda s: None)
        calls = {'n': 0}
        real_seal = hw.sealer.seal

        def seal():
            calls['n'] += 1
            if calls['n'] > 1:
                raise HardwareFault('sealer', 'film out', retryable=False)
            real_seal()
        hw.sealer.seal = seal
        result = Maker(hw).make(job(3, cups=2))
        self.assertFalse(result.ok)
        self.assertIn('pickup: slot 1 to waste', hw.sim.actions)
        self.assertEqual(hw.pickup.held, {})


class ServiceTest(unittest.TestCase):
    def test_paid_order_is_made_and_reported_ready(self):
        backend = FakeBackend([job(1), job(2, milk=False)])
        svc, hw, _ = service(backend)
        made = svc.tick()
        self.assertEqual(made, [(1, 'ready'), (2, 'ready')])
        self.assertEqual([p[:2] for p in backend.progress], [(1, 'ready'), (2, 'ready')])
        self.assertEqual(backend.heartbeats[0][0], 'online')
        self.assertEqual(backend.heartbeats[0][1]['sealer'], 'ok')
        self.assertEqual(backend.readings[0]['ingredient'], 2)
        self.assertIn('liquids: 80 ml Fresh milk', hw.sim.actions)

    def test_failed_drink_reported_failed_with_reason(self):
        backend = FakeBackend([job(1)])
        svc, hw, _ = service(backend)
        hw.sim.fail_rate = 1.0
        svc.tick()
        self.assertEqual(backend.progress[0][:2], (1, 'failed'))
        self.assertIn('random fault', backend.progress[0][2])

    def test_out_of_cups_takes_no_orders_and_tells_the_backend_at_once(self):
        backend = FakeBackend()
        svc, hw, clock = service(backend, heartbeat_every=60)
        svc.tick()
        backend.jobs = [job(1)]
        hw.sim.faults.add('out-of-cups')
        clock.now += 1  # well before the next regular check-in
        self.assertEqual(svc.tick(), [])
        self.assertEqual(backend.heartbeats[-1][1]['cups'], 'empty')
        self.assertEqual(len(backend.jobs), 1)  # the paid order waits
        self.assertEqual(svc.status()['modules_down'], ['cups'])
        hw.sim.faults.discard('out-of-cups')  # refilled
        clock.now += 1
        self.assertEqual(svc.tick(), [(1, 'ready')])
        self.assertEqual(backend.heartbeats[-1][1]['cups'], 'ok')

    def test_full_pickup_rack_in_the_simulator_assumes_the_oldest_cup_was_taken(self):
        backend = FakeBackend([job(n, milk=False) for n in range(1, 9)])
        svc, hw, _ = service(backend)
        made = svc.tick()
        self.assertEqual([status for _, status in made], ['ready'] * 8)
        self.assertIn('pickup: slot 1 taken (assumed)', hw.sim.actions)

    def test_warm_fridge_locks_dairy_locally_but_still_makes_other_drinks(self):
        backend = FakeBackend()
        svc, _, _ = service(backend, faults=['warm-fridge'])
        svc.tick()
        self.assertTrue(svc.lock.tripped)
        self.assertTrue(backend.chill_locked)  # the backend locked too, from our reading
        backend.jobs = [job(5), job(6, milk=False)]
        svc.tick()
        self.assertEqual(backend.progress[0][:2], (5, 'failed'))
        self.assertIn('chilled ingredients are locked (Fresh milk)', backend.progress[0][2])
        self.assertEqual(backend.progress[1][:2], (6, 'ready'))

    def test_silent_probe_locks_after_five_minutes(self):
        backend = FakeBackend()
        svc, _, clock = service(backend, faults=['probe-silent'], temps_every=60)
        svc.tick()
        self.assertFalse(svc.lock.tripped)
        clock.now += 301
        svc.tick()
        self.assertTrue(svc.lock.tripped)
        self.assertGreater(backend.readings[-1]['temp_c'], 4.0)  # sent as out of range

    def test_lock_lifts_only_after_staff_clear_it_and_fridge_is_cold(self):
        backend = FakeBackend()
        svc, hw, clock = service(backend, faults=['warm-fridge'], heartbeat_every=60, temps_every=60)
        svc.tick()
        hw.sim.faults.clear()
        clock.now += 60
        svc.tick()  # fridge cold again, but the backend lock is still on
        self.assertTrue(svc.lock.tripped)
        backend.chill_locked = False  # staff cleared it in the admin
        clock.now += 60
        svc.tick()
        self.assertFalse(svc.lock.tripped)

    def test_backend_down_queues_reports_and_sends_them_later(self):
        backend = FakeBackend([job(1)])
        svc, _, clock = service(backend, heartbeat_every=60, temps_every=60)
        svc.check_in()
        real = backend.report_progress

        def drop_network(*args):  # the network goes while the drink is being made
            backend.down = True
            return real(*args)
        backend.report_progress = drop_network
        self.assertEqual(svc.make_next(), (1, 'ready'))
        self.assertEqual(len(svc.outbox), 1)
        self.assertFalse(svc.online)
        self.assertEqual(svc.status()['closed_reason'], 'edge_offline')
        self.assertIsNone(svc.make_next())  # no new orders while down
        backend.report_progress, backend.down = real, False
        clock.now += 60
        svc.tick()
        self.assertEqual(backend.progress[0][:2], (1, 'ready'))
        self.assertEqual(len(svc.outbox), 0)

    def test_offline_temperatures_are_kept_and_sent(self):
        backend = FakeBackend()
        svc, _, clock = service(backend, heartbeat_every=60, temps_every=60)
        svc.tick()
        backend.down = True
        for _ in range(3):
            clock.now += 60
            svc.tick()
        self.assertEqual(len(backend.readings), 1)
        backend.down = False
        clock.now += 60
        svc.tick()
        self.assertEqual(len(backend.readings), 5)

    def test_order_interrupted_by_a_restart_is_reported_failed(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'outbox.json')
            outbox = Outbox(path)
            outbox.set_current('o-9')
            backend = FakeBackend([job('o-9')])
            backend.next_order()  # the base has it as "making"
            backend.progress.clear()
            svc, _, _ = service(backend, outbox=Outbox(path))
            svc.tick()
            self.assertEqual(backend.progress[0][:2], ('o-9', 'failed'))
            self.assertIsNone(Outbox(path).current)
            # the base's list of orders in progress doesn't bring it back: it is never made twice
            self.assertEqual(backend.making(), [])
            self.assertEqual(svc.made, [])

    def test_restart_with_the_failed_report_still_unsent_does_not_remake_the_order(self):
        backend = FakeBackend([job('o-9')])
        backend.next_order()  # taken before the restart
        outbox = Outbox()
        outbox.set_current('o-9')
        svc, _, clock = service(backend, outbox=outbox)
        backend.down = True  # the base is out of reach at start-up
        svc.tick()
        backend.down = False
        clock.now += 60
        svc.tick()
        self.assertEqual([p[:2] for p in backend.progress], [('o-9', 'failed')])
        self.assertEqual(svc.made, [])

    def test_lost_next_order_reply_order_is_made_after_asking_what_we_should_be_making(self):
        backend = FakeBackend([job('lost-1'), job('next-2', milk=False)])
        svc, _, clock = service(backend, heartbeat_every=60)
        backend.lose_next_reply = True
        svc.tick()  # next-order takes lost-1 but its reply never arrives
        self.assertEqual(backend.statuses['lost-1'], 'making')
        self.assertEqual(backend.progress, [])
        self.assertTrue(svc.check_lost)
        clock.now += 60
        made = svc.tick()
        self.assertEqual(made, [('lost-1', 'ready'), ('next-2', 'ready')])  # the lost one first
        self.assertEqual([p[:2] for p in backend.progress], [('lost-1', 'ready'), ('next-2', 'ready')])

    def test_lost_order_found_at_start_up(self):
        backend = FakeBackend([job('old-1')])
        backend.next_order()  # an earlier run's lost reply; this edge has no record of it
        svc, _, _ = service(backend)
        self.assertEqual(svc.tick(), [('old-1', 'ready')])

    def test_orders_we_took_ourselves_are_not_made_again(self):
        backend = FakeBackend([job('a-1')])
        svc, _, clock = service(backend)
        svc.tick()
        backend.statuses['a-1'] = 'making'  # a stale answer from the base while our READY is still on its way
        svc.check_lost = True
        clock.now += 60
        self.assertEqual(svc.tick(), [])
        self.assertEqual(len(backend.progress), 1)

    def test_nothing_is_taken_while_the_question_cannot_be_asked(self):
        backend = FakeBackend([job('lost-1'), job('next-2', milk=False)])
        svc, _, clock = service(backend)
        backend.lose_next_reply = True
        svc.tick()
        real = backend.making
        backend.making = lambda: (_ for _ in ()).throw(BackendUnavailable('still down'))
        clock.now += 60
        self.assertEqual(svc.tick(), [])  # next-2 stays queued: it would hide the lost order
        self.assertEqual(backend.jobs[0]['id'], 'next-2')
        backend.making = real
        clock.now += 60
        self.assertEqual([m[0] for m in svc.tick()], ['lost-1', 'next-2'])

    def test_a_report_saved_by_the_old_version_does_not_crash_it(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'outbox.json')
            with open(path, 'w') as f:
                json.dump({'pending': [
                    {'kind': 'progress', 'order': 41, 'status': 'READY', 'reason': 'Pickup locker 1', 'lockers': [1]},
                    {'kind': 'unlock', 'id': 7, 'status': 'OPENED'},
                    {'kind': 'door', 'locker': 2, 'door_open': False, 'empty': True},
                    {'kind': 'temperatures', 'readings': [{'ingredient': 2, 'temp_c': 3.0, 'recorded_at': 'x'}]},
                    {'kind': 'unheard-of'}, {'kind': 'progress'}, 'junk'], 'current': 40}, f)
            backend = FakeBackend()
            real = backend.report_progress

            def base_says_unknown(order_id, *a, **kw):  # an int id isn't a UUID: the base answers 404
                if isinstance(order_id, int):
                    raise BackendRefused(404, None)
                return real(order_id, *a, **kw)
            backend.report_progress = base_says_unknown
            svc, _, _ = service(backend, outbox=Outbox(path))
            with self.assertLogs('edge', 'ERROR'):
                svc.tick()
            self.assertEqual(len(svc.outbox), 0)
            self.assertEqual(backend.doors, [(2, False, True)])
            self.assertEqual(len(backend.readings), 2)  # the old one and the fresh one

    def test_an_unreadable_outbox_file_is_set_aside(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'outbox.json')
            with open(path, 'w') as f:
                f.write('{"pending": [')
            with self.assertLogs('edge.outbox', 'ERROR'):
                outbox = Outbox(path)
            self.assertEqual((len(outbox), outbox.current), (0, None))
            self.assertTrue(os.path.exists(path + '.unreadable'))

    def test_refused_report_is_dropped_not_retried_forever(self):
        backend = FakeBackend()
        backend.statuses[4] = 'cancelled'
        svc, _, _ = service(backend)
        svc.outbox.add({'kind': 'progress', 'order': 4, 'status': 'ready'})
        svc.tick()
        self.assertEqual(len(svc.outbox), 0)

    def test_maintenance_makes_nothing(self):
        backend = FakeBackend([job(1)])
        svc, _, _ = service(backend)
        svc.maintenance = True
        self.assertEqual(svc.tick(), [])
        self.assertEqual(backend.heartbeats[0][0], 'maintenance')


class DriverTest(unittest.TestCase):
    def test_unknown_fault(self):
        with self.assertRaises(ValueError):
            load_driver('simulator', faults=['on-fire'])

    def test_driver_must_build_hardware(self):
        with self.assertRaises(TypeError):
            load_driver('test_edge')  # its build() below returns the wrong thing

    def test_states(self):
        hw = load_driver('simulator', faults=['seal-jam'])
        self.assertIsInstance(hw, Hardware)
        self.assertEqual(hw.module_states()['sealer'], 'fault')


def build():  # for test_driver_must_build_hardware
    return object()


class ClientTest(unittest.TestCase):
    def client(self, code, body=b'', error=None):
        sent = []

        def transport(method, url, headers, data, timeout):
            sent.append((method, url, headers, data))
            if error:
                raise error
            return code, body
        return BackendClient('http://backend/', 'k3y', transport=transport), sent

    def test_sends_key_and_json(self):
        c, sent = self.client(200, b'{"id": 1, "status": "ready"}')
        self.assertEqual(c.report_progress(1, 'READY'), {'id': 1, 'status': 'ready'})
        method, url, headers, data = sent[0]
        self.assertEqual((method, url), ('POST', 'http://backend/v1/machine/orders/1'))
        self.assertEqual(headers['Authorization'], 'Machine k3y')
        self.assertEqual(json.loads(data), {'status': 'ready', 'reason': ''})

    def test_paths_and_lower_case_statuses(self):
        c, sent = self.client(200, b'[]')
        c.heartbeat('ONLINE', {})
        c.making()
        c.lockers()
        c.unlock_result('u-1', 'OPENED')
        c.locker_door(3, False, True)
        self.assertEqual([(m, u.replace('http://backend', '')) for m, u, *_ in sent],
                         [('POST', '/v1/machine/heartbeat'), ('GET', '/v1/machine/orders'), ('GET', '/v1/machine/lockers'),
                          ('POST', '/v1/machine/lockers/unlocks/u-1'), ('POST', '/v1/machine/lockers/3')])
        self.assertEqual(json.loads(sent[0][3])['status'], 'online')
        self.assertEqual(json.loads(sent[3][3])['status'], 'opened')

    def test_nothing_to_make(self):
        self.assertIsNone(self.client(204)[0].next_order())

    def test_errors(self):
        with self.assertRaises(BackendUnavailable):
            self.client(0, error=urllib.error.URLError('refused'))[0].next_order()
        with self.assertRaises(BackendUnavailable):
            self.client(502, b'<html>')[0].next_order()
        with self.assertRaises(BackendRefused):
            self.client(401, b'{"detail": "Unknown kiosk key."}')[0].heartbeat('online', {})


class ServerTest(unittest.TestCase):
    def setUp(self):
        # a tiny stand-in backend that echoes what it got
        class Echo(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length'] or 0))
                out = json.dumps({'path': self.path, 'body': body.decode(), 'headers': dict(self.headers)}).encode()
                self.send_response(201)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)
            do_GET = do_POST
        self.backend = ThreadingHTTPServer(('127.0.0.1', 0), Echo)
        self.ui = tempfile.TemporaryDirectory()
        with open(os.path.join(self.ui.name, 'index.html'), 'w') as f:
            f.write('<html>kiosk</html>')
        os.mkdir(os.path.join(self.ui.name, 'assets'))
        with open(os.path.join(self.ui.name, 'assets', 'app.js'), 'w') as f:
            f.write('console.log(1)')
        self.edge = serve('127.0.0.1', 0, f"http://127.0.0.1:{self.backend.server_port}", self.ui.name,
                          status=lambda: {'online': True})
        for s in (self.backend, self.edge):
            threading.Thread(target=s.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.edge.server_port}"

    def tearDown(self):
        for s in (self.backend, self.edge):
            s.shutdown()
            s.server_close()
        self.ui.cleanup()

    def get(self, path, data=None):
        req = urllib.request.Request(self.base + path, data=data, headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                return res.status, res.headers, res.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_proxies_api_without_prefix(self):
        code, _, body = self.get('/api/shops/x/orders', b'{"a": 1}')
        self.assertEqual(code, 201)
        got = json.loads(body)
        self.assertEqual((got['path'], got['body']), ('/v1/shops/x/orders', '{"a": 1}'))

    def test_order_headers_and_caller_are_passed_on(self):
        req = urllib.request.Request(self.base + '/api/orders/x/cancel?y=1', data=b'{}', headers={
            'Content-Type': 'application/json', 'X-Order-Token': 'tok', 'Idempotency-Key': 'idem-1',
            'X-Forwarded-For': '203.0.113.9', 'Authorization': 'Key abc', 'Cookie': 'pos_owner=x'})
        with urllib.request.urlopen(req, timeout=5) as res:
            got = json.loads(res.read())
        self.assertEqual(got['path'], '/v1/orders/x/cancel?y=1')
        headers = {k.lower(): v for k, v in got['headers'].items()}
        self.assertEqual((headers['x-order-token'], headers['idempotency-key']), ('tok', 'idem-1'))
        self.assertEqual(headers['x-forwarded-for'], '203.0.113.9, 127.0.0.1')
        # a key or an owner's cookie is not the screen's to send
        self.assertNotIn('authorization', headers)
        self.assertNotIn('cookie', headers)
        # with none sent, the caller's own address is given
        self.assertEqual(json.loads(self.get('/api/shops/x/quote', b'{}')[2])['headers']['X-Forwarded-For'], '127.0.0.1')

    def test_v1_in_the_path_is_not_doubled(self):
        self.assertEqual(json.loads(self.get('/api/v1/shops/x/quote', b'{}')[2])['path'], '/v1/shops/x/quote')

    def test_only_the_screens_own_calls_are_passed_on(self):
        for method, path in (('GET', '/api/v1/manage/me'), ('POST', '/api/v1/manage/signin'), ('POST', '/api/v1/machine/next-order'),
                             ('POST', '/api/v1/pair'), ('GET', '/api/v1/orders/x/../../manage/me'), ('GET', '/api/v1/orders/%2e%2e'),
                             ('GET', '/api/../django-admin/'), ('GET', '/api'), ('POST', '/api/v1/orders/x'), ('DELETE', '/api/v1/orders/x')):
            c = http.client.HTTPConnection('127.0.0.1', self.edge.server_port, timeout=5)
            c.request(method, path, body=b'{}' if method == 'POST' else None)
            self.assertEqual(c.getresponse().status, 404, path)
            c.close()
        self.assertEqual(self.get('/api/shops/x/orders', b'x' * 70000)[0], 413)
        c = http.client.HTTPConnection('127.0.0.1', self.edge.server_port, timeout=5)
        c.request('POST', '/api/shops/x/orders', headers={'Content-Length': '-1'})
        self.assertEqual(c.getresponse().status, 413)
        c.close()

    def test_serves_ui_and_falls_back_to_index(self):
        self.assertEqual(self.get('/assets/app.js')[2], b'console.log(1)')
        self.assertEqual(self.get('/collect')[2], b'<html>kiosk</html>')
        self.assertEqual(self.get('/../../etc/passwd')[2], b'<html>kiosk</html>')

    def test_status(self):
        self.assertEqual(json.loads(self.get('/edge/status')[2]), {'online': True})

    def test_backend_down_gives_502(self):
        dead = serve('127.0.0.1', 0, 'http://127.0.0.1:9', None)  # nothing listens on port 9
        threading.Thread(target=dead.serve_forever, daemon=True).start()
        try:
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(f"http://127.0.0.1:{dead.server_port}/api/shops/x/menu", timeout=5)
            self.assertEqual(e.exception.code, 502)
            self.assertEqual(json.loads(e.exception.read())['reason'], 'edge_offline')
        finally:
            dead.shutdown()
            dead.server_close()


if __name__ == '__main__':
    unittest.main()
