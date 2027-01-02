"""Reports the backend hasn't received yet, kept on disk so a network drop or a restart loses nothing.

Order results, locker reports and temperature readings go through here: they're saved first, then sent. When the
backend can't be reached they stay queued and go out, in order, once it's back. The same goes for a
reply that is about now rather than about the report (backend.TRY_LATER): the oldest report waits and
is tried again, and everything behind it waits too, as it all goes with the same key from the same
address and the base must get it in order. The file also
remembers the order being made right now, so a crash mid-drink can be reported as FAILED on restart.
"""
import json
import logging
import os
import threading
import time

from .backend import TRY_LATER, BackendRefused, BackendUnavailable

logger = logging.getLogger('edge.outbox')

FIRST_WAIT, LONGEST_WAIT = 5.0, 60.0  # seconds between tries; doubles each time
LONGEST_RETRY_AFTER = 3600.0


class Outbox:
    def __init__(self, path=None, clock=time.monotonic):
        """path=None keeps everything in memory (tests, --once runs)."""
        self.path, self.lock = path, threading.Lock()
        self.sending = threading.Lock()  # one flush at a time (main loop and lockers thread)
        self.pending, self.current = [], None
        self.clock, self.retry_at, self.wait, self.held = clock, 0.0, FIRST_WAIT, None  # held: the code we're waiting out
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    saved = json.load(f)
                self.pending, self.current = list(saved.get('pending', [])), saved.get('current')
            except (ValueError, AttributeError, TypeError, OSError) as e:
                # unreadable: keep the file for a look, start empty rather than refuse to start
                logger.error("Can't read %s (%s); moved aside, starting empty", path, e)
                try:
                    os.replace(path, path + '.unreadable')
                except OSError:
                    pass

    def _save(self):
        if not self.path:
            return
        tmp = self.path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump({'pending': self.pending, 'current': self.current}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)  # atomic, so a power cut leaves the old file or the new one

    def add(self, message):
        with self.lock:
            self.pending.append(message)
            self._save()

    def set_current(self, order_id):
        with self.lock:
            self.current = order_id
            self._save()

    def __len__(self):
        return len(self.pending)

    def flush(self, client):
        """Sends what's queued, oldest first. Returns True when everything went, False if something stays
        queued: the backend is unreachable, or said to try later and it isn't time yet. A message the backend
        really refuses is logged and dropped."""
        with self.sending:
            return self._flush(client)

    def _flush(self, client):
        while True:
            with self.lock:
                if not self.pending:
                    return True
                message = self.pending[0]
            if self.clock() < self.retry_at:
                return False
            try:
                deliver(client, message)
            except BackendUnavailable:
                return False
            except BackendRefused as e:
                if e.code in TRY_LATER:
                    self._hold(e, message)
                    return False
                # includes reports saved by the old version about orders the base doesn't know (404)
                logger.error("Backend refused %s: %s %s", message, e.code, e.data)
            except (KeyError, TypeError, AttributeError) as e:
                logger.error("Dropping malformed saved report %s (%s)", message, e)
            if self.held:
                logger.info("The backend is taking reports again")
            self.retry_at, self.wait, self.held = 0.0, FIRST_WAIT, None
            with self.lock:
                self.pending.pop(0)
                self._save()

    def _hold(self, e, message):
        if e.code != self.held:  # say it once, not at every try
            self.held = e.code
            level, why = (logging.ERROR, "is the machine key right?") if e.code in (401, 403) \
                else (logging.WARNING, "the backend is busy or slow")
            logger.log(level, "Reports are waiting (%d queued, oldest: %s): %s %s, %s They are kept and sent in order",
                       len(self.pending), message.get('kind'), e.code, e.data, why)
        if e.retry_after is not None:
            pause = min(float(e.retry_after), LONGEST_RETRY_AFTER)
        else:
            pause, self.wait = self.wait, min(self.wait * 2, LONGEST_WAIT)
        self.retry_at = self.clock() + pause


def deliver(client, message):
    kind = message.get('kind') if isinstance(message, dict) else None
    if kind == 'progress':
        client.report_progress(message['order'], message['status'], message.get('reason', ''), message.get('lockers'))
    elif kind == 'unlock':
        client.unlock_result(message['id'], message['status'], message.get('reason', ''))
    elif kind == 'door':
        client.locker_door(message['locker'], message['door_open'], message.get('empty'), message.get('fault', ''))
    elif kind == 'temperatures':
        client.send_temperatures(message['readings'])
    else:
        logger.error("Dropping unknown message %s", message)
