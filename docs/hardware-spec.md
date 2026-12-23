# Autonomous tea shop hardware spec

Draft, 6 Nov 2026, rail machine added 22 Dec 2026. The editable version lives in Claude Docs: https://claude.ai/artifact/NEbT8XGmGy2NpswZawoaZ6 (this file is a snapshot).

## Summary

One unstaffed unit makes a 360 mL (small) or 500 mL (large) bubble tea in about 60 to 90 seconds, takes cashless payment, and hands the sealed cup to the customer after a QR scan or 6-digit PIN. Staff visit once or twice a day to restock, clean and empty waste.

Every requirement is tied to what the software already does: the Django backend, the kiosk touch UI, the phone app, and the edge service still to be written (issue #40).

The shop runs as five parts:

1. **Ordering station**: touchscreen, kiosk computer, QR scanner, payment terminal.
2. **Drink machine**: cup drop, tea brewing, liquid dosing, ice, sealing, delivery to pickup.
3. **Cold storage**: chiller with temperature probes that lock dairy drinks above 4 °C.
4. **Edge controller**: one computer running the edge service that drives the machine and talks to the backend.
5. **Site services**: power, water in and out, network, CCTV.

Prices, models and regulator details are from memory and approximate. Check each one with the supplier or agency before ordering.

## Linear rail machine

The direction since 22 Dec 2026 is a tea shop with no solid toppings. One cup rides a weighing carrier along a straight rail, and the machine brews and flushes its own tea. The [3D model](https://claude.ai/artifact/8snKj6KtseatZkCAzRvf73) is to scale: 2.2 m wide, 0.75 m deep, 2.05 m tall. It is a concept, not a drawing to build from: sizes of bought parts are typical ones, and an engineer has to check it.

### Stations along the rail

| Position from left end | Station | What happens | Estimated time |
| --- | --- | --- | --- |
| 160 mm | Cups | One cup drops onto the carrier, and the scale is zeroed | 2 s |
| 500 mm | Ice | Ice falls straight from a maker above the rail, by weight | 5 s |
| 700 mm | Syrup | Metered by pump turns, checked by weight | 4 s |
| 900 mm | Tea | Poured from cold tanks, by weight | 8 s |
| 1,120 mm | Milk | Poured by weight, from the fridge directly below | 5 s |
| 1,340 mm | Sealer | A split ring closes under the cup rim and film is pressed on | 6 s |
| 1,595 to 1,855 mm | Pickup | A pusher slides the cup into one of three lockers, two cups deep | 3 s |
| 1,985 mm | Reject | Failed or uncollected cups drop into a bin | 3 s |

One milk tea takes about 45 to 50 s with the carrier's moves, or about 65 to 70 s with the proposed mixer, against the 90 s limit. Calculated from assumed pump speeds, not measured.

### Rules the machine has to follow

- **Pour fast, then slow.** At 40 mL/s, 4 to 8 g of tea is still in the air when the pump stops; at 8 mL/s, 1 to 2 g. The last 15 mL pours slowly.
- **Move gently.** At 1 m/s² a drink sloshes about 9 mm; a full large cup with ice has about 18 mm to spare. At 2 m/s² it could spill.
- **Keep the sealing force off the scale.** The ring lifts the cup clear of the tray before the press comes down.
- **Chill the tea before it reaches the ice.** 250 mL at 85 °C would melt all 150 g of ice, so the brewer chills each batch to 5 °C before it reaches a cold tank.
- **Mix the drink.** Test by hand first whether pouring alone mixes the drink; if it does, no mixer is needed. If not, the proposed mixer lifts the sealed cup behind the lockers, just after the sealer, and turns it end over end 8 times at about 40 turns a minute, so nothing touches the drink. It adds about 19 s and no length. Calculated, not tested; the seal must hold upside down, and it still needs a drip tray, a leak check by weight, and a guard with a door switch. Not for hot drinks. Comparison and hand test: [mixer options](https://claude.ai/artifact/D6ocpC2rhhfdyCg2tGFbdD).

### Tea

One brewer makes all three teas in batches of 1.5 to 4 L, in its own cabinet beside the rail machine ([build guide](https://claude.ai/artifact/KsVxLx5HnjKHK5VRrArmhr), [3D model](https://claude.ai/artifact/WXZ5MPsHmhFKd1ajj6Sstj)). It weighs the leaf, steeps, drains, turns the pot over a bin, flushes the filter, then chills the tea with tap water and an ice bank. A 4 L batch takes about 18 minutes by calculation. Each tea has two 4.5 L cold tanks, one serving and one filling. Old tea goes to the drain on a timer, then the tank is rinsed. CDC advice for iced tea: brew at 195 °F (about 90 °C) for 3 to 5 minutes, keep no longer than 8 hours, clean the brewer daily ([Food Safety News](https://www.foodsafetynews.com/2010/06/did-you-know-iced-tea-safety)). We now plan for that 8-hour limit, with the tea at 5 °C or below, instead of our earlier 4 hours. In a simulation of 75 cups a day with a guessed customer pattern, that takes about 12 batches and pours away about 15 L. Tipping the leaf out is designed but not tested, so it is the first thing to prototype.

### Separate milk and tea compartments

| | Milk compartment | Tea compartment |
| --- | --- | --- |
| Holds | Fresh milk | Six 4.5 L tea tanks |
| Opened by staff | Daily, to swap packs | Not for restocking |
| Cooling | Its own fridge below the deck | Insulated box above the tea nozzle, cooled by ice water from the brewer cabinet |
| Restock | One pull-out tray, two milk packs so sales continue during a swap | Filled by the brewer |
| Cleaning | Milk line in its own loop, about 21 min | Pot, coils, tanks and nozzle in one loop, about 34 min |
| Hot water | 8 L heater in the rail machine | 10 L boiler in the brewer |

- **One supply, separate loops.** Both loops run in the same 3 to 4 AM hour and share the detergent and sanitiser stock. Chemicals drop into each loop through an air gap, and used detergent is never shared, so milk and tea can't mix.
- **There is room for a second milk later.** The shop launches without oat milk. Half the tray, a pump position, a capped second nozzle and space for a second wash pot stay free.
- **The tea compartment needs its own temperature probe**, and tea sales should stop above 5 °C. The dairy lock covers only the milk compartment. The backend doesn't have the second reading yet.
- **Tea is chilled through a jacket, not a coil inside the ice.** The ice water drains back before the hot wash, which would otherwise melt about 8 kg of ice in 5 min.
- Times, water and heat are calculated, not tested.

### Cleaning the milk line in place

Clean-in-place can manage the milk line, if the machine is designed around it.

| Need | Figure |
| --- | --- |
| Speed of the cleaning liquid | 1.5 to 3 m/s in dairy pipes ([Tetra Pak](https://dairyprocessinghandbook.tetrapak.com/chapter/cleaning-dairy-equipment)): about 2.5 L/min in a 6 mm line, 4.5 L/min in 8 mm |
| Dairy cycle for cold pipes | Warm rinse 3 min, alkaline detergent at 75 °C 10 min, rinse 3 min, sanitise 5 min (same source) |
| Water per clean | About 20 to 30 L for one 6 mm line |
| Time | About 25 to 30 min with no milk drinks, once a day at the quietest hour |

- **The pump is the catch.** A normal peristaltic pump pinches its tube shut and blocks the cleaning flow. Use a head that lifts off the tube, or a bypass.
- **The dock closes the loop**, sliding under the nozzles so their tips are washed too.
- **Milk stays shut off by valves.** The loop starts at the milk container's connector, and a final rinse check has to pass before milk flows again.
- **People still** swap milk, wipe the outside of the nozzles, refill detergent and replace tubes.
- **Water and a drain are needed.** The whole nightly clean uses about 54 L (tea 33 L, milk 21 L), more than the 40 L waste tank holds. The site needs mains water and a floor drain.

### What SFA asks of vending machines

SFA's [requirements](https://www.sfa.gov.sg/docs/default-source/default-document-library/vending-machine-licensing-requirments.pdf): chilled food below 5 °C, automatic shut-down when storage conditions drift or power fails, a thermometer visible from outside, self-closing dispensing covers, 30 days of records per machine. The [proposal guide](https://www.sfa.gov.sg/docs/default-source/default-document-library/general-guide-for-vending-machine-business-proposal.pdf) asks for a machine layout, a step-by-step flow and how nozzles and tubing are cleaned. Which licence fits is still to be confirmed.

### Effect on the menu and break-even

Without purée, lemon and oat milk, it can make two of the eight demo menu drinks: Classic Milk Tea and Iced Oolong Tea. The business plan model breaks even at about 71 cups a day with those two, against 73 for the full menu. That assumes they keep their relative shares and that customers don't leave because the menu is short. The two are 28% of the full menu's assumed sales, so the menu needs new drinks. Black, green and oolong tea, each plain or with milk, would give six without new hardware.

### Still open

- One cup size or two: one means one cup stack and no sealer height change.
- Three lockers or six: the software is set up for six; each extra adds 130 mm of width.
- Cups load at about 2 m, which needs a step or a lower layout. Tea leaf now loads at about 1.4 m in the brewer cabinet.
- One rail jam stops the shop, so the carrier and motor should swap out in minutes.

### First prototype

One milk line with its pump, weighing carrier and cleaning loop. Pour 20 doses of 30, 80 and 250 mL, aiming for ±3% or 2 g. Run milk for a week with a daily clean, then have a lab test swabs of the nozzle and pump tube.

## Subsystems to build and prototype

The shop splits into 12 subsystems (S8, toppings, was dropped), each buildable and testable on its own bench before joining. The Claude Doc has a diagram of how they connect: the cup goes S6 cup drop → S7 ice → S3 liquids → S9 sealer → S10 pickup; S4 cold storage and S5 tea brewer feed S3; S1 edge controller drives everything; S2 ordering station, S13 payments and the backend sit above it; S11 stock sensors and S12 cleaning run alongside.

| Order | Subsystem | What the prototype proves | Bench build | Done when |
| --- | --- | --- | --- | --- |
| 1 | S1 Edge controller + simulator | Software can drive a machine and report statuses | Pi or laptop running the edge service against fake modules | A test order goes PAID → PREPARING → READY with no hardware |
| 2 | S3 Liquid dosing, one channel | Accurate dose, smooth release, empty pipe | Chamber or pump in a cooler, air pump + regulator, check valve, 1–2 m tubing, scale | 20 doses of 30–300 mL within ±3%, no spurt, no drip, line empty |
| 3 | S4 Cold storage + dairy lock | Probes read reliably, lock works | Small fridge, 2–3 probes, microcontroller → S1 | Milk passing 4 °C locks dairy drinks within one reading |
| 4 | S3 Liquid dosing, 4–8 channels | Several liquids, no cross-contamination | Manifold or nozzle cluster | A backend recipe (tea + milk + syrup) dispensed correctly |
| 5 | S6 Cup drop and transfer | One cup at a time, always in place | Cup stack, release, rail or turntable, cup sensor | 100 cups per size with no jams |
| 6 | S7 Ice | Ice by weight at five levels | Insulated hopper, auger, load cell | 0–150 g within ±10 g |
| 8 | S9 Sealer | Leak-free seal at line speed | Off-the-shelf sealer triggered by S1 | Shake test passes; film-out and jam reported |
| 9 | S10 Pickup | Only the right customer gets the cup | Motorised flap, cup sensor, scanner, Collect screen | Valid code opens the right slot, wrong code doesn't, cup-taken sensed |
| 10 | S5 Tea brewer | Consistent, chilled, time-limited tea | Boiler, tilting pot, tap water coil, ice bank | Same strength over 5 batches; old batches discarded |
| 11 | S11 Stock sensors | Measured levels match backend count | Load cells under 2–3 containers | Drift over a day stays within margin |
| 12 | S12 Cleaning, water, waste | Automatic line rinse | Pump through dosing lines, waste tank + level sensor | Rinse after dairy runs and is logged |
| 13 | S2 Ordering + S13 Payments | Customer-facing hardware | Touchscreen, kiosk PC, scanner; terminal later | Full order from screen with scanned pickup |

Steps 1 to 3 can run in parallel. Joining S3, S4 and S6–S10 on one frame is the first full-drink milestone.

## Running without staff

With nobody on site, the machine makes drinks, notices its own faults, recovers from what it can, and protects food safety without waiting for a person. Staff restock, clean surfaces and fix what the machine can't.

### Three control layers

| Layer | Runs on | Decides | If the layer above is unreachable |
| --- | --- | --- | --- |
| Backend (Django) | Cloud | Menu, prices, orders, payments, stock, dairy lock, refunds, alerts, daily checks | n/a |
| Edge service (Python) | Edge PC | Next order, recipe in mL, retries, local food-safety lock, local log | Finishes paid orders, stops new ones, keeps logging, syncs later |
| Machine controller (PLC/MCU) | In the machine | Motor timing, valves, pumps, interlocks | Finishes or aborts the current step safely and waits |

Safety rules live in the lowest layer that can enforce them.

### One drink from order to pickup

PAID → edge claims order (checks stock and modules) → PREPARING → make the drink → drink OK? yes → READY (cup in slot) → customer scans QR/PIN → COLLECTED. If READY sits too long, the cup goes to waste (#60). If the drink isn't OK: retry once with a new cup; if it fails again → FAILED → refund and alert staff. (Diagram in the Claude Doc.)

### Faults and self-recovery

Retry once if safe; hide the affected drinks if one ingredient or module is the problem; stop the whole shop only for food safety or physical danger.

| Fault | Machine does on its own | Order outcome | Alert staff? |
| --- | --- | --- | --- |
| Ingredient runs out mid-drink | Discards cup, hides drinks using it | FAILED, refund | Yes |
| Ingredient low | Hides drinks it can't finish | None | Yes, before it runs out |
| Cup jam / double cup | Retries once | Retry, then FAILED | If retry fails |
| Dose off by more than 5% | Discards, re-primes, retries once | Retry, then FAILED | If twice in an hour |
| Seal failure | Discards, retries once | Retry, then FAILED | If film out or jams again |
| Chiller above 4 °C or probe silent 5 min | Stops dairy drinks only | Dairy orders FAILED | Yes, urgent |
| Tea batch past holding time | Discards, re-brews, hides tea drinks meanwhile | None | No |
| Pickup not collected | Cup to waste (#60) | Marked uncollected | No |
| Network down | Finishes paid orders, shows "temporarily closed" | None | After 5 min |
| Edge PC crash | Watchdog reboot, controller holds safe | Current order FAILED | If twice in an hour |
| Door, e-stop, tamper | Motors cut, closed until staff reset | Current order FAILED | Yes, urgent |
| Waste full / water out | Stops making drinks | None | Yes |

### Daily routine (times relative, opening hours not decided)

1. Start-up self-test about 45 min before opening; failing modules hide their drinks and alert staff.
2. Brew first tea batches and fill ice 30 min before opening.
3. Open when the backend sees a healthy heartbeat.
4. During the day: re-brew on time limit or low level, rinse dosing lines after dairy when idle, send temperatures, compare stock to the backend count.
5. Close: stop new orders, waste uncollected cups after the limit.
6. Shutdown: discard and log leftover tea and opened perishables, full clean-in-place.
7. Night: chiller keeps logging; backend daily check emails tomorrow's restock list.

Staff visit once a day after the night report.

### Backend work needed for autonomy

| # | Piece | What it does | Today |
| --- | --- | --- | --- |
| 1 | Machine work queue | Edge gets next paid order + recipe in mL; one claim per order | Missing (#40 edge side) |
| 2 | Heartbeat and health | Per-module state every minute; shop closes when heartbeats stop | `last_heartbeat` field only |
| 3 | Temperature readings API | Stores readings, triggers existing dairy lock | Lock built; API missing (#30, #42) |
| 4 | Live availability | Hide drinks when the machine says a module/ingredient is out | Stock count only |
| 5 | Alerts | Email + push/chat, urgent vs routine, de-duplicated | Daily email only |
| 6 | Automatic refunds | Refund FAILED orders through the provider without staff | Staff click refund |
| 7 | Waste and cleaning log | Discards and CIP runs for SFA records | Fields exist; no API |
| 8 | Machine simulator | Fake machine on the real APIs with fault injection | Simple pickup simulator |
| 9 | Remote operations | Close shop, hide drink, start rinse, reboot from the dashboard | Missing |

Build 1, 2, 3 and 8 first.

## Open decisions

| # | Decision | Options | Suggestion |
| --- | --- | --- | --- |
| 1 | Buy or build the drink machine | Buy a commercial automated tea machine and integrate it; build from parts; hybrid | Buy a commercial dosing/sealing core with an open control interface, build the edge service around it |
| 2 | Site type | Indoor kiosk in a mall or MRT; standalone vending unit; small shopfront | Indoor kiosk |
| 3 | Pearls | Cook fresh on site; ready-to-use packaged pearls | Current aim (22 Dec 2026): no solid toppings, so no pearls |
| 4 | Fresh milk or UHT/creamer | Fresh dairy (needs the 4 °C lock); UHT or non-dairy creamer | Support fresh milk, keep a UHT fallback |
| 5 | Payment terminal | Acquirer terminal (NETS, card, PayNow, GrabPay); screen QR only | One unattended acquirer terminal plus on-screen SGQR; can wait |
| 6 | Pickup design | Single window; carousel or lockers | Lockers in a row along the end of the rail; the rail model has three, two cups deep, plus a reject bay |
| 7 | When a phone pre-order starts | As soon as paid; when the customer scans | Start on scan |
| 8 | Network backup | Fibre/Wi-Fi only; plus 4G/5G router | Add 4G failover |
| 9 | Shop name and branding | Still "Tea House" placeholder | Needed for cabinet wrap and licences |

## Ordering station

| Part | Requirement | Why the software needs it |
| --- | --- | --- |
| Touchscreen | 21.5" to 27", portrait, 1080 × 1920+, projected capacitive, 10-point, 350+ nits, anti-glare tempered glass (IK07+) | UI is laid out for a portrait kiosk |
| Kiosk computer | Fanless x86/ARM, 8 GB RAM, 128 GB SSD, Linux, Chromium kiosk mode, watchdog | Runs the React kiosk UI |
| QR scanner | 2D imager reading QR from phone screens, USB HID keyboard-wedge | Collect screen and Drink designer already accept keyboard-wedge scans |
| Payment terminal | Unattended card and QR terminal (see Payments) | Checkout uses one provider class per method |
| Speaker | Prompts and "drink ready" chime | Optional, accessibility |
| Enclosure | Lockable, ventilated, touch area about 0.9 to 1.2 m from floor | Accessibility, tamper resistance |

The 1-minute idle timeout is in software, so no presence sensor is needed.

## Drink machine

Makes any recipe the backend sends, one cup at a time, in 90 s or less, and reports each order as PREPARING, READY or FAILED. A drink is a list of ingredients in mL, worked out from size (360 or 500 mL liquid), sugar level and ice level (0/25/50/75/100%).

Stations in order: cup drop → ice → liquids → sealing → handoff to pickup.

| Module | Requirement |
| --- | --- |
| Cup dispenser | 2 sizes (about 500 and 700 mL PP cups, 90/95 mm rim), 150+ cups per size, cup-present sensor, jam detection |
| Tea brewing | Hot water 85 to 98 °C, 2 to 4 tea bases, batch brew to chilled holding tanks, holding time limit (8 h) with auto discard |
| Liquid dosing | 8 to 16 channels, peristaltic or gear pumps with flow meters, ±3% or 2 mL, handles viscosity ratings 1 to 4 |
| Sweetener | Dedicated syrup channel, 30 mL (small) / 40 mL (large) at 100% sugar, linear to 0% |
| Ice | Ice maker 80 to 150 kg/day, dispense by weight |
| Sealer | Auto film sealer, film-out and jam sensors, 3 to 5 s per cup |
| Cleaning | Clean-in-place cycle, logged (backend field `last_cip_cleaned_at`) |
| Waste | Drip tray, drain or waste tank with level sensor |

Every fault must stop that order and report FAILED with a reason; staff retry or refund from the admin.

## Cold storage and the dairy lock

The backend already locks the kiosk (`sfa_locked`) when a reading falls outside an ingredient's safe range.

- **Chiller**: built-in commercial fridge holding 1 to 4 °C; chilled dosing lines run from inside it.
- **Probes**: one food-grade probe per chilled container or zone, ±0.5 °C, digital (e.g. DS18B20 or PT100), in a liquid buffer next to the milk.
- **Reading rate**: at least once a minute locally, to the backend at least every 5 minutes, immediately when out of range.
- **Door sensor** on the chiller.
- **Failsafe**: no probe reading for 5 minutes = out of range; stop dairy drinks locally even without network.
- **Unlock**: staff only, from the admin.

Software gap: no API yet for the machine to send readings (issues #30, #42).

## Ingredient stock sensing

Sensors cross-check the backend's order-based stock count and warn before something runs dry.

| What | Sensor | Target |
| --- | --- | --- |
| Liquid containers | Load cell under each container | ±20 g |
| Cups | Stack sensor per size | warn at 20 cups |
| Sealing film | Roll-end sensor | warn at about 50 seals |
| Ice bin | Level sensor | low-ice warning |
| Water tank (if no mains) | Level sensor | low-water lock |
| Waste tank | Level sensor | full-tank lock |

## Payments

Payments are on hold in software; this fixes what to ask acquirers for.

- Unattended terminal: contactless card, NETS, SGQR (PayNow, GrabPay, wallets), PCI PTS unattended, with an API/SDK.
- Server-to-server webhooks (backend route `/checkout/webhooks/<method>/` exists).
- On-screen PayNow SGQR already works without a terminal.
- Refunds by API.
- No cash.

## Pickup

Customer scans the order QR or types the 6-digit PIN; backend marks COLLECTED; machine opens the right slot.

- Motorised window that opens only for the matching order, cup-taken sensor, pinch protection.
- 4 to 6 holding slots with cup-present sensors and lights.
- Scanner at the window.
- Uncollected cups moved to waste after a set time (issue #60).

## Edge controller, network and power

| Part | Requirement |
| --- | --- |
| Edge computer | Industrial fanless PC, 8 GB RAM, 64 GB+ SSD, Linux, hardware watchdog, 2+ Ethernet, 4+ USB |
| Machine control | PLC or microcontrollers over Modbus/CAN/serial; e-stop cuts motor power directly |
| Kiosk key | Sent as `Authorization: Kiosk <key>`, stored in a protected file |
| Clock | NTP sync |
| Network | Ethernet/Wi-Fi primary, 4G/5G failover, 10+ Mbit/s, outbound HTTPS only |
| Remote access | VPN or outbound-only management |
| Power | Separate 230 V circuits for cold, heat and electronics; estimate 4 to 8 kW peak |
| UPS | 10+ minutes for computers and network |
| Water | Mains with filter and regulator, or tank with level sensor |
| Security | Locked panels with door switches, CCTV, tamper alerts |

Offline: finish PAID orders, keep logging temperatures, send on reconnect; no new orders.

## Singapore rules to plan for (unverified, confirm with agencies)

| Area | Agency | Hardware impact |
| --- | --- | --- |
| Food licence | SFA | Food shop or vending machine licence; food-contact materials, cleaning access, temperature control |
| Food hygiene staff | SFA | Food Safety course for staff; possibly a Food Hygiene Officer |
| Nutri-Grade | HPB / MOH | C and D drinks show the mark at point of sale (kiosk already does this); D can't be advertised |
| Electrical work | EMA | Licensed electrical worker; RCD on wet circuits |
| Electrical products | Enterprise Singapore | Safety Mark for some appliances; IEC 60335 report for commercial units |
| Water fittings | PUB | Licensed plumber, approved fittings, backflow prevention |
| Fire safety | SCDF / landlord | Meet the building's fire safety plan |
| Payments | MAS | Use a licensed acquirer |
| CCTV and data | PDPC | CCTV notices, retention limits |

## What the machine must report to the backend

| Message | When | Backend today |
| --- | --- | --- |
| Order progress PREPARING / READY / FAILED + reason | Start, cup ready, fault | Built: `POST /ordering/orders/<id>/progress/` |
| Temperature per chilled ingredient | 1 to 5 min, at once when out of range | Model and lock built; API missing (#30, #42) |
| Heartbeat + machine status | Every minute | `last_heartbeat` field; API missing |
| Sensor stock levels | Every few minutes, after refills | Not built |
| Clean-in-place done | After each cycle | `last_cip_cleaned_at` field; API missing |
| Pickup slot opened, cup taken | After valid QR/PIN | Backend marks COLLECTED; machine confirm not built |
| Fault and tamper alerts | When they happen | Not built |

The machine also needs to fetch the next order's recipe; that queue is part of the edge service (#40).

## Next steps

- [ ] Answer the open decisions, starting with 1 and 2
- [ ] Ask SFA which licence fits the site
- [ ] Quotes from 2 or 3 automated tea machine makers with a control API
- [ ] Ask 2 acquirers for an unattended SGQR/card/NETS terminal with webhook and refund APIs
- [ ] Build temperature, heartbeat and CIP APIs (#30, #42)
- [ ] Start the edge service against a simulated machine (#40)
