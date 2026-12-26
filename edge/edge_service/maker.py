"""Turns a job from the base into machine steps and runs them.

Each cup goes: cup drop -> ice -> toppings -> liquids -> seal -> pickup slot (the order in the
hardware spec). If a step fails, the cup goes to waste and the drink is tried once more with a new
cup, unless the fault says a retry can't help. If a cup still fails, cups already made for the order
go to waste too and the whole order is reported FAILED, so the backend refunds it.
"""
import json
import logging
from decimal import Decimal
from dataclasses import dataclass, field

from .hardware import HardwareFault, Ingredient

logger = logging.getLogger('edge.maker')


# --- Which dispenser does an ingredient go to? -------------------------------------------------
# The base doesn't say whether an ingredient is a liquid, a topping or ice, so it is worked out here,
# in this one place. By default: code "ice" -> ice; unit ml (or l) -> liquid pump; unit g or pc -> topping
# hopper. A real machine whose wiring differs (a syrup sold by weight, an ingredient that isn't dispensed
# at all) overrides single ingredients by code, with EDGE_DISPENSERS (a JSON object, or the path of a
# JSON file), e.g. {"brown-sugar": "liquid", "water": "skip"}. Values: ice, topping, liquid, skip.
DISPENSERS = ('ice', 'topping', 'liquid', 'skip')
LIQUID_UNITS, TOPPING_UNITS = ('ml', 'l'), ('g', 'kg', 'pc')


def load_dispensers(value):
    """EDGE_DISPENSERS: JSON text or the path of a JSON file -> {ingredient code: dispenser}."""
    if not value:
        return {}
    value = value.strip()
    if not value.startswith('{'):
        with open(value) as f:
            value = f.read()
    mapping = json.loads(value)
    bad = {code: d for code, d in mapping.items() if d not in DISPENSERS}
    if bad:
        raise ValueError(f"EDGE_DISPENSERS: unknown dispenser for {bad}; use one of {', '.join(DISPENSERS)}")
    return mapping


def dispenser_for(line, overrides=None):
    """'ice', 'topping', 'liquid' or 'skip' for one ingredient line of a cup."""
    code = line.get('code')
    if overrides and code in overrides:
        return overrides[code]
    if code == 'ice':
        return 'ice'
    unit = (line.get('unit') or '').lower()
    if unit in LIQUID_UNITS:
        return 'liquid'
    if unit in TOPPING_UNITS:
        return 'topping'
    raise HardwareFault('maker', f"don't know which dispenser takes {line.get('name')} (unit {line.get('unit')!r}; "
                        "set it in EDGE_DISPENSERS)", retryable=False)


def cup_size(cup):
    """The size picked, from the option in group `size` (its name, e.g. "Large")."""
    for option in cup.get('options') or []:
        if option.get('group') == 'size':
            return option.get('name') or option.get('option') or 'Regular'
    return 'Regular'


def steps(cup, overrides=None):
    """The machine steps for one cup of a base job, as (step, ingredient, amount)."""
    plan = [('cup', None, cup_size(cup))]
    lines = [line for line in cup['ingredients'] if Decimal(str(line['amount'])) > 0]
    wanted = [(dispenser_for(line, overrides), line) for line in lines]
    for kind, line in wanted:
        if kind == 'ice':
            plan.append(('ice', None, float(line['amount'])))
    for want in ('topping', 'liquid'):
        for kind, line in wanted:
            if kind == want:
                ingredient = Ingredient(line['ingredient'], line.get('code'), line['name'], line.get('unit') or 'ml')
                plan.append((want, ingredient, float(line['amount'])))
    plan.append(('seal', None, None))
    return plan


@dataclass
class Result:
    ok: bool
    reason: str = ''
    slots: list = field(default_factory=list)


class Maker:
    def __init__(self, hardware, retries=1, dispensers=None):
        self.hw, self.retries, self.dispensers = hardware, retries, dispensers or {}

    def run(self, step, ingredient, amount):
        hw = self.hw
        if step == 'cup':
            hw.cups.drop_cup(amount)
        elif step == 'ice':
            hw.ice.dispense_ice(amount)
        elif step == 'topping':
            hw.toppings.dispense_topping(ingredient, amount)
        elif step == 'liquid':
            hw.liquids.dose(ingredient, amount)
        elif step == 'seal':
            hw.sealer.seal()

    def make_cup(self, order_id, cup):
        """Makes one cup into a pickup slot. Returns the slot. Raises HardwareFault after the retries."""
        for attempt in range(self.retries + 1):
            try:
                plan = steps(cup, self.dispensers)
                for step in plan:
                    self.run(*step)
                return self.hw.pickup.hold(order_id)
            except HardwareFault as fault:
                self.hw.cups.discard_cup()
                last = attempt == self.retries or not fault.retryable
                logger.warning("Order %s, %s: %s%s", order_id, cup['name'], fault,
                               "" if last else "; retrying with a new cup")
                if last:
                    raise

    def make(self, job):
        """Makes every cup of a job from the backend's next-order reply."""
        slots = []
        for cup in job['cups']:
            try:
                slots.append(self.make_cup(job['id'], cup))
            except HardwareFault as fault:
                self.hw.pickup.release_to_waste(job['id'])
                return Result(False, f"{cup['name']}: {fault}"[:200])
        return Result(True, slots=slots)
