"""A pretend backend for the edge tests: same replies as the real machine API, kept in memory."""
from edge_service.backend import BackendRefused, BackendUnavailable

MILK = {'ingredient': 2, 'code': 'fresh-milk', 'name': 'Fresh milk', 'min_temp_c': 0.0, 'max_temp_c': 4.0}


def job(order_id, milk=True, cups=1):
    """A job as the base's next-order sends it: cups with options and ingredients (no kinds, only units)."""
    ingredients = [
        {'ingredient': 1, 'code': 'black-tea', 'name': 'Black tea', 'unit': 'ml', 'amount': '250.00'},
        {'ingredient': 4, 'code': 'ice', 'name': 'Ice', 'unit': 'g', 'amount': '150.00'},
        {'ingredient': 5, 'code': 'pearls', 'name': 'Tapioca pearls', 'unit': 'g', 'amount': '60.00'},
        {'ingredient': 6, 'code': 'brown-sugar', 'name': 'Brown sugar syrup', 'unit': 'ml', 'amount': '0.00'}]
    if milk:
        ingredients.append({'ingredient': 2, 'code': 'fresh-milk', 'name': 'Fresh milk', 'unit': 'ml', 'amount': '80.00'})
    options = [{'group': 'size', 'option': 'large', 'name': 'Large', 'names': {}},
               {'group': 'sugar', 'option': '0', 'name': '0%', 'names': {}}]
    cup = {'line': 1, 'name': 'Milk Tea' if milk else 'Black Tea', 'names': {}, 'note': '', 'options': options,
           'ingredients': ingredients}
    return {'id': order_id, 'number': 12, 'status': 'making', 'cups': [dict(cup, ingredients=list(ingredients)) for _ in range(cups)]}


class FakeBackend:
    def __init__(self, jobs=(), chilled=(MILK,)):
        self.jobs, self.chilled = list(jobs), list(chilled)
        self.down = False
        self.chill_locked = False
        self.heartbeats, self.readings, self.progress = [], [], []
        self.statuses = {}
        self.taken = {}  # order id -> job, for making()
        self.lose_next_reply = False  # next-order moves the order to "making" but the reply never arrives
        self.unlocks = []  # what customers are waiting to have opened: {'id', 'locker', 'order'}
        self.unlock_results, self.doors, self.ready_lockers = [], [], {}

    def _check(self):
        if self.down:
            raise BackendUnavailable("connection refused")

    def _state(self):
        return {'shop_open': True, 'closed_reason': None, 'closed_message': None, 'chill_locked': self.chill_locked,
                'chill_lock_reason': ''}

    def heartbeat(self, status, modules):
        self._check()
        self.heartbeats.append((status, modules))
        return {**self._state(), 'chilled': self.chilled}

    def send_temperatures(self, readings):
        self._check()
        self.readings.extend(readings)
        for r in readings:
            c = next(c for c in self.chilled if c['ingredient'] == r['ingredient'])
            if not c['min_temp_c'] <= r['temp_c'] <= c['max_temp_c']:
                self.chill_locked = True
        return {**self._state(), 'recorded': len(readings)}

    def next_order(self):
        self._check()
        if not self.jobs:
            return None
        taken = self.jobs.pop(0)
        self.statuses[taken['id']] = 'making'
        self.taken[taken['id']] = taken
        if self.lose_next_reply:
            self.lose_next_reply = False
            raise BackendUnavailable("timed out waiting for the reply")
        return taken

    def making(self):
        self._check()
        return [j for i, j in self.taken.items() if self.statuses.get(i) == 'making']

    def report_progress(self, order_id, status, reason='', lockers=None):
        self._check()
        if self.statuses.get(order_id) not in ('making', status):
            raise BackendRefused(409, {'error': 'bad_move'})
        self.statuses[order_id] = status
        if lockers:
            self.ready_lockers[order_id] = list(lockers)
        self.progress.append((order_id, status, reason))
        return {'id': order_id, 'status': status}

    def lockers(self):
        self._check()
        return {'unlocks': list(self.unlocks), 'lockers': []}

    def unlock_result(self, unlock_id, status, reason=''):
        self._check()
        self.unlocks = [u for u in self.unlocks if u['id'] != unlock_id]
        self.unlock_results.append((unlock_id, status, reason))
        return {'id': unlock_id, 'status': status}

    def locker_door(self, number, door_open, empty=None, fault=''):
        self._check()
        self.doors.append((number, door_open, empty))
        return {'number': number}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now
