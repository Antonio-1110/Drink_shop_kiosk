"""Talks to the shared base's machine API with the machine key (`Authorization: Machine mac_...`).

All paths are under /v1. Order ids are UUID strings, statuses are lower case.

    POST machine/heartbeat                  check in, get the shop state and the chilled ingredients
    POST machine/temperatures               probe readings (feeds the chill lock)
    POST machine/next-order                 take the oldest queued order (it becomes "making"); 204 when none
    GET  machine/orders                     orders the base thinks this machine is making (for a lost reply)
    POST machine/orders/<id>                report ready (with the lockers used) or failed
    GET  machine/lockers                    locker doors customers are waiting to have opened
    POST machine/lockers/unlocks/<id>       whether a door opened
    POST machine/lockers/<number>           a door closed, and whether the locker is empty

Network errors and 5xx replies raise BackendUnavailable, so the caller can keep the message for later.
4xx replies raise BackendRefused. Some of those are about now, not about the message (TRY_LATER).
"""
import json
import urllib.error
import urllib.request


API_PREFIX = '/v1'
# wrong or revoked key, timed out, rate limited: the same message can still be accepted later
TRY_LATER = (401, 403, 408, 429)


class BackendUnavailable(Exception):
    """The backend couldn't be reached or had a server error. Try again later."""


class BackendRefused(Exception):
    """The backend answered with a 4xx. Unless the code is in TRY_LATER, sending the same thing again won't help."""
    def __init__(self, code, data, retry_after=None):
        super().__init__(f"{code}: {data}")
        self.code, self.data, self.retry_after = code, data, retry_after


def urllib_transport(method, url, headers, body, timeout):
    """(status code, body bytes), and the Retry-After header as a third item when an error reply has one.
    Raises OSError (URLError is one) if there's no answer."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        wait = e.headers.get('Retry-After')
        return (e.code, e.read(), wait) if wait else (e.code, e.read())


def _seconds(retry_after):
    """Retry-After in seconds. None for the date form (or junk): our own waiting is used then."""
    try:
        return max(int(retry_after), 0)
    except ValueError:
        return None


class BackendClient:
    def __init__(self, base_url, key, timeout=10.0, transport=urllib_transport):
        self.base_url, self.key, self.timeout, self.transport = base_url.rstrip('/'), key, timeout, transport
        self.api = self.base_url + API_PREFIX

    def send(self, method, path, body=None):
        """(status code, parsed JSON or None). Raises BackendUnavailable or BackendRefused."""
        data = json.dumps(body).encode() if body is not None else None
        headers = {'Authorization': f"Machine {self.key}", 'Content-Type': 'application/json',
                   'Accept': 'application/json'}
        try:
            code, raw, *retry_after = self.transport(method, self.api + path, headers, data, self.timeout)
        except OSError as e:  # refused, timed out, DNS, TLS
            raise BackendUnavailable(str(e)) from e
        try:
            parsed = json.loads(raw) if raw else None
        except ValueError:
            parsed = None
        if code >= 500:
            raise BackendUnavailable(f"{code} from {path}")
        if code >= 400:
            raise BackendRefused(code, parsed, _seconds(retry_after[0]) if retry_after else None)
        return code, parsed

    def heartbeat(self, status, modules):
        return self.send('POST', '/machine/heartbeat', {'status': status.lower(), 'modules': modules})[1]

    def send_temperatures(self, readings):
        """readings: [{'ingredient': id, 'temp_c': 3.1, 'recorded_at': ISO time}]"""
        return self.send('POST', '/machine/temperatures', {'readings': readings})[1]

    def next_order(self):
        """The next order to make, or None when there's nothing."""
        code, job = self.send('POST', '/machine/next-order')
        return job if code == 200 else None

    def making(self):
        """Jobs (same shape as next_order) for the orders the base thinks this machine is making."""
        return self.send('GET', '/machine/orders')[1] or []

    def report_progress(self, order_id, status, reason='', lockers=None):
        body = {'status': status.lower(), 'reason': reason}
        if lockers:
            body['lockers'] = list(lockers)
        return self.send('POST', f"/machine/orders/{order_id}", body)[1]

    def lockers(self):
        """{'unlocks': [{'id', 'locker', 'order'}], 'lockers': [...]}"""
        return self.send('GET', '/machine/lockers')[1]

    def unlock_result(self, unlock_id, status, reason=''):
        return self.send('POST', f"/machine/lockers/unlocks/{unlock_id}", {'status': status.lower(), 'reason': reason})[1]

    def locker_door(self, number, door_open, empty=None, fault=''):
        body = {'door_open': door_open, 'empty': empty}
        if fault:
            body['fault'] = fault
        return self.send('POST', f"/machine/lockers/{number}", body)[1]
