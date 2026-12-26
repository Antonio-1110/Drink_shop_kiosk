# Drink shop ordering website and phone app

The chain's customer ordering app, built with Expo (React Native). It runs as a **website** that a
customer opens on their phone (and works on a desktop), and the same code also builds for iOS and Android.
It talks to the shared base backend (the `/v1` API of `pos/backend`), not to this repo's old Django backend.

The flow: open the site, **pick the shop** you will collect from (skipped when the business has only one
shop), browse that shop's menu, choose each drink's options, review the order, **pick a pickup time**
(as soon as possible, or a time in the next 7 days while the shop is open), place it, **pay**, then collect
with the **PIN or QR code**. It is mostly takeaway.

What it does with the base:

- `GET /v1/shops?business=<slug>`: the shop picker, with open or closed, the reason, and the next opening
  time in the shop's own time zone. The last shop is remembered. Changing shop keeps the cart and checks it
  against the new menu; anything not sold there is taken out, and the customer is told which.
- `GET /v1/shops/<id>/menu`: categories, items and **generic option groups** (min, max, default, price,
  sold out). Whatever groups an item has are drawn; nothing is hard-coded to size, sugar or ice. Names come
  from `names` by language (zh-Hans, then zh-Hant), else `name`. Nutri-Grade comes from `item.info`
  (shown for C and D, as the rules require).
- `POST /v1/shops/<id>/orders`: with `pickup_at` and an `idempotency_key`. The key is kept while the cart is
  unchanged, so a retry after a dropped connection never orders twice. The reply holds the order's token,
  PIN and QR text, which exist only there, so they are saved on the phone (browser storage on the web) and
  open orders show again on the menu after the tab was closed. The token is never put in a URL.
- `POST /v1/orders/<id>/payments`: the shop's payment methods (no choice is shown when there is one). The
  reply decides what the screen shows: `pay_path` (the test bank; opens in a new tab and the order page
  updates by itself), `qr_text` (drawn as a QR code), `pay_url` / `test_pay_url`, `expires_at`, `test_mode`.
- `GET /v1/orders/<id>` (polled with `X-Order-Token`) and `POST /v1/orders/<id>/cancel` while unpaid.
  Progress shows paid, being made, ready, collected. A failed or cancelled order says the money goes back
  automatically.

Money in the base is a whole number x 100 with the menu's currency; `lib/menu.ts` turns it into text.

The **drink designer** is hidden: the base has no designer yet. Its files are kept in `parked/` (not
built, not linted, not type-checked) so it can come back.

## Settings

| Variable | Default | What it is |
|---|---|---|
| `EXPO_PUBLIC_BUSINESS` | `demo-kiosk` | the business's slug in the base |
| `EXPO_PUBLIC_API_BASE` | `/api` on the web, `http://<dev computer>:8097` on a phone | where the base answers (`/v1/...` is added) |
| `BASE_PORT` | `8097` | dev server only: the port the `/api` proxy forwards to |

`EXPO_PUBLIC_*` values are baked in when the app starts or is exported, so set them before `npm run web`
or `expo export`.

## Run it

Start the base first (a practice copy listens on port 8097), then:

```
cd mobile-app
npm install
npm run web          # the website in your browser; the dev server forwards /api to the base on :8097
npm start            # QR code for Expo Go on a phone, or press a / i for an emulator
```

In the browser, `metro.config.js` forwards `/api` to `localhost:$BASE_PORT`, so there is no CORS to set up.
To use another base: `EXPO_PUBLIC_API_BASE=https://base.example.com npm run web` (the base must then allow
this site's origin).

## Build the website

```
EXPO_PUBLIC_BUSINESS=demo-kiosk EXPO_PUBLIC_API_BASE=https://base.example.com npx expo export --platform web
```

This writes a static single-page site to `dist/`. Serve it from any static host, with every path falling
back to `index.html` (the order page is `/order/<id>`, so a reload there must still load the app). Serve it
over HTTPS. If the site and the base share a domain, a reverse proxy can send `/api/` to the base and
the default `EXPO_PUBLIC_API_BASE=/api` needs no CORS; otherwise the base must allow this site's origin.
The test bank page opens at `<API_BASE>/v1/payments/sandbox/...` and only works while the base has
`PAYMENTS_SANDBOX=1`.

## Checks

```
npm run lint
npm run typecheck
npx expo export --platform web
```

## Layout

- `app/` screens (Expo Router): `(tabs)/index.tsx` shop picker and menu, `(tabs)/cart.tsx` order and pickup
  time, `shops.tsx` change shop, `order/[orderId].tsx` pay, progress and collect codes
- `components/` drink row and drawn cup, item options sheet, pickup time picker, order bar, collect code
- `lib/` `api.ts` calls, `cart.tsx` shops, menu, cart and saved orders, `menu.ts` types, prices and cart
  checks, `shopTime.ts` the shop's hours and pickup slots, `i18n.tsx` English and Chinese text
- `parked/` the hidden drink designer
- `constants/theme.ts` colour theme (tea green, milk cream, brown-sugar amber)
