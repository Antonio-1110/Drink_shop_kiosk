---
name: business-plan
description: Business plan for the unstaffed bubble tea kiosk in Singapore; read before pricing, payments or hardware buying decisions
status: draft, prices checked 2026-12-05
---

# Business plan: unstaffed bubble tea kiosk, Singapore

Draft, December 2026. Every figure comes from [assumptions.toml](assumptions.toml) through
[model.py](model.py); the full tables are in [numbers.md](numbers.md). Where this page quotes a number,
numbers.md is the source: rerun the model and update this page when assumptions change.
Figures marked "est." in the assumptions are working estimates, not quotes.

## 1. The idea in one paragraph

A self-service bubble tea kiosk that needs no staff on site. Customers order on a touchscreen or the
phone app, pay by PayNow, card or GrabPay, and collect a sealed cup from a pickup window with a QR code
or 6-digit PIN. A drink machine makes each cup from a recipe the backend sends. Staff only restock,
clean and fix faults, about 1.5 hours a day. With no counter staff, the menu sells at S$2.80 to S$6.00,
at or below what staffed chains charge, without discounts or coupons.

## 2. Customers and site

- **Who buys:** office workers, students and shoppers who want a quick, cheaper cup, including
  late-evening buyers when staffed shops have closed.
- **Site (open decision 2 in the [hardware spec](../hardware-spec.md)):** an indoor kiosk spot of
  50 to 100 sq ft in a suburban mall, office lobby or near an MRT exit. Indoors keeps the machine dry
  and cool and gives steady footfall. The base case assumes S$3,000 a month rent. Prime MRT or Orchard
  spots run S$5,000 to S$8,000 and need about 100 cups a day to break even (section 6).
- **Edge over staffed shops:** no wages at the counter, open longer hours, and the same drink every time.
  The trade-off: a fault stops sales until someone comes, which the backend's alerts and automatic
  refunds handle.

## 3. Unit economics: what one drink costs

![Cost per small drink by ingredient](charts/1-cost-per-drink.png)

Raw ingredients plus cup, film and straw cost **S$0.32 to S$1.62 for a small cup**, 12% to 34% of its
price. The average cup across the menu mix sells for **S$4.43** and costs **S$1.10** in ingredients and
packaging.

Where that S$1.10 goes on an average cup:

| Part | Per cup | Share of price | Notes |
| --- | --- | --- | --- |
| Tea base (black, green, oolong) | S$0.09 | 2% | Brewed from leaf; the cheapest part |
| Milk (fresh, oat) | S$0.34 | 8% | Fresh milk ~S$2.85/L; the reason the dairy lock exists |
| Sweetener | S$0.05 | 1% | At the average 70% sugar level |
| Toppings (pearls) | S$0.13 | 3% | Only the Brown Sugar Pearl Milk uses them today |
| Fruit & coffee | S$0.36 | 8% | Mango purée and espresso are the dearest lines |
| Ice & water | S$0.02 | <1% | From the ice maker |
| Packaging (cup, film, straw) | S$0.11 | 2% | 500 mL PP cup ~S$0.06 |
| Waste (4% of ingredients) | S$0.04 | 1% | Expired milk, end-of-day discards |

What this says:

- **Tea-only drinks are the margin makers.** Iced Oolong Tea and Classic Milk Tea cost 12% to 13% of
  price. Fruit, coffee and pearl drinks cost 26% to 37%.
- **Milk is the line to watch.** It is the largest single cost in three of the eight drinks, and fresh
  milk has the shortest shelf life, so waste shows up here first. The UHT fallback (hardware spec,
  decision 4) cuts waste but changes taste.
- **The demo recipes have no sweetener line** except brown sugar. The model adds 20 to 25 mL of syrup
  for sweetened teas. The seed recipes in `seed_demo.py` should get the same line before launch, or
  stock and Nutri-Grade will under-count sugar.

![Where an average cup's money goes](charts/4-cup-waterfall.png)

After ingredients, packaging, waste and the payment fee, **S$3.05 (69%) of each cup is left** to pay
rent and running costs.

## 4. Payment fees: the card friction

Card fees have a fixed S$0.50 part on every charge, and a bubble tea is a small payment. On one
S$4.43 cup a card payment through Stripe costs **S$0.65, 14.7% of the price**. PayNow through Stripe
costs S$0.06 (1.3%), and PayNow by static QR straight to the bank costs nothing.

![Fee as a share of the payment, by method](charts/2-payment-fee-vs-ticket.png)

| Method | Fee on one average payment (1.3 cups, S$5.76) | Share | Left per cup |
| --- | --- | --- | --- |
| PayNow, static QR to bank | S$0.00 | 0.0% | S$3.28 |
| PayNow via Stripe | S$0.07 | 1.3% | S$3.23 |
| PayNow via HitPay (in person) | S$0.10 | 1.7% | S$3.21 |
| GrabPay via HitPay (in person) | S$0.13 | 2.2% | S$3.19 |
| GrabPay via Stripe | S$0.19 | 3.3% | S$3.14 |
| Card via HitPay terminal | S$0.64 | 11.2% | S$2.79 |
| Card via Stripe | S$0.70 | 12.1% | S$2.75 |

Rates: [Stripe Singapore pricing](https://stripe.com/en-gb-sg/pricing) (domestic card 3.4% + S$0.50,
PayNow 1.3%, GrabPay 3.3%) and [HitPay Singapore pricing](https://www.hitpayapp.com/sg/pricing)
(in person: card 2.5% + S$0.50, PayNow 0.4% min S$0.10, GrabPay 2.2%), both checked December 2026.

![Margin per cup by payment method](charts/3-margin-by-payment-method.png)

In the base mix (55% PayNow, 35% card, 10% GrabPay, all through Stripe), **cards are 35% of payments
but 80% of all fees**: about S$670 of the S$840 a month in fees at 120 cups a day. Fees average 5.3%
of sales.

What to do about it, without discounts:

1. **Show PayNow first** on the pay screen, cards as the second choice. The kiosk already shows a
   PayNow SGQR on screen.
2. **Take PayNow by static company SGQR where possible.** It costs nothing, but each payment must be
   matched to its order without staff, through a bank API or bank alert emails (parked options from the
   payments thread). Until then, PayNow through a gateway at 0.4% to 1.3% is close to free anyway.
3. **More cups per payment lowers the card fee share,** because the S$0.50 is per charge. The kiosk's
   drink quantities already let a customer buy for a group in one payment.
4. **Ask an acquirer for an unattended terminal quote** (hardware spec, decision 5). Bank acquirers
   often price cards as a percentage with no fixed part, which matters more here than any other
   choice. NETS and card rates were not available online.

The difference between "PayNow first" and "everyone pays by card" is about S$1,550 a month at 120 cups
a day (S$6,411 vs S$4,859 cash profit).

## 5. Start-up and running costs

![Start-up costs](charts/6-startup-costs.png)

Start-up costs come to **S$111,800**, of which the drink machine is S$70,000 (an estimate: robotic
boba kiosks are quoted at up to US$50,000 before shipping, import GST and installation; plan for
S$45,000 to S$95,000 until a supplier quotes). For comparison, a staffed tea shop at Parkway Parade
reported about S$209,000 before its first cup, with S$40,000 to S$50,000 a month to run
([Malay Mail, Oct 2026](https://www.malaymail.com/news/life/2026/10/05/opening-a-milk-tea-shop-in-singapore-can-rack-up-to-s209000-even-before-the-first-cup-is-poured/237715)).

![Monthly fixed costs](charts/7-monthly-fixed-costs.png)

Fixed costs come to **S$5,040 a month**. Rent is 60% of it. The restock labour line (S$630) is a
part-timer at S$14 an hour for 1.5 hours a day; if the owner restocks, it is their time instead.
Electricity uses the SP Group regulated tariff, about 28.6 cents per kWh before GST for Q4 2026,
after a 17% rise in Q3 and a 10% cut in Q4.

Depreciation of the equipment over 5 years adds about S$1,680 a month (not cash).

## 6. Break-even and scenarios

![Profit by cups per day](charts/5-breakeven.png)

| | Low | Base | High |
| --- | --- | --- | --- |
| Cups per day | 60 | 120 | 200 |
| Revenue a month | S$7,969 | S$15,938 | S$26,563 |
| Payment fees a month | S$420 | S$841 | S$1,401 |
| Cash profit a month | S$452 | S$5,945 | S$13,268 |
| Profit after depreciation | −S$1,228 | S$4,265 | S$11,588 |
| Payback of S$111,800 | over 20 years | 19 months | 8 months |

- **Break-even is about 55 cups a day** for cash, or **73 cups a day** with depreciation (base
  payment mix). That is 2 to 3 cups an hour over a 12-hour day.
- **Rent moves break-even most.** Each S$1,500 of rent adds about 16 cups a day. The machine price
  matters less: S$25,000 more on the machine adds about 5 cups a day.

| Break-even cups/day (incl. depreciation) | Machine S$45k | S$70k | S$95k |
| --- | --- | --- | --- |
| Rent S$1,500 | 52 | 57 | 62 |
| Rent S$3,000 | 69 | 73 | 78 |
| Rent S$4,500 | 85 | 90 | 94 |
| Rent S$6,000 | 102 | 106 | 111 |

![Payback](charts/8-payback.png)

## 7. Risks and how the software already covers them

| Risk | Effect | What covers it |
| --- | --- | --- |
| Too few cups at the chosen site | Below 55 cups a day loses cash | Pick the site on footfall; the dashboard's busiest hours and drink mix show early whether it works |
| Machine fault with nobody there | Lost sales, unhappy customers | Machine check-ins close the shop after 3 minutes of silence; failed drinks are refunded automatically; staff alerts by email |
| Milk spoils or fridge warms | Food safety, SFA licence | Dairy lock takes milk drinks off sale until staff clear it |
| Card fee share grows | Up to 14.7% of a cup | PayNow first; acquirer quote; more cups per payment |
| Machine costs more than planned | Longer payback | Each S$25,000 adds ~5 cups a day to break-even; get 2 to 3 quotes (buy vs build, decision 1) |
| Ingredient prices rise | Lower margin | Ingredients are 25% of price, so a 20% rise costs ~5 points of margin; prices are editable in the admin |
| Electricity tariff swings | S$50 to S$100 a month | Small next to rent |

## 8. What to verify before spending money

1. Two or three quotes for the drink machine, with its power draw (sets electricity and decision 1).
2. A rent quote for the actual site, and whether the landlord wants a share of sales.
3. An acquirer quote for an unattended card, NETS and SGQR terminal, especially the fixed fee per card charge.
4. Supplier price lists for milk, tea leaf, pearls, purées and cups at real volumes (the "est." lines).
5. SFA licence type and fee for an unstaffed food kiosk, and insurance.
6. GST: the model assumes the business stays under S$1M a year and is not GST-registered. The base case
   is about S$190,000 a year.

## 9. Follow-ups in the software

- Add a cost per unit to ingredients (`Ingredient` has a "cost/supplier in the future" note in
  `kiosk_backend/operation/models.py`), so the admin dashboard can show real margin per drink and per day
  instead of this plan's estimates.
- Add a sweetener line to the demo recipes (section 3).
- Record the payment fee on each `PaymentAttempt`, so the daily check can report fees by method.

## Sources

- Stripe Singapore pricing: https://stripe.com/en-gb-sg/pricing
- HitPay Singapore pricing: https://www.hitpayapp.com/sg/pricing
- FairPrice, Meiji fresh milk 2 L: https://www.fairprice.com.sg/product/bcrs-meiji-fresh-milk-regular-2l-13293676
- Packman, 90 mm PP cup 16 oz x 1,000: https://www.packman.sg/products/90mm-pp-cup-16oz-1-000pcs
- SP Group tariff revision Q3 2026: https://www.spgroup.com.sg/about-us/media-resources/news-and-media-releases/Electricity-Tariff-Revision-for-the-Period-1-July-to-30-September-2026
- Q4 2026 tariff cut: https://www.thestar.com.my/aseanplus/aseanplus-news/2026/09/30/electricity-tariff-for-singapore-households-to-fall-by-104-in-fourth-quarter-of-2026
- Vending Times, robotic boba kiosk cost: https://www.vendingtimes.com/articles/robotic-boba-tea-kiosk-looks-to-get-the-jump-on-a-bubbling-hot-product/
- Malay Mail, cost of a staffed tea shop: https://www.malaymail.com/news/life/2026/10/05/opening-a-milk-tea-shop-in-singapore-can-rack-up-to-s209000-even-before-the-first-cup-is-poured/237715
- Seth Lui, mall rental rates (2013, used only as a range): https://sethlui.com/rental-rates-shopping-mall/
- Taipec, cost of one cup of bubble tea (UK, cross-check): https://taipec.com/the-cost-of-1-cup-of-bubble-tea
