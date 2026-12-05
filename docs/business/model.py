#!/usr/bin/env python3
"""Business plan model: unit economics, payment fees, break-even, payback.

    python docs/business/model.py

Reads docs/business/assumptions.toml (the only place numbers live), writes
docs/business/numbers.md (tables) and docs/business/charts/*.png. Needs Python 3.11+
and matplotlib (`pip install matplotlib`). Never edit numbers.md by hand.
"""
from pathlib import Path

import matplotlib
import tomllib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter

HERE = Path(__file__).resolve().parent
A = tomllib.loads((HERE / "assumptions.toml").read_text(encoding="utf-8"))
G = A["general"]
CHARTS = HERE / "charts"

# Reference palette (dataviz skill, light mode), used in fixed slot order.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, TEXT2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
GOOD, CRITICAL = "#008a17", "#ec4647"
GROUPS = ["Tea base", "Milk", "Sweetener", "Toppings", "Fruit & coffee", "Ice & water", "Packaging"]
GROUP_COLOR = dict(zip(GROUPS, SERIES))

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT2, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlecolor": TEXT, "axes.titlelocation": "left",
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "legend.frameon": False,
    "grid.color": GRID, "grid.linewidth": 0.8, "text.parse_math": False,
})
def _money(v, _=None):
    sign = "−" if v < 0 else ""
    return f"{sign}S${abs(v):,.0f}" if abs(v) >= 100 else f"{sign}S${abs(v):.2f}"


money = FuncFormatter(_money)


# ------------------------------------------------------------------ unit economics
def drink_cost(drink, large=False):
    """Cost of one cup by group, at the average sugar level."""
    factor = G["large_ingredient_factor"] if large else 1.0
    by_group = {g: 0.0 for g in GROUPS}
    for name, amount in drink["recipe"].items():
        ing = A["ingredients"][name]
        qty = amount * factor * (G["sugar_level_avg"] if name in drink["sugar"] else 1.0)
        by_group[ing["group"]] += qty * ing["cost"]
    by_group["Packaging"] = A["packaging"]["large" if large else "small"]
    return by_group


def fee(method, amount):
    p = A["payments"][method]
    return max(amount * p["pct"] + p["fixed"], p["min"])


def mix_fee_per_cup(mix_name, cup_price):
    ticket = cup_price * G["items_per_payment"]
    mix = A["mixes"][mix_name]
    return sum(share * fee(m, ticket) for m, share in mix.items()) / G["items_per_payment"]


rows = []  # one per drink and size
for d in A["drinks"]:
    for large in (False, True):
        cost = drink_cost(d, large)
        price = d["large" if large else "small"]
        weight = d["weight"] * (G["large_share"] if large else 1 - G["large_share"])
        rows.append({"name": d["name"], "size": "L" if large else "S", "price": price, "cost": cost,
                     "ingredients": sum(v for k, v in cost.items() if k != "Packaging"),
                     "packaging": cost["Packaging"], "weight": weight})

avg_price = sum(r["price"] * r["weight"] for r in rows)
avg_ingredients = sum(r["ingredients"] * r["weight"] for r in rows)
avg_packaging = sum(r["packaging"] * r["weight"] for r in rows)
avg_waste = avg_ingredients * G["waste_rate"]
avg_groups = {g: sum(r["cost"][g] * r["weight"] for r in rows) for g in GROUPS}


def contribution(mix_name, price=None):
    price = avg_price if price is None else price
    return price - avg_ingredients - avg_packaging - avg_waste - mix_fee_per_cup(mix_name, price)


fixed_items = dict(A["opex"].items())
fixed_month = sum(v["cost"] for v in fixed_items.values())
capex_total = sum(v["cost"] for v in A["capex"].values())
# deposits and opening stock come back or get used up, so they are not depreciated
NOT_DEPRECIATED = ("Rental deposit (3 months)", "Opening stock + packaging")
depreciable = sum(v["cost"] for n, v in A["capex"].items() if n not in NOT_DEPRECIATED)
depreciation_month = depreciable / A["depreciation"]["years"] / 12


def monthly(cups_per_day, mix_name, rent=None):
    fixed = fixed_month - fixed_items["Rent (indoor kiosk spot)"]["cost"] + (
        rent if rent is not None else fixed_items["Rent (indoor kiosk spot)"]["cost"])
    cups = cups_per_day * G["days_per_month"]
    revenue = cups * avg_price
    contrib = cups * contribution(mix_name)
    fees = cups * mix_fee_per_cup(mix_name, avg_price)
    cash = contrib - fixed
    return {"cups": cups, "revenue": revenue, "fees": fees, "contribution": contrib, "fixed": fixed,
            "cash_profit": cash, "profit_after_depr": cash - depreciation_month}


def breakeven_cups_per_day(mix_name, include_depr=False):
    fixed = fixed_month + (depreciation_month if include_depr else 0)
    return fixed / contribution(mix_name) / G["days_per_month"]


# ------------------------------------------------------------------ charts
def save(fig, name):
    fig.savefig(CHARTS / name, dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_cost_per_drink():
    small = [r for r in rows if r["size"] == "S"]
    small.sort(key=lambda r: r["price"])
    fig, ax = plt.subplots(figsize=(9, 5))
    names = [r["name"] for r in small]
    left = [0.0] * len(small)
    for g in GROUPS:
        vals = [r["cost"][g] for r in small]
        ax.barh(names, vals, left=left, color=GROUP_COLOR[g], label=g, height=0.6,
                edgecolor=SURFACE, linewidth=1.5)
        left = [a + b for a, b in zip(left, vals)]
    for i, r in enumerate(small):
        total = r["ingredients"] + r["packaging"]
        ax.plot([r["price"]], [i], marker="|", markersize=16, color=TEXT, mew=2)
        ax.text(r["price"] + 0.06, i, f"price S${r['price']:.2f}", va="center", color=TEXT2, fontsize=9)
        ax.text(total + 0.06, i, f"S${total:.2f} ({total / r['price']:.0%})", va="center",
                color=TEXT, fontsize=9)
    ax.set_xlim(0, max(r["price"] for r in small) + 1.3)
    ax.xaxis.set_major_formatter(money)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.set_title("What goes into a small cup: raw cost by ingredient vs menu price")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.45, -0.08), fontsize=9)
    save(fig, "1-cost-per-drink.png")


def chart_fee_vs_ticket():
    methods = ["Card via Stripe", "Card via HitPay terminal", "GrabPay via Stripe",
               "PayNow via Stripe", "PayNow via HitPay", "PayNow, static QR to bank"]
    tickets = [t / 10 for t in range(25, 251)]
    fig, ax = plt.subplots(figsize=(9, 5))
    for i, m in enumerate(methods):
        ys = [fee(m, t) / t for t in tickets]
        ax.plot(tickets, ys, color=SERIES[i], linewidth=2, label=f"{m}: {fee(m, avg_price) / avg_price:.1%} on one cup")
    ax.axvline(avg_price, color=TEXT2, linewidth=1, linestyle="--")
    ax.text(avg_price + 0.2, 0.20, f"one average cup\nS${avg_price:.2f}", color=TEXT2, fontsize=9)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.xaxis.set_major_formatter(money)
    ax.set_xlim(2.5, 25)
    ax.set_ylim(0, 0.24)
    ax.grid(axis="y")
    ax.set_xlabel("Payment amount")
    ax.set_ylabel("Fee as % of the payment")
    ax.set_title("Card fees bite hardest on small payments (the fixed S$0.50 per charge)")
    ax.legend(loc="upper right", fontsize=8, bbox_to_anchor=(1.0, 0.92))
    save(fig, "2-payment-fee-vs-ticket.png")


def chart_margin_by_method():
    methods = list(A["payments"])
    ticket = avg_price * G["items_per_payment"]
    base = avg_price - avg_ingredients - avg_packaging - avg_waste
    vals = [(m, base - fee(m, ticket) / G["items_per_payment"]) for m in methods]
    vals.sort(key=lambda x: x[1])
    fig, ax = plt.subplots(figsize=(9, 4.6))
    names = [m for m, _ in vals]
    ax.barh(names, [v for _, v in vals], color=SERIES[0], height=0.6)
    for i, (m, v) in enumerate(vals):
        f = fee(m, ticket) / G["items_per_payment"]
        ax.text(v + 0.03, i, f"S${v:.2f} left per cup  (fee S${f:.2f}, {f / avg_price:.1%} of price)",
                va="center", fontsize=9, color=TEXT)
    ax.set_xlim(0, base * 1.55)
    ax.xaxis.set_major_formatter(money)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.set_title(f"Gross margin per average cup (S${avg_price:.2f}) after the payment fee")
    save(fig, "3-margin-by-payment-method.png")


def chart_waterfall():
    fee_avg = mix_fee_per_cup("base", avg_price)
    steps = [("Menu price", avg_price, "total")]
    steps += [(g, -avg_groups[g], "cost") for g in GROUPS if avg_groups[g] > 0.004]
    steps += [("Waste", -avg_waste, "cost"), ("Payment fee", -fee_avg, "fee")]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    running = 0.0
    for i, (label, v, kind) in enumerate(steps):
        if kind == "total":
            ax.bar(i, v, color=TEXT2, width=0.6)
            running = v
            ax.text(i, v + 0.05, f"S${v:.2f}", ha="center", fontsize=9, color=TEXT)
        else:
            color = CRITICAL if kind == "fee" else GROUP_COLOR.get(label, "#9a9a9a")
            ax.bar(i, v, bottom=running, color=color, width=0.6)
            ax.text(i, running + 0.05, f"−{-v:.2f}", ha="center", fontsize=9, color=TEXT)
            running += v
    ax.bar(len(steps), running, color=GOOD, width=0.6)
    ax.text(len(steps), running + 0.05, f"S${running:.2f}\n({running / avg_price:.0%})", ha="center",
            fontsize=9, color=TEXT)
    labels = [s[0] for s in steps] + ["Left to pay\nrent & running"]
    ax.set_xticks(range(len(labels)), labels, rotation=30, ha="right", fontsize=9)
    ax.yaxis.set_major_formatter(money)
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.set_ylim(0, avg_price * 1.15)
    ax.set_title("Where an average cup's money goes (base payment mix through Stripe)")
    save(fig, "4-cup-waterfall.png")


def chart_breakeven():
    mixes = [("paynow_first", "PayNow first: 75% bank QR, 20% card, 5% GrabPay"),
             ("base", "Base: 55% PayNow, 35% card, 10% GrabPay (Stripe)"),
             ("card_only", "Everyone pays by card (Stripe)")]
    xs = list(range(0, 261, 5))
    fig, ax = plt.subplots(figsize=(9, 5))
    for i, (mix, label) in enumerate(mixes):
        ys = [monthly(x, mix)["cash_profit"] for x in xs]
        be = breakeven_cups_per_day(mix)
        ax.plot(xs, ys, color=SERIES[i], linewidth=2,
                label=f"{label}: break-even {be:.0f} cups/day, S${monthly(120, mix)['cash_profit']:,.0f}/month at 120")
        ax.plot([be], [0], marker="o", markersize=8, color=SERIES[i], markeredgecolor=SURFACE, mew=2)
    ax.axhline(0, color=TEXT2, linewidth=1)
    top = monthly(xs[-1], "paynow_first")["cash_profit"]
    for name, sc in A["scenarios"].items():
        ax.axvline(sc["cups_per_day"], color=GRID, linewidth=1, zorder=0)
        ax.text(sc["cups_per_day"] + 2, top * 0.97, f"{name} case", fontsize=8.5, color=TEXT2)
    ax.legend(loc="upper left", fontsize=8.5, bbox_to_anchor=(0.0, 0.92))
    ax.yaxis.set_major_formatter(money)
    ax.set_xlabel("Cups sold per day")
    ax.set_ylabel("Monthly cash profit (before machine depreciation)")
    ax.grid(axis="y")
    ax.set_xlim(0, 260)
    ax.set_title("Monthly profit by cups sold a day, for three ways customers pay")
    save(fig, "5-breakeven.png")


def chart_capex():
    items = sorted(A["capex"].items(), key=lambda kv: kv[1]["cost"])
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.barh([k for k, _ in items], [v["cost"] for _, v in items], color=SERIES[0], height=0.6)
    for i, (_, v) in enumerate(items):
        ax.text(v["cost"] + 600, i, f"S${v['cost']:,.0f}", va="center", fontsize=9, color=TEXT)
    ax.xaxis.set_major_formatter(money)
    ax.set_xlim(0, max(v["cost"] for _, v in items) * 1.18)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.set_title(f"One-off start-up costs: S${capex_total:,.0f} in total")
    save(fig, "6-startup-costs.png")


def chart_opex():
    items = sorted(A["opex"].items(), key=lambda kv: kv[1]["cost"])
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.barh([k for k, _ in items], [v["cost"] for _, v in items], color=SERIES[1], height=0.6)
    for i, (_, v) in enumerate(items):
        ax.text(v["cost"] + 30, i, f"S${v['cost']:,.0f}", va="center", fontsize=9, color=TEXT)
    ax.xaxis.set_major_formatter(money)
    ax.set_xlim(0, max(v["cost"] for _, v in items) * 1.15)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.set_title(f"Monthly fixed costs: S${fixed_month:,.0f} a month, whether or not anyone buys")
    save(fig, "7-monthly-fixed-costs.png")


def chart_payback():
    fig, ax = plt.subplots(figsize=(9, 5))
    months = list(range(37))
    for i, (name, sc) in enumerate(A["scenarios"].items()):
        m = monthly(sc["cups_per_day"], sc["mix"], sc["rent"])
        ys = [-capex_total + m["cash_profit"] * t for t in months]
        ax.plot(months, ys, color=SERIES[i], linewidth=2)
        ax.text(36.5, ys[-1], f"{name.title()}: {sc['cups_per_day']} cups/day", fontsize=9, color=TEXT,
                va="center")
    ax.axhline(0, color=TEXT2, linewidth=1)
    ax.yaxis.set_major_formatter(money)
    ax.set_xlabel("Months after opening")
    ax.set_ylabel("Cumulative cash (start-up spend counted at month 0)")
    ax.grid(axis="y")
    ax.set_xlim(0, 36)
    ax.set_title("When the start-up money comes back (payment mix through Stripe)")
    save(fig, "8-payback.png")


# ------------------------------------------------------------------ numbers.md
def table(header, body):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(" --- " for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in body]
    return "\n".join(out)


def write_numbers():
    s = lambda v: f"S${v:,.2f}"
    k = lambda v: f"S${v:,.0f}" if v >= 0 else f"−S${-v:,.0f}"
    ticket = avg_price * G["items_per_payment"]
    base_mix = A["mixes"]["base"]
    fee_total = sum(sh * fee(m, ticket) for m, sh in base_mix.items())
    card_fee = sum(sh * fee(m, ticket) for m, sh in base_mix.items() if m.startswith("Card"))
    card_share = sum(sh for m, sh in base_mix.items() if m.startswith("Card"))
    machine = A["capex"]["Automated drink machine"]["cost"]
    rent0 = A["opex"]["Rent (indoor kiosk spot)"]["cost"]

    def be(rent, machine_cost):
        depr = (depreciable - machine + machine_cost) / A["depreciation"]["years"] / 12
        return (fixed_month - rent0 + rent + depr) / contribution("base") / G["days_per_month"]
    rents, machines = (1500, 3000, 4500, 6000), (45000, 70000, 95000)
    parts = [
        "---\nname: numbers\ndescription: Generated by model.py from assumptions.toml; do not edit by hand\n---\n",
        "# Business plan numbers (generated)\n",
        f"Made by `python docs/business/model.py` from [assumptions.toml](assumptions.toml) "
        f"(prices checked {G['checked_on']}). Do not edit by hand.\n",
        "## Cost per drink\n",
        f"Average sugar level {G['sugar_level_avg']:.0%}; large cups use "
        f"{G['large_ingredient_factor']:.0%} of the small recipe.\n",
        table(["Drink", "Size", "Price"] + GROUPS + ["Total cost", "Cost % of price", "Gross margin"],
              [[r["name"], r["size"], s(r["price"])] + [s(r["cost"][g]) for g in GROUPS]
               + [s(r["ingredients"] + r["packaging"]),
                  f"{(r['ingredients'] + r['packaging']) / r['price']:.0%}",
                  s(r["price"] - r["ingredients"] - r["packaging"])] for r in rows]),
        "\n## Average cup (menu mix)\n",
        table(["Item", "Per cup", "% of price"],
              [["Menu price", s(avg_price), "100%"]]
              + [[g, s(avg_groups[g]), f"{avg_groups[g] / avg_price:.1%}"] for g in GROUPS]
              + [["Waste", s(avg_waste), f"{avg_waste / avg_price:.1%}"],
                 ["Payment fee (Stripe mix)", s(mix_fee_per_cup("base", avg_price)),
                  f"{mix_fee_per_cup('base', avg_price) / avg_price:.1%}"],
                 ["**Left per cup (Stripe mix)**", s(contribution("base")),
                  f"{contribution('base') / avg_price:.1%}"]]),
        "\n## Payment fees on one average payment\n",
        f"One payment = {G['items_per_payment']} cups = {s(avg_price * G['items_per_payment'])}.\n",
        table(["Method", "Fee per payment", "Fee % of payment", "Left per cup after fee", "Note"],
              [[m, s(fee(m, avg_price * G['items_per_payment'])),
                f"{fee(m, avg_price * G['items_per_payment']) / (avg_price * G['items_per_payment']):.1%}",
                s(avg_price - avg_ingredients - avg_packaging - avg_waste
                  - fee(m, avg_price * G['items_per_payment']) / G['items_per_payment']), p["note"]]
               for m, p in A["payments"].items()]),
        f"\nIn the Stripe mix, cards are {card_share:.0%} of payments but {card_fee / fee_total:.0%} of all "
        f"payment fees. One single-cup card payment of {s(avg_price)} pays {s(fee('Card via Stripe', avg_price))} "
        f"in fees ({fee('Card via Stripe', avg_price) / avg_price:.1%}).\n",
        "\n## Payment mixes\n",
        table(["Mix", "Methods", "Fee per cup", "Left per cup", "Break-even cups/day (cash)",
               "Break-even cups/day (with depreciation)"],
              [[name, ", ".join(f"{m} {sh:.0%}" for m, sh in mix.items()),
                s(mix_fee_per_cup(name, avg_price)), s(contribution(name)),
                f"{breakeven_cups_per_day(name):.0f}", f"{breakeven_cups_per_day(name, True):.0f}"]
               for name, mix in A["mixes"].items()]),
        "\n## Start-up costs\n",
        table(["Item", "Cost", "Source"], [[n, k(v["cost"]), v["source"]] for n, v in A["capex"].items()]
              + [["**Total**", f"**{k(capex_total)}**", ""]]),
        "\n## Monthly fixed costs\n",
        table(["Item", "Per month", "Source"], [[n, k(v["cost"]), v["source"]] for n, v in A["opex"].items()]
              + [["**Total**", f"**{k(fixed_month)}**", ""],
                 ["Depreciation (not cash)", k(depreciation_month),
                  f"start-up costs over {A['depreciation']['years']} years"]]),
        "\n## Break-even cups/day by rent and machine price\n",
        "Stripe payment mix, depreciation included (5 years).\n",
        table(["Rent / month"] + [f"Machine {k(m)}" for m in machines],
              [[k(r)] + [f"{be(r, m):.0f}" for m in machines] for r in rents]),
        "\n## Scenarios\n",
        table(["Scenario", "Cups/day", "Revenue/month", "Payment fees/month", "Fixed costs/month",
               "Cash profit/month", "Profit after depreciation", "Payback"],
              [[n, sc["cups_per_day"], k(m["revenue"]), k(m["fees"]), k(m["fixed"]), k(m["cash_profit"]),
                k(m["profit_after_depr"]),
                f"{capex_total / m['cash_profit']:.0f} months" if m["cash_profit"] > 0 else "never"]
               for n, sc in A["scenarios"].items()
               for m in [monthly(sc["cups_per_day"], sc["mix"], sc["rent"])]]),
        "",
    ]
    (HERE / "numbers.md").write_text("\n".join(parts), encoding="utf-8")


if __name__ == "__main__":
    CHARTS.mkdir(exist_ok=True)
    chart_cost_per_drink()
    chart_fee_vs_ticket()
    chart_margin_by_method()
    chart_waterfall()
    chart_breakeven()
    chart_capex()
    chart_opex()
    chart_payback()
    write_numbers()
    print(f"avg price S${avg_price:.2f}, cost S${avg_ingredients + avg_packaging:.2f}, "
          f"fixed S${fixed_month:,.0f}/month, start-up S${capex_total:,.0f}")
