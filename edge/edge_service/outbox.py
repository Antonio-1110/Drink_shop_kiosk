"""Reports the backend hasn't received yet, kept on disk so a network drop or a restart loses nothing.

Order results, locker reports and temperature readings go through here: they're saved first, then sent. When the
backend can't be reached they stay queued and go out, in order, once it's back. The file also
remembers the order being made right now, so a crash mid-drink can be reported as FAILED on restart.
"""
import json
import logging
import os
import threading

from .backend import BackendRefused, BackendUnavailable

logger = logging.getLogger('edge.outbox')


class Outbox:
    def __init__(self, path=None):
        """path=None keeps everything in memory (tests, --once runs)."""
        self.path, self.lock = path, threading.Lock()
        self.sending = threading.Lock()  # one flush at a time (main loop and lockers thread)
        self.pending, self.current = [], None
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
        """Sends what's queued, oldest first. Returns True when everything went, False if the backend
        is unreachable (the rest stays queued). A message the backend refuses is logged and dropped."""
        with self.sending:
            return self._flush(client)

    def _flush(self, client):
        while True:
            with self.lock:
                if not self.pending:
                    return True
                message = self.pending[0]
            try:
                deliver(client, message)
            except BackendUnavailable:
                return False
            except BackendRefused as e:
                # includes reports saved by the old version about orders the base doesn't know (404)
                logger.error("Backend refused %s: %s %s", message, e.code, e.data)
            except (KeyError, TypeError, AttributeError) as e:
                logger.error("Dropping malformed saved report %s (%s)", message, e)
            with self.lock:
                self.pending.pop(0)
                self._save()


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
