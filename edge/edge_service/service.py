"""The edge service's main loop: check in, watch the fridge, take paid orders and make them.

Each tick:
1. Send anything still queued (results and readings from while the backend was unreachable).
2. Check in (every heartbeat_every seconds) with each module's state. The reply says whether the shop
   is open, whether the dairy lock is on, and which chilled ingredients need temperature readings.
3. Read the probes (every temps_every seconds); out of range or silent trips the local dairy lock.
4. While the backend is reachable, take the next queued order and make it (first any order the base lists as
   being made that we never received because a next-order reply got lost); report ready (with the
   pickup locker the cups went in) or failed.
5. Open the locker doors customers are waiting at (check_lockers, also run every second on its own
   thread so nobody waits for a drink to finish), and report each door once it closes again.

Offline it keeps reading temperatures and queuing them, and finishes the order in hand. It can't
take new orders, and the backend closes the shop when check-ins stop.
"""
import logging
import threading
import time
from datetime import datetime, timezone

from .backend import BackendRefused, BackendUnavailable
from .hardware import Ingredient
from .maker import Maker
from .safety import DairyLock

logger = logging.getLogger('edge.service')

# parts without which no drink can be made (same list as the backend's availability.py): while one is
# down the edge takes no orders, so paid orders wait for the refill instead of failing
ESSENTIAL_MODULES = ('cups', 'sealer', 'pickup', 'liquids')
DOWN_STATES = ('empty', 'fault')


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class EdgeService:
    def __init__(self, client, hardware, outbox, heartbeat_every=60.0, temps_every=60.0, max_orders_per_tick=10,
                 clock=time.monotonic, wall=utc_now, dispensers=None):
        self.client, self.hw, self.outbox = client, hardware, outbox
        self.maker, self.lock = Maker(hardware, dispensers=dispensers), DairyLock()
        self.heartbeat_every, self.temps_every, self.max_orders_per_tick = heartbeat_every, temps_every, max_orders_per_tick
        self.clock, self.wall = clock, wall
        self.next_heartbeat = self.next_temps = 0.0
        self.online, self.shop_open, self.closed_reason = False, False, None
        self.refused = None  # the code of the last refused check-in, so it's logged once
        self.chilled = []
        self.maintenance = False
        self.offline_retry = 5.0
        self.sent_states = None  # module states in the last check-in the backend got
        self.making = None
        # orders this edge knows it took (or gave up on at start-up) since it started: never made twice
        self.known = set()
        # ask the base what it thinks we're making: at start-up, and after a next-order that got no answer
        self.check_lost = True
        self.lost = []  # jobs the base says we're making that we have no record of
        self.made = []  # (order id, status) of every order finished since start
        self.open_doors = set()  # lockers this edge opened whose doors haven't closed yet
        self.lockers_lock = threading.Lock()
        self.recover_interrupted_order()

    # --- startup ---

    def recover_interrupted_order(self):
        """An order that was being made when the edge stopped can't be finished: its cup state is unknown."""
        order_id = self.outbox.current
        if order_id is not None:
            self.known.add(order_id)
            logger.error("Order %s was being made when the edge stopped; reporting it failed", order_id)
            self.hw.cups.discard_cup()
            self.hw.pickup.release_to_waste(order_id)
            self.outbox.add({'kind': 'progress', 'order': order_id, 'status': 'failed',
                             'reason': "Edge service restarted mid-drink"})
            self.outbox.set_current(None)

    # --- talking to the backend ---

    def flush(self):
        sent = self.outbox.flush(self.client)
        self.online = self.online and sent
        return sent

    def check_in(self):
        status = 'maintenance' if self.maintenance else 'online'
        states = self.hw.module_states()
        try:
            reply = self.client.heartbeat(status, states)
        except BackendUnavailable as e:
            if self.online:
                logger.warning("Backend unreachable (%s); finishing work in hand and queuing reports", e)
            self.online = False
            return None
        except BackendRefused as e:
            if e.code != self.refused:
                logger.error("Check-in refused: %s %s (is the machine key right?)", e.code, e.data)
            self.refused, self.online = e.code, False
            return None
        if not self.online:
            logger.info("Backend reachable; shop %s", "open" if reply['shop_open'] else f"closed ({reply['closed_reason']})")
        self.online, self.refused = True, None
        self.sent_states = states
        self.shop_open, self.closed_reason = reply['shop_open'], reply['closed_reason']
        self.chilled = reply.get('chilled', [])
        self.lock.sync(reply['chill_locked'], nothing_unsent=len(self.outbox) == 0)
        return reply

    def read_temperatures(self):
        if not self.chilled:
            return []
        temps = {}
        for c in self.chilled:
            try:
                temps[c['ingredient']] = self.hw.temperatures.read(_ingredient(c))
            except Exception:
                logger.exception("Probe for %s failed", c['name'])
                temps[c['ingredient']] = None
        readings = [{'ingredient': c['ingredient'], 'temp_c': round(temp, 1), 'recorded_at': self.wall()}
                    for c, temp in self.lock.check(self.chilled, temps, self.clock())]
        if readings:
            self.outbox.add({'kind': 'temperatures', 'readings': readings})
        return readings

    # --- making orders ---

    def find_lost_orders(self):
        """The base lists the orders it thinks we're making. Any we have no record of taking are ones whose
        next-order reply got lost; they're made now. Only asked when nothing is waiting to be reported, so an
        order that was in hand at a restart (reported failed) is never made twice. Returns True when asked."""
        if len(self.outbox):
            return False  # report what we have first; asked again once it's sent
        try:
            jobs = self.client.making()
        except BackendUnavailable:
            self.online = False
            return False
        except BackendRefused as e:
            logger.error("Asking for orders in progress was refused: %s %s", e.code, e.data)
            self.check_lost = False
            return False
        self.check_lost = False
        self.lost = [job for job in jobs if job['id'] not in self.known]
        if self.lost:
            logger.warning("The base lists %d order(s) we never received; making them now", len(self.lost))
        return True

    def make_next(self):
        """Takes and makes one order. Returns (order id, status), or None when there's nothing to do."""
        if self.check_lost:
            self.find_lost_orders()
            if self.check_lost:  # couldn't ask yet: don't take anything new in between
                return None
        if self.lost:
            return self.make_job(self.lost.pop(0))
        try:
            job = self.client.next_order()
        except BackendUnavailable:
            # the reply may be lost even though the base moved an order to "making": ask next time
            self.online = False
            self.check_lost = True
            return None
        except BackendRefused as e:
            logger.error("next-order refused: %s %s", e.code, e.data)
            return None
        if job is None:
            return None
        return self.make_job(job)

    def make_job(self, job):
        order_id = job['id']
        self.known.add(order_id)
        self.outbox.set_current(order_id)
        self.making = order_id
        names = ', '.join(cup['name'] for cup in job['cups'])
        blocked = self.lock.blocks(job, self.chilled)
        if blocked:
            status, reason = 'failed', f"Not made: chilled ingredients are locked ({', '.join(blocked)})"[:200]
        else:
            logger.info("Making order %s (#%s): %s", order_id, job.get('number'), names)
            result = self.maker.make(job)
            status, reason = ('ready', f"Pickup locker {', '.join(map(str, sorted(set(result.slots))))}") \
                if result.ok else ('failed', result.reason)
        logger.log(logging.INFO if status == 'ready' else logging.ERROR, "Order %s: %s (%s)", order_id, status, reason)
        # queue the result before forgetting the order, so it's sent even if the edge stops right here
        message = {'kind': 'progress', 'order': order_id, 'status': status, 'reason': reason}
        if status == 'ready':
            message['lockers'] = sorted(set(result.slots))
        self.outbox.add(message)
        self.outbox.set_current(None)
        self.making = None
        self.made.append((order_id, status))
        self.flush()
        return order_id, status

    # --- pickup lockers ---

    def check_lockers(self):
        """Opens the doors customers are waiting at and reports doors that closed. Returns the lockers
        opened. Safe to call from the lockers thread and the main loop at once."""
        if not self.lockers_lock.acquire(blocking=False):
            return []
        try:
            return self._check_lockers()
        finally:
            self.lockers_lock.release()

    def _check_lockers(self):
        pickup = self.hw.pickup
        for number in sorted(self.open_doors):
            try:
                still_open = pickup.door_open(number)
                empty = None if still_open else pickup.is_empty(number)
            except Exception:
                logger.exception("Locker %s door sensor failed", number)
                continue
            if not still_open:
                self.open_doors.discard(number)
                logger.info("Locker %s closed, %s", number, {True: "empty", False: "cup still inside"}.get(empty, "contents unknown"))
                self.outbox.add({'kind': 'door', 'locker': number, 'door_open': False, 'empty': empty})
        try:
            wanted = self.client.lockers()
        except (BackendUnavailable, BackendRefused):
            wanted = None
        opened = []
        # while a door's report is still queued the base keeps asking for it: don't open it again
        answered = {m.get('id') for m in list(self.outbox.pending) if isinstance(m, dict) and m.get('kind') == 'unlock'}
        for request in (wanted or {}).get('unlocks', []):
            if request['id'] in answered:
                continue
            number = request['locker']
            try:
                pickup.unlock(number)
            except Exception as e:  # HardwareFault, or a driver bug: either way the door is shut
                logger.error("Locker %s didn't open for order %s: %s", number, request.get('order'), e)
                self.outbox.add({'kind': 'unlock', 'id': request['id'], 'status': 'failed', 'reason': str(e)[:200]})
                continue
            logger.info("Locker %s opened for order %s", number, request.get('order'))
            self.open_doors.add(number)
            opened.append(number)
            self.outbox.add({'kind': 'unlock', 'id': request['id'], 'status': 'opened'})
        if opened or wanted is not None:
            self.flush_quietly()
        return opened

    def flush_quietly(self):
        # the lockers thread sends its reports at once; a failure stays queued for the main loop
        try:
            self.outbox.flush(self.client)
        except Exception:
            logger.exception("Sending locker reports failed")

    def run_lockers(self, stop, every=1.0):
        """The lockers thread: a customer at the pickup screen shouldn't wait for a drink to finish."""
        while not stop.is_set():
            try:
                self.check_lockers()
            except Exception:
                logger.exception("Locker check failed")
            stop.wait(every)

    # --- the loop ---

    def tick(self):
        now = self.clock()
        if self.online:
            self.flush()
        # a part that ran out or broke (or was fixed) is told to the backend at once, not in a minute
        if self.online and self.hw.module_states() != self.sent_states:
            self.next_heartbeat = now
        if now >= self.next_heartbeat:
            self.next_heartbeat = now + self.heartbeat_every
            if self.check_in():
                self.flush()
            else:  # try again soon, so the shop reopens quickly once the backend is back
                self.next_heartbeat = now + min(self.heartbeat_every, self.offline_retry)
        if now >= self.next_temps and self.chilled:  # the first check-in says which probes to read
            self.next_temps = now + self.temps_every
            if self.read_temperatures():
                self.flush()
        made = []
        if self.online and not self.maintenance:
            for _ in range(self.max_orders_per_tick):
                down = self.modules_down()
                if down:
                    if self.hw.module_states() != self.sent_states:
                        self.check_in()
                    logger.debug("Not taking orders: %s down", ', '.join(down))
                    break
                result = self.make_next()
                if result is None:
                    break
                made.append(result)
        if self.online:
            self.check_lockers()
        return made

    def modules_down(self):
        states = self.hw.module_states()
        return [m for m in ESSENTIAL_MODULES if states.get(m) in DOWN_STATES]

    def status(self):
        """For the kiosk screen and staff: what the edge knows right now."""
        return {'online': self.online, 'shop_open': self.online and self.shop_open,
                'closed_reason': self.closed_reason if self.online else 'edge_offline',
                'dairy_lock': self.lock.tripped, 'dairy_lock_reason': self.lock.reason,
                'making': self.making, 'unsent_reports': len(self.outbox), 'modules': self.hw.module_states(),
                'modules_down': self.modules_down(), 'open_lockers': sorted(self.open_doors)}

    def run(self, stop, poll_every=3.0):
        """Ticks until stop (a threading.Event) is set."""
        while not stop.is_set():
            try:
                self.tick()
            except Exception:  # never let one bad reply stop the machine; the watchdog covers real crashes
                logger.exception("Edge tick failed")
            stop.wait(poll_every)


def _ingredient(chilled):
    return Ingredient(chilled['ingredient'], chilled.get('code'), chilled['name'])
