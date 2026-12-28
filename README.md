# Drink_shop_kiosk

Self-order kiosk for a drink shop: a React + Vite touchscreen UI and a Django REST backend that tracks per-shop ingredient stock.

New here (person or agent)? [AGENTS.md](AGENTS.md) routes you: the [repo map](docs/map/AGENTS.md) of the backend, the [business plan](docs/business/business-plan.md) (costs per drink, payment fees, break-even) and the [hardware spec](docs/hardware-spec.md).


## Built on the shared base

Menus, orders, payments, stock and the phone ordering site come from the shared base in the POS repo (`Antonio-1110/pos`). This repo holds only what is special about a drink kiosk:

| Folder | What it is |
|---|---|
| `kiosk-app/` | the touchscreen and the pickup screen |
| `edge/` | the machine program |
| `site/demo-kiosk/` | our own pieces of the base's takeout site: drink pictures, the Nutri-Grade mark and the locker code. The folder's name is the business's short name in the base. What a piece can do is in the POS repo's `sites/README.md` |
| `BASE_VERSION` | the base version this repo was checked with |

`kiosk_backend/` is the old backend: it stays until the base also has custom drinks and the technician app, and the sections below still describe it.

To try it with test payments and a simulated machine:

```bash
sh ~/pos/backend/demo.sh   # a practice copy of the base, on port 8097
./demo.sh                  # builds and starts the screens; ./demo.sh stop ends them
```

Kiosk: http://localhost:8098. Pickup screen: http://localhost:8098/pickup. Phone site: http://localhost:8097/order/demo-kiosk.

**Taking a newer base:** run `base-test/run.sh base-2` (needs Docker and a clone of the POS repo). It starts a throwaway copy of that version and takes phone orders through payment, the machine program and the locker, and checks prices and our site pieces. If it passes, put `base-2` in `BASE_VERSION` and commit. A real server runs that version of the base with `SITES_DIR` pointing at `site/`.

## Update the laptop

Over SSH, after updating the POS (its README has those commands), because the kiosk needs the base running on port 8097:

```bash
cd ~/apps/kiosk && git pull && ./demo.sh   # rebuilds and restarts the screens, 8098
```

The laptop can also update the kiosk itself once a version on `main` passes the tests ([deploy/live.sh](deploy/live.sh), and `deploy/server/README.md` in the POS repo). That is built but not switched on.

## Run it locally

The quick way, from the repo root (needs Python 3 and Node.js):

```
./dev.sh           # installs dependencies, migrates, starts both; Ctrl-C stops them
./dev.sh --help    # run only one side, set up only, or run the tests
```

Or by hand:

Backend (http://localhost:8000):

```
cd kiosk_backend
export DJANGO_DEBUG=1              # local development settings
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo          # demo shops, drinks, recipes and stock
python manage.py seed_demo_history  # optional: a month of made-up orders and fridge readings
python manage.py createsuperuser    # for /admin
python manage.py runserver
```

Staff sign in at http://localhost:8000/admin/. The **Dashboard** link at the top of every admin
page (http://localhost:8000/admin/dashboard/) shows charts of orders and their statuses, sales,
popular drinks, stock running out, fridge temperatures, and orders that need attention.

The **technician app** at http://localhost:8000/tech/ is the phone-sized page for whoever looks
after the unstaffed shops (same staff login, English/中文). It covers day-to-day customer service
(find an order by number, PIN or payment reference, see its whole timeline, refund, remake for free,
make a new pickup code, open the customer's locker, write notes and complaints) and record keeping
(stock restock/waste/count, menu prices and on/off sale, fridge readings, dairy lock, cleaning,
incidents, lockers). Every change goes through the usual backend rules and is written to the
logbook (`kiosk_backend/technician/`), which can't be edited afterwards.

To run the backend the way it runs on a server (PostgreSQL, gunicorn, the background-jobs worker,
daily backups, HTTPS, a staging copy), see [deploy/README.md](deploy/README.md):

```
cp .env.example .env    # set POSTGRES_PASSWORD and DJANGO_SECRET_KEY
docker compose up -d --build
```

Settings come from environment variables:

| Variable | What it does |
| --- | --- |
| `DATABASE_URL` | The database, e.g. `postgres://kiosk:password@db:5432/kiosk`. Unset means a local SQLite file (what `./dev.sh` uses). `docker-compose.yml` sets it. |
| `DJANGO_DEBUG` | `1` for local development. Leave unset in production. |
| `DJANGO_SECRET_KEY` | Required when `DJANGO_DEBUG` is off. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names the server answers to in production. |
| `DJANGO_HTTPS` | `1` when the site is served over HTTPS: redirects HTTP to HTTPS, HTTPS-only cookies, HSTS. |
| `WEB_CONCURRENCY` | gunicorn worker processes in the Docker image (default 2). |
| `LOG_LEVEL` | How much the server logs when `DJANGO_DEBUG` is off (default `INFO`). |
| `LOG_FORMAT` | `plain` (default) or `json`: one JSON object per log line, for a log service. Every request is logged once with its id (also sent back as the `X-Request-ID` header), status, time taken and database queries. |
| `SLOW_REQUEST_MS`, `SLOW_REQUEST_QUERIES` | A request slower than this (default 1000 ms) or running this many database queries (default 60) is logged as a warning. |
| `DJANGO_NUM_PROXIES` | How many proxies in front add to `X-Forwarded-For`: `1` behind Caddy or a platform's load balancer, `0` (default) when reached directly. Rate limits count by the visitor's address, so this must be right or one visitor can get round them. |
| `DJANGO_CACHE` | Where rate-limit counts are kept: `database` (default in production, shared by all gunicorn processes; `release.sh` makes the table) or `memory`. |
| `ADMIN_LOGIN_ATTEMPTS`, `ADMIN_LOGIN_WINDOW_MINUTES` | Wrong staff passwords (admin login or API Basic auth) from one address before it is locked out, and for how long (default 10 in 15 minutes). |
| `REQUIRE_ORDER_TOKEN` | `1` to make an order's payment, QR code and status endpoints refuse requests without its `order_token` (`X-Order-Token` header or `?order_token=`). A wrong token is always refused. Turn on once the kiosk and app send it. |
| `PICKUP_ATTEMPTS_PER_MINUTE`, `PICKUP_FAILURES_PER_SHOP_PER_MINUTE` | Pickup PIN attempts per address (default 10) and wrong codes per shop from all addresses together (default 20) each minute. |
| `ORDERS_PER_MINUTE` | Orders one address can place a minute (default 20). |
| `DJANGO_HSTS_SECONDS` | How long browsers remember to use HTTPS (default 3600). Raise it once HTTPS is known to work. |
| `PAYNOW_PROXY_TYPE` | `UEN` (a company, the default) or `MOBILE` (a +65 number registered with PayNow). |
| `PAYNOW_PROXY_VALUE` | The company's UEN, or the mobile number as `+6591234567`. Required when `DJANGO_DEBUG` is off; development uses a dummy UEN. |
| `PAYNOW_MERCHANT_NAME` | Name shown in the customer's banking app (25 characters max). |
| `PAYNOW_MERCHANT_CITY`, `PAYNOW_MERCHANT_CATEGORY_CODE` | Optional; default `Singapore` and `0000`. |
| `PAYMENT_METHODS` | Payment methods customers can use, comma-separated: `paynow`, `sandbox`, `stripe_paynow`, `stripe_grabpay` (default `paynow`, plus `sandbox` in development). See [docs/payments.md](docs/payments.md). |
| `PAYNOW_METHOD` | Which method the "scan to pay with PayNow" screens use: `sandbox` in development, `stripe_paynow` with Stripe, else `paynow`. |
| `PAYMENTS_SANDBOX` | Turns on the fake test bank (on in development only). Never on for a shop taking real orders. |
| `PUBLIC_BASE_URL` | This backend's address as customers' phones reach it, for QR codes that open a page (`./dev.sh --lan` sets it). |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_LIVE` | Stripe keys for `stripe_paynow` / `stripe_grabpay`. Test keys move no money; a live key also needs `STRIPE_LIVE=1`. |
| `PAYNOW_HOLD_MINUTES`, `PAYMENT_HOLD_MINUTES` | How long a PayNow payment (or any other method) stays open, default 10. The order's ingredients are held that long. |
| `PAYMENT_START_GRACE_MINUTES` | Time to start paying after ordering, or to try another method after one fails (default 2). |
| `ORDER_MAX_HOLD_MINUTES` | The longest any order can hold stock (default 30). |
| `MACHINE_SIMULATOR` | `1` to hand over paid orders without a drink machine reporting them made (on by default with `DJANGO_DEBUG`). Leave off once machines are connected. |
| `MACHINE_HEARTBEAT_TIMEOUT_SECONDS` | A shop whose machine has a kiosk key stops taking orders if the machine hasn't checked in for this long (default 180). |
| `EXPIRE_ORDERS_EVERY_SECONDS` | How often the background jobs cancel unpaid orders that ran out of time (default 60). |
| `CHECK_ORDERS_AT` | When the daily order check runs, `HH:MM` in the backend's time zone (default `04:00`). |
| `DJANGO_TIME_ZONE` | Time zone for the dashboard's days and hours and for `CHECK_ORDERS_AT` (default `Asia/Singapore`). Times are stored in UTC either way. |
| `STAFF_ALERT_EMAILS` | Comma-separated addresses emailed when the daily check finds a problem or a shop alert opens (see Running without staff). |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | The mail server those emails go through (port 587 with TLS by default). With `DJANGO_DEBUG` and no `EMAIL_HOST`, emails are printed to the console instead. |

How stock and payment fit together (`kiosk_backend/checkout/`):

- Placing an order holds its ingredients, so nobody else can buy them.
- The hold lasts as long as the customer's payment is open. Each payment method sets that time, so there is no single fixed timeout. Tapping **Cancel** on the payment screen releases the hold at once.
- When a payment runs out, the payment method is asked whether it was paid after all before the order is cancelled.
- Every payment method confirms payment through one function, `checkout.services.confirm_payment`. A payment that arrives after its order was cancelled gets the ingredients back if they are still there. If they have sold out, it is refunded, or flagged for staff under **Payment attempts** when the method can't refund automatically.
- Each payment method is one `Provider` class (`checkout/providers.py`; Stripe in `checkout/stripe_gateway.py`). Payment notifications arrive at `/checkout/webhooks/<method>/`, and Stripe's at `/checkout/webhooks/stripe/`. Test payments without a bank or any money: see [docs/payments.md](docs/payments.md).
- Unpaid orders whose time has run out are cancelled every minute by the background jobs (below), so a quiet night doesn't leave them "waiting for payment". The same clean-up also runs whenever the kiosk loads the menu or takes an order, and by hand with `python manage.py expire_orders`.
- With the plain company PayNow QR (`paynow`), staff confirm payments with **Mark as paid** under **Orders** in `/admin`. With Stripe they're confirmed automatically. In development the PayNow screen shows a test QR code instead, which opens a fake bank at `/checkout/sandbox/`.

Only the kiosk's ordering endpoints are public. Everything else, including `PATCH /operation/inventory/...`, needs a staff login.

Frontend (http://localhost:5173, proxies `/api` to the backend):

```
cd kiosk-app
npm install
npm run dev
```

The kiosk shows shop 1 by default; set `VITE_SHOP_ID` to use another shop.

PayNow QR codes are built by `kiosk_backend/payments/paynow.py`, a standalone module that follows the SGQR (EMVCo) format and has no Django dependency, so the kiosk's edge service can reuse it. Order codes are single-use, carry the amount and an `ORDER<id>` reference, and stop working after the day the order expires. A payment gateway (Stripe, see [docs/payments.md](docs/payments.md)) confirms automatically that a customer paid.

Drink designer: `GET /ordering/designer/options/?shop_id=` lists the sizes, prices and ingredients customers can build a drink from, and an order item can carry `custom: [ingredient codes]` instead of `drink`. Amounts and price come from **Drink designer settings** in `/admin`, and the ingredients are held like any menu drink.

Pickup: every order gets a 6-digit PIN and a QR code, returned only in the reply to placing it. The machine puts a finished order in a pickup locker and reports its number. At the **pickup station** (its own screen beside the lockers, separate from the ordering kiosk: `kiosk-app/pickup.html`, served at `/pickup` by the edge service and the Vite dev server) the customer types the PIN or scans the QR code with the camera or a barcode scanner, which calls `POST /ordering/pickup/`. The backend asks the machine to open that locker and the order becomes collected once the door has opened; the screen follows it on `GET /ordering/pickup/unlocks/<id>/`. Staff can open, empty or take lockers out of service under Lockers in `/admin`. With `MACHINE_SIMULATOR` on, doors "open" at once. A customer who scans before the drink is made is told it's still being made. Attempts are limited per machine (`PICKUP_ATTEMPTS_PER_MINUTE`, default 10), so PINs can't be guessed.

Limits on the public ordering endpoints: an order (or a cart check) can have at most `ORDER_MAX_ITEMS` drinks (default 20), and each device (by IP) can place at most `ORDERS_PER_MINUTE` orders a minute (default 20), so nobody can tie up a shop's stock with fake orders.

## Order statuses

An order goes **Waiting for payment → Paid → Being made → Ready to collect → Collected**. An unpaid order can be **Cancelled** (by the customer, the idle timeout, or running out of time), and a payment that arrives late can still make it Paid. A drink the machine couldn't make is **Couldn't be made**: the machine can try again (back to Being made), or staff refund it with **Refund selected orders the machine couldn't make** under **Orders** in `/admin`, which makes it **Not made, refund needed**. Failed orders show the machine's reason in the order list.

Every change is checked against these moves (`kiosk_backend/ordering/status.py`) and kept in the order's history with who made it and why.

The machine's edge service reports each step with `POST /ordering/orders/<id>/progress/` and `{"status": "PREPARING" | "READY" | "FAILED", "reason": "..."}`. It must send its kiosk's key as `Authorization: Kiosk <key>`; make one with `python manage.py kiosk_key <machine ID>` (shown once; running it again replaces the key). A kiosk can only report orders at its own shop. Until a machine is connected, `MACHINE_SIMULATOR` stands in for it in development.

## The drink machine (running without staff)

The machine's edge service uses these, all with its kiosk key (details at `/api/docs/`):

- `POST /operation/machine/heartbeat/`: check in about once a minute with `{"status": "ONLINE" | "MAINTENANCE", "modules": {...}}`. Once a machine has a key, its shop only takes orders while check-ins keep coming (`MACHINE_HEARTBEAT_TIMEOUT_SECONDS`); the menu is empty and new orders get a 503 otherwise. The reply lists the chilled ingredients to send temperatures for.
- `POST /operation/machine/temperatures/`: `{"readings": [{"ingredient": <id>, "temp_c": 3.2}]}`. A reading outside the ingredient's safe range turns on the dairy lock: every chilled ingredient goes off sale (other drinks keep selling) until staff untick **SFA locked** on the kiosk in `/admin`.
- `POST /operation/machine/next-order/`: takes the oldest paid order (moving it to Being made) and returns each drink's ingredients and amounts; 204 when there's nothing to make. A paid order that needs a locked ingredient is failed for a refund instead. Then report READY or FAILED on the progress endpoint above.

To run the shop end to end without hardware, add a kiosk for the shop in `/admin`, make its key, and start the simulated machine next to the backend:

```
python manage.py kiosk_key <machine ID>
python manage.py simulate_machine --key <key>                      # makes every paid order
python manage.py simulate_machine --key <key> --fault warm-fridge  # also: out-of-cups, offline, --fail-rate 0.3
```

Set `MACHINE_SIMULATOR=0` while it runs, so pickup doesn't make orders by itself.

The real kiosk-side program is the edge service in [`edge/`](edge/README.md): it does the same over the same API behind a hardware interface (simulated for now), keeps the local dairy lock, queues reports while offline, and serves the kiosk screen. `./dev.sh --backend --edge` runs it with a dev kiosk key.

### Simulating whole days

`python manage.py simulate_day` runs a full day (08:00 to 22:00, Singapore time) at a pretend shop in a few
seconds, on a simulated clock, through the real API: kiosk and phone customers order, pay, cancel, walk away,
time out, pay late, pay twice or the wrong amount, and collect with their PIN or QR code; the pretend machine
checks in, sends fridge temperatures, makes drinks and has a warm fridge, runs out of cups and goes offline on a
timetable; the background jobs run every minute. It then checks every order's status against what its customer
and the machine did, every status change, every payment against the order total, and stock against what the
orders used, and lists anything wrong (exiting with an error, so it can run in CI). Nothing is saved unless you
pass `--keep`.

```
python manage.py simulate_day                          # yesterday, with the default faults
python manage.py simulate_day --days 3 --seed 7        # same seed, same days
python manage.py simulate_day --orders-per-hour 40 --stock-factor 1 --no-faults
python manage.py simulate_day --fault offline,12:30,10 --fault warm-fridge,15:00,20
python manage.py simulate_day --keep                   # keep it, e.g. to look at in the dashboard
```

## Background jobs

`python manage.py run_jobs` runs, until stopped:

- every minute: cancel unpaid orders whose time has run out and put their ingredients back (`expire_orders`), mark machines that stopped checking in as offline (`check_machines`), and recover and alert (`recover_shops`, below);
- once a day at `CHECK_ORDERS_AT`: check that orders, stock and payments add up, and email `STAFF_ALERT_EMAILS` if not (`check_orders --email`).

### Running without staff

Every minute `recover_shops` (operation/recovery.py and alerts.py) makes sure a customer who paid gets either their drink or their money back, without anyone on site:

- a drink the machine reported FAILED is refunded after `AUTO_REFUND_FAILED_AFTER_MINUTES` (3), unless the machine retried it;
- a drink "being made" for longer than `STUCK_PREPARING_MINUTES` (10) + `MINUTES_PER_DRINK` (2) per cup while the machine keeps checking in is marked FAILED, so it gets refunded (a silent machine gets `SILENT_MACHINE_WAIT_MINUTES`, 120, longer to come back and finish it);
- a paid order still waiting after `PAID_WAIT_MAX_MINUTES` (30) while its shop can't make drinks is refunded, and its ingredients go back on sale;
- after `MACHINE_FAILURES_TO_PAUSE` (3) failed drinks in a row the shop stops selling (`machine_not_ready`) until a drink is made, the machine checks in with MAINTENANCE, or staff use "resume selling" on the kiosk in the admin;
- a refund the payment method turned down is retried every `REFUND_RETRY_MINUTES` (15).

Then it opens, updates and clears **alerts** (admin → Alerts) for: a machine silent for `MACHINE_OFFLINE_ALERT_MINUTES` (10; not if it said MAINTENANCE first, so switch it to MAINTENANCE before turning it off for the night), a part empty or faulty, a machine failing drinks, the dairy lock, ingredients at their reorder threshold, and refunds to make by hand. `STAFF_ALERT_EMAILS` get one email per change: new alerts, reminders every `ALERT_REMIND_HOURS` (6) while open, and alerts that cleared by themselves.

`./dev.sh` starts `run_jobs` next to the backend. In production run one copy next to the web server, kept running by whatever runs the server (a systemd service, a Docker container with the same image, or a supervisor). Or, from cron:

```
* * * * *  cd /path/to/kiosk_backend && python manage.py expire_orders --verbosity 0 && python manage.py check_machines --verbosity 0 && python manage.py recover_shops --verbosity 0
0 4 * * *  cd /path/to/kiosk_backend && python manage.py check_orders --email
```

`python manage.py check_orders` can be run any time; it changes nothing and lists each broken rule with the order IDs:

- held stock only belongs to orders waiting for payment;
- every paid order (paid, being made, ready, couldn't be made, collected) has a succeeded payment, and every order needing a refund has a payment marked for refunding;
- the status history ends in the order's current status;
- each order's stock movements add up to its holds;
- no two open orders at a shop share a pickup PIN.

## Reaching the old backend from a phone

```
./dev.sh --lan            # or ./dev.sh --lan --backend to skip the kiosk UI
```

The backend then listens on your network as well as on localhost, and prints the address phones use (`http://<your computer's IP>:8000`). Keep the phone on the same Wi-Fi. Without `--lan` the backend only answers on this computer. For a server, set `DJANGO_ALLOWED_HOSTS` to its host name instead.

No CORS setup is needed: the kiosk goes through its dev server's `/api` proxy.

## API contract

The backend's endpoints are described in [`kiosk_backend/openapi.yaml`](kiosk_backend/openapi.yaml) (OpenAPI 3). With the backend running, browse it at http://localhost:8000/api/docs/. After changing an endpoint, regenerate the file with `python manage.py spectacular --file openapi.yaml`; a test fails if it is out of date.

## Drink designer

Customers can build their own drink from the shop's ingredients, on the kiosk ("Design your own"). The base has no custom drinks yet, so the page is hidden for now; the phone version was removed with the old phone app and is in the git history before 2026-12-28 (`mobile-app/parked/`). Liquids share the cup by each ingredient's `share` (tea 3 : milk 2 : fruit 1), so picking more of them makes each smaller; toppings split the size's topping allowance. The sugar level sets the Brown sugar syrup and the ice level sets the ice.

Staff set prices and amounts in the Django admin: the designer settings hold a cup price per size, a default price per liquid and per topping, and the amounts per size, and each ingredient can override its price. The kiosk reads these from `GET /ordering/designer/options/`.

A designed drink can be written as a code like `DD1:144:OT-OM-TP`: size, sugar and ice digits, then each ingredient's short code. The kiosk's designer page reads it from a QR reader that types like a keyboard, from a `?code=` link, or typed into the box, and fills in the drink.

## Tests

```
./dev.sh --check     # everything CI runs: lint, backend + edge + kiosk tests, kiosk build
./dev.sh --test      # just the backend and edge service tests
```

Run `./dev.sh --check` before pushing to main. CI (`.github/workflows/ci.yml`) runs the same checks after the push, and it fails if test coverage drops below 90% for the backend (`kiosk_backend/pyproject.toml`) or for the edge service (`edge/pyproject.toml`).

`base-test/run.sh` checks this repo against the shared base (see above). CI can't run it, because the POS repo is private, so run it before changing `BASE_VERSION`, `edge/` calls or `site/`.

`test-cases/` holds what the old backend charges and grades for a set of designed drinks. After you deliberately change pricing or grading there, refresh the file with `UPDATE_TEST_CASES=1 python manage.py test ordering.test_app_parity` (in `kiosk_backend/`).


## What's next

The to-do list lives in [issue #12](https://github.com/Antonio-1110/Drink_shop_kiosk/issues/12).
