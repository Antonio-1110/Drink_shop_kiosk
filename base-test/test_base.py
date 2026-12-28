"""This repo against a real, running copy of the shared base. Started by run.sh, which sets BASE_URL and MACHINE_KEY.

Covers what a new base version could break: the machine program's calls, the kiosk screen's prices, and the
places the takeout site gives our own pieces."""
import json
import os
import re
import time
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from edge_service.backend import BackendClient
from edge_service.hardware import load_driver
from edge_service.outbox import Outbox
from edge_service.service import EdgeService

BASE, KEY = os.environ['BASE_URL'], os.environ['MACHINE_KEY']
ROOT = Path(__file__).resolve().parent.parent


def ask(method, path, body=None, form=None, **headers):
    data = form.encode() if form else json.dumps(body).encode() if body is not None else None
    headers['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
    try:
        with urllib.request.urlopen(urllib.request.Request(BASE + path, data=data, method=method, headers=headers), timeout=15) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


class WithBase(unittest.TestCase):
    maxDiff = None

    def api(self, method, path, body=None, want=200, **headers):
        status, text = ask(method, '/v1/' + path, body, **headers)
        self.assertEqual(status, want, text)
        return json.loads(text) if text else None

    def setUp(self):
        self.shops = {s['slug']: s for s in self.api('GET', 'shops?business=demo-kiosk')}
        self.shop = self.shops['tampines']['id']
        self.items = {i['code']: i for c in self.api('GET', f'shops/{self.shop}/menu')['categories'] for i in c['items']}

    def order(self, code):
        o = self.api('POST', f'shops/{self.shop}/orders', {
            'lines': [{'item': self.items[code]['id'], 'options': {}, 'note': '', 'qty': 1}],
            'channel': 'web', 'pay': 'now', 'idempotency_key': str(uuid.uuid4())}, 201)
        mine = {'X-Order-Token': o['token']}
        pay = self.api('POST', f"orders/{o['id']}/payments", {'method': 'sandbox'}, 201, **mine)
        self.assertIn(ask('POST', pay['pay_path'], form='action=pay')[0], (200, 302))
        return o, lambda: self.api('GET', f"orders/{o['id']}", **mine)['status']

    def test_a_phone_order_is_made_and_collected_from_the_locker(self):
        hw = load_driver('simulator', sleep=lambda s: None, door_seconds=0.2)
        edge = EdgeService(BackendClient(BASE, KEY), hw, Outbox())
        edge.tick()                                 # checks in, so the shop is open
        self.assertTrue(edge.shop_open, edge.closed_reason)
        for how in ('pickup_pin', 'pickup_qr'):
            o, status = self.order('lemon-black-tea')
            self.assertEqual(status(), 'queued')
            self.assertEqual(edge.tick(), [(o['id'], 'ready')])
            door = self.api('POST', f'shops/{self.shop}/pickup', {'code': o[how]})['unlocks'][0]
            self.assertEqual(edge.check_lockers(), [door['locker']])
            self.assertEqual(self.api('GET', f"pickup/unlocks/{door['id']}")['status'], 'opened')
            self.assertEqual(status(), 'collected')
            time.sleep(0.3)
            edge.check_lockers()                    # the door closed again; the locker is free
            self.assertEqual(edge.status()['open_lockers'], [])

    def test_the_kiosk_screens_saved_prices_are_still_right(self):
        """kiosk-app/src/parity.test.js checks the screen's sums against this file; here the file is checked against the base."""
        saved = json.loads((ROOT / 'kiosk-app/src/baseQuotes.json').read_text())
        codes = {i['id']: i['code'] for c in saved['menu']['categories'] for i in c['items']}
        for case in saved['cases']:
            code = codes[case['item']]
            with self.subTest(code):
                q = self.api('POST', f"shops/{self.shops['bugis']['id']}/quote", {'lines': [
                    {'item': self.items[code]['id'], 'options': case['options'], 'qty': case['qty']}]})
                self.assertEqual(q['total'], case['total'])

    def test_the_takeout_site_has_our_pieces_and_the_places_they_go(self):
        for path in ('/order/demo-kiosk', '/order/demo-kiosk/tampines'):
            page = ask('GET', path)[1]
            for name in ('site.js', 'site.css'):
                url = re.search(rf'/site/demo-kiosk/{re.escape(name)}\?v=\w+', page)
                self.assertTrue(url, f'{name} is missing from {path}')
                self.assertEqual(ask('GET', url.group())[1], (ROOT / 'site/demo-kiosk' / name).read_text())
        self.assertNotIn('/site/', ask('GET', '/order/demo-tw')[1])
        shared = ask('GET', '/web/ordering.js')[1] + ask('GET', '/web/order.js')[1]
        for part in ('picture', 'badge', 'collect'):
            self.assertIn(f"slot('{part}'", shared)
        for part in ('addon', 'takesNotes'):
            self.assertIn(part, shared)

    def test_the_menu_carries_the_nutri_grade(self):
        info = self.items['brown-sugar-pearl-milk']['info']
        self.assertEqual((info['nutri_grade'], info['sugar_percent']), ('D', 11))


if __name__ == '__main__':
    unittest.main()
