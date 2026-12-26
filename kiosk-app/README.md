# Kiosk app

The touchscreen ordering UI customers use at the kiosk. React 19 + Vite, talking to the shared
base backend (orders, menus, payments, machines; its `/v1` API).

## Run it

Start the base first (a practice copy listens on http://localhost:8097). Then:

```
npm ci
npm run dev        # http://localhost:5173
```

In development Vite forwards every `/api/...` request to the base (`/api/v1/...` becomes `/v1/...`, see
`vite.config.js`), so the browser only ever talks to one origin. The base is `VITE_BACKEND`, by default
http://localhost:8097.

| Script | What it does |
| --- | --- |
| `npm run dev` | Dev server with hot reload |
| `npm run build` | Production build into `dist/` |
| `npm run preview` | Serve the production build locally |
| `npm run lint` | ESLint |
| `npm test` | Unit tests (Vitest, with fake timers for the idle timeout) |

## Settings

Set these in the environment or in a `.env.local` file next to this README.

| Variable | Default | What it does |
| --- | --- | --- |
| `VITE_BUSINESS` | `demo-kiosk` | The business (slug) this kiosk belongs to |
| `VITE_SHOP` | `tampines` | Which of its shops (slug) this kiosk orders at. The shop's id is looked up once through `GET shops?business=` and kept; a failed lookup is tried again |
| `VITE_BACKEND` | `http://localhost:8097` | Where the Vite dev server sends `/api` (dev only) |
| `VITE_API_BASE` | `/api` | Path prefix of the API in the browser. Set a full URL when the base isn't behind the Vite proxy |
| `VITE_PUBLIC_BACKEND` | none | The base's address as a customer's phone reaches it. The test bank's QR code is built from it; without it the QR holds this page's own address |
| `VITE_BRAND_NAME` | `Tea House` | The name in the corner |
| `VITE_IDLE_TIMEOUT_SECONDS` | `60` | Seconds with no touches before the "Still there?" screen. It then counts down 30 seconds |

## How an order flows

Money in the base is a whole number x 100 (`380` is $3.80); the screens turn it into dollars.

1. **Menu** (`/`, `/c<id>`): the shop's menu from `GET shops/<id>/menu`. The sidebar and routes follow the
   menu's categories (names in the customer's language from `names`, else `name`). A drink is a generic
   item with option groups (size, sugar, ice, ...: `default`, `min`, `max`, options with `price` and
   `sold_out`); the options sheet draws whatever groups the item has. Sold-out drinks and options show as
   sold out. The Nutri-Grade mark comes from `item.info.nutri_grade` (shown for C and D). The menu and the
   shop's open/closed state are fetched again every 30 seconds. A closed shop shows its calm closed
   message in place of the drinks.
2. **Cart** (`/cart`): one line per drink with its choices and a quantity. **Continue to payment** places
   the order (`POST shops/<id>/orders`, one line per cart line, `channel: kiosk`) with a random
   idempotency key that is kept while the same cart is sent again, so a retry never makes a second order.
   The reply's token (for `X-Order-Token`), pickup PIN and pickup QR text travel to the next screen,
   since the base sends them only once.
3. **Payment** (`/payment/:orderId`): starts a payment with the shop's first payment method. The reply has
   either `pay_path` (the test bank: a QR of that page's full address, see `VITE_PUBLIC_BACKEND`) or
   `qr_text`, with the amount, `expires_at` and `test_mode`. The page asks the base every few seconds
   whether the order is still `placed`; once it moves on it shows "Thank you", the short order number,
   and the pickup PIN and QR the customer uses at the pickup station. If the order is `cancelled` it says
   so. **Cancel order** cancels it at once (`POST orders/<id>/cancel`).
4. **Collect** (`/collect`, "Collect an app order" in the sidebar) and the **pickup station**
   (`pickup.html`, or `/pickup` in dev): the customer types the PIN on the keypad, or scans the pickup QR.
   The code goes to `POST shops/<id>/pickup`. The station shows which locker is opening and follows the
   door (`GET pickup/unlocks/<id>`: `pending`, `opened`, `failed`). Refusals: `not_found`, `not_ready`,
   `already_collected`, and 429 for too many tries.

The drink designer ("Design your own") is not available: the base has no custom drinks yet. Its files
(`DesignerPage.jsx`, `designer.js`) are left in place and unhooked in `App.jsx` and `Sidebar.jsx`.

**Idle timeout.** If nobody touches the screen for 60 seconds, a "Still there?" screen asks whether to
**Continue** or **Start over** and counts down 30 seconds. Continue keeps the order going. Start over,
or no answer, clears the cart,
an unpaid order is cancelled through the cancel endpoint so its ingredients go back on sale, and the
kiosk returns to the menu. It stays quiet on the menu with an empty cart, never fires while the
collect screen is checking a code or showing its result, and is held off on the payment screen while
the QR code is up waiting for payment (the customer is on their phone; the payment window releases
the ingredients if they walked away). Pages hold it off
with `useIdlePause(true)` and add timeout clean-up with `useIdleCleanup(fn)` (`src/idleContext.js`).

## Code map

| Path | What's there |
| --- | --- |
| `src/App.jsx` | Routes, cart state, and the menu and shop reload |
| `src/api.js` | Every call to the base: shop lookup, menu, orders, payments, pickup |
| `src/menu.js` | Reads the menu, picks and prices options, the cart sums, names by language |
| `src/closed.js` | The closed-shop message, in the customer's language |
| `src/IdleProvider.jsx`, `src/idleContext.js` | The idle timeout and the hooks pages use to pause it or clean up |
| `src/pages/` | Menu, cart, payment and collect screens |
| `src/pickup/` | The pickup station (its own page) |
| `src/components/` | Sidebar navigation, drink cards, options sheet, QR drawing |
| `src/baseQuotes.json` | A menu and the base's quotes for it, which `parity.test.js` checks the kiosk's price sums against |

## Base API used

Documented in the base itself (the list is at `/docs/` on the base).

| Call | Used for |
| --- | --- |
| `GET /v1/shops?business=` | Finding the shop; whether it is open and why not; its payment methods |
| `GET /v1/shops/{id}/menu` | The menu |
| `POST /v1/shops/{id}/orders` | Placing the order |
| `GET /v1/orders/{id}` | Checking whether the order is paid (`X-Order-Token`) |
| `POST /v1/orders/{id}/payments` | Starting the payment |
| `POST /v1/orders/{id}/cancel` | The Cancel button |
| `POST /v1/shops/{id}/pickup` | Collecting a ready order with its PIN or QR text |
| `GET /v1/pickup/unlocks/{id}` | Following a locker door |
