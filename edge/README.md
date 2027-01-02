# Edge service

The Python program that runs on each shop's edge computer, between the shared base backend (the `pos` base, API under `/v1`), the drink machine and the kiosk screen. It uses the standard library only (Python 3.11+), so there's nothing to install.

What it does, in a loop:

1. **Checks in** with the backend every minute with each module's state (`ok`, `low`, `empty`, `fault`). If check-ins stop, the backend closes the shop.
2. **Reads the fridge probes** every minute and sends the readings. A reading out of range, or a probe silent for 5 minutes, turns on the dairy lock here and at the backend. Only staff can clear it (the base's `chill_locked` flag, cleared in its admin); the edge follows once the fridge is cold again.
3. **Takes paid orders** from the base's queue (`machine/next-order` moves one to `making`), makes each cup (cup drop, ice, toppings, liquids, seal, pickup locker), and reports `ready` with the locker number, or `failed` with the reason. The base cancels and refunds an order that stays failed for 3 minutes. A failed cup goes to waste and is tried once more with a new cup, unless retrying can't help (no cups left).
4. **Opens pickup lockers.** Every second (its own thread, so nobody waits for a drink to finish) it asks the backend which locker doors customers are waiting at after typing their PIN or scanning their QR code, opens them, reports `opened` or `failed`, and reports each door when it closes again with whether the locker is empty. The order becomes `collected` once its door opened.
5. **Serves the kiosk screen** on port 8080: the built UI from `kiosk-app/dist`, the pickup station screen at `/pickup`, `/api/...` forwarded to the backend, and `GET /edge/status` (online, dairy lock, module states, open lockers) for showing "temporarily closed".

When the base can't be reached it finishes the drink in hand, keeps reading temperatures, and keeps every report in `edge-data/outbox.json` until the base is back. If the edge stops in the middle of a drink, that order is reported `failed` when it starts again (never made twice). An outbox file saved by the older version is still read; reports for orders the base doesn't know are refused and dropped.

**Refused for now.** A reply of 401 or 403 (the key was changed or is wrong), 408 or 429 (too slow, too many calls) keeps the report queued: it is tried again after 5 seconds, doubling to once a minute, or after a 429's `Retry-After`, and logged once. Everything behind it waits too, so the base gets reports in order, and no new order is taken until they are through. After changing the key, give the edge the new one and restart it; the queue is then sent. Do this within two hours: after that the base gives up on a drink the edge never reported, and refunds it. Only a real refusal (400, 404, 409, 422 and the rest) drops a report.

**Lost replies.** If the reply to `next-order` is lost on the network, the base has already moved the order to `making`. After any `next-order` that got no answer, and at start-up, once nothing is waiting to be reported, the edge asks `GET machine/orders` (what the base thinks this machine is making) and makes every order in it that it has no record of taking. Nothing new is taken until that question has been answered.

## Run it

Get a machine key (`mac_...`) for the shop from the base (its admin, or `Machine.issue_key()`):

```
MACHINE_KEY=mac_... python -m edge_service                    # base at http://127.0.0.1:8097
python -m edge_service --fault warm-fridge                    # try a fault (see below)
python -m edge_service --once                                 # one cycle, then stop
python -m edge_service --help                                 # every setting
```

While a machine has a key, its shop only takes orders while the edge service is checking in.

| Setting | Default | |
| --- | --- | --- |
| `EDGE_BACKEND_URL` | `http://127.0.0.1:8097` | the base; paths are added under `/v1` |
| `MACHINE_KEY` or `MACHINE_KEY_FILE` | | the machine's key; on a real kiosk use a file only root can read. The old `KIOSK_KEY` and `KIOSK_KEY_FILE` still work |
| `EDGE_DISPENSERS` | none | JSON (or a JSON file) mapping an ingredient code to `ice`, `topping`, `liquid` or `skip`; see below |
| `EDGE_DRIVER` | `simulator` | or a Python module with `build(**options)` returning a `Hardware` |
| `EDGE_FAULTS`, `EDGE_FAIL_RATE`, `EDGE_STEP_SECONDS` | none, 0, 0.5 | simulator only |
| `EDGE_DATA_DIR` | `./edge-data` | unsent reports |
| `EDGE_UI_DIR` | `../kiosk-app/dist` if built | the kiosk screen |
| `EDGE_HOST`, `EDGE_PORT` | `127.0.0.1`, `8080` | the screen's server |
| `EDGE_HEARTBEAT_SECONDS`, `EDGE_TEMPS_SECONDS`, `EDGE_POLL_SECONDS` | 60, 60, 3 | timings |

The screen's server forwards `/api/<path>` to the base as `/v1/<path>`, but only the calls the screens make (`CALLS` in `server.py`: shops, menu, orders, payment, pickup), so whoever reaches the screen can't reach the owner, staff or machine side. A new call in `kiosk-app/src/api.js` must be added there too. It passes `X-Order-Token`, `Idempotency-Key` and `X-Forwarded-For` (the caller's address is added, so the base's rate limits count each customer).

### Which dispenser takes an ingredient

The base's job lists each cup as `{name, options, ingredients: [{ingredient, code, name, unit, amount}]}` and doesn't say whether an ingredient is a liquid, a topping or ice. `maker.py` (`dispenser_for`) works it out in one place: code `ice` goes to the ice dispenser, unit `ml` to a liquid pump, unit `g` or `pc` to a topping hopper. An ingredient with any other unit fails the drink with a clear reason rather than being guessed. A real machine overrides single ingredients with `EDGE_DISPENSERS`, e.g. `{"brown-sugar": "liquid", "water": "skip"}`. The cup size is the option in group `size`.

Simulator faults: `warm-fridge` (dairy lock), `probe-silent` (lock after 5 minutes), `out-of-cups` (every drink fails, no retry), `seal-jam` (each drink retried once, then fails), `locker-jam` (locker doors don't open), `cup-left` (customers close the door without taking the cup). The simulator has 6 lockers holding 2 cups each; a pretend customer keeps an opened door open for `EDGE_DOOR_SECONDS` (8) and then closes it.

## Plugging in real hardware

`edge_service/hardware/base.py` has one interface per module: `CupDispenser`, `IceDispenser`, `ToppingDispenser`, `LiquidDoser`, `Sealer`, `PickupSlots`, `TemperatureSensor`. A driver implements them and returns them as a `Hardware` from `build()`; `hardware/simulator.py` is the example. Then set `EDGE_DRIVER=your_package.driver`. Nothing else changes.

Each method returns when its step is done and raises `HardwareFault` when it isn't (with `retryable=False` when a new cup won't help). Amounts come in the ingredient's unit from the base's job (ml, g or pc), and the driver maps each ingredient to its pump or hopper, usually by its code. Safety interlocks (e-stop, doors, motor limits) belong in the machine controller, not here.

## Code

| File | |
| --- | --- |
| `edge_service/service.py` | the loop: check-ins, temperatures, orders, status |
| `edge_service/maker.py` | turns a job from the base into machine steps, with the retry |
| `edge_service/safety.py` | the local dairy lock |
| `edge_service/backend.py` | the base's machine API |
| `edge_service/outbox.py` | reports kept on disk until sent |
| `edge_service/server.py` | kiosk screen, `/api` proxy, `/edge/status` |
| `edge_service/hardware/` | the interfaces and the simulator |

## Tests

```
cd edge && python -m unittest discover -s tests -t tests
```

These use the simulator and a pretend base (`tests/fakes.py`, same replies as the real machine API). The base has its own whole-order tests for the machine API.

## Not built yet

- A real locker driver (latch relays, door switches, a cup-present sensor per compartment): `PickupSlots.unlock`, `door_open`, `is_empty` are the interface; only the simulator implements them.
- Stock sensor levels, clean-in-place and waste reports (no backend API yet).
- Hiding single drinks when one ingredient or optional module (ice, toppings) is out. While cups, sealer, pickup or liquids are empty or faulty the edge takes no orders and the backend closes the shop, so paid orders wait for the refill.
- Start-up self-test and the daily routine from the hardware spec.
- Running it as a service on the kiosk (systemd unit with a hardware watchdog).
