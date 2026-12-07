"""7(a): guaranty percentage, upfront fee with the 90-day rule, and the Prime-spread cap. Exact Decimal."""
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from .model import Package

CENT = Decimal("0.01")
ONE_M = Decimal(1000000)
SMALL = Decimal(150000)
MID = Decimal(700000)
MAX_GROSS = Decimal(5000000)
MAX_GUARANTEED = Decimal(3750000)
CAPS = ((Decimal(50000), Decimal("6.5")), (Decimal(250000), Decimal("6.0")), (Decimal(350000), Decimal("4.5")))
LAST_CAP = Decimal("3.0")


def cents(v: Decimal) -> Decimal:
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def max_pct(gross: Decimal) -> Decimal:
    """Guaranty percentage ceiling: 85 for 150,000 or less, else 75."""
    return Decimal(85) if gross <= SMALL else Decimal(75)


def guaranteed(gross: Decimal, pct: Decimal) -> Decimal:
    return gross * pct / 100


def combined(pkg: Package, i: int) -> List[Dict[str, Any]]:
    """Earlier loans combined with loan i: maturity over 12 months and approved 0 to 90 days before it."""
    me = pkg.loan_list[i]
    if me["months"] <= 12:
        return []
    return [x for j, x in enumerate(pkg.loan_list) if j != i and x["months"] > 12 and timedelta(0) <= me["date"] - x["date"] <= timedelta(days=90)
            and (x["date"] < me["date"] or j < i)]


def waived(pkg: Package, gross: Decimal, months: int) -> bool:
    """The 0 percent fee for 700,000 or less: NAICS 31-33, a declared food-supply prefix or a rural business; short terms follow the setting."""
    if gross > MID or (months <= 12 and not pkg.waiver_short):
        return False
    return pkg.naics[:2] in ("31", "32", "33") or any(pkg.naics.startswith(p) for p in pkg.food) or pkg.rural


def tier_fee(pkg: Package, gross: Decimal, g: Decimal, months: int) -> Decimal:
    """Upfront fee on the guaranteed portion g of a loan of the given gross amount and maturity."""
    if pkg.veteran:
        return Decimal(0)
    if waived(pkg, gross, months):
        return Decimal(0)
    if months <= 12:
        rate = g * Decimal("0.0025")
    elif gross <= SMALL:
        rate = g * Decimal("0.02")
    elif gross <= MID:
        rate = g * Decimal("0.03")
    else:
        rate = min(g, ONE_M) * Decimal("0.035") + max(Decimal(0), g - ONE_M) * Decimal("0.0375")
    return cents(rate)


def ceiling(gross: Decimal, g: Decimal) -> Decimal:
    """The 120.220 ceiling: 3.5 percent of the guaranteed portion, 3.75 percent when the total loan is over 1,000,000."""
    return cents(g * (Decimal("0.0375") if gross > ONE_M else Decimal("0.035")))


def loan_numbers(pkg: Package, i: int) -> Dict[str, Any]:
    """Effective percentage, guaranteed portion and the expected fee (combined fee less fees already paid for a 90-day group)."""
    me = pkg.loan_list[i]
    group = combined(pkg, i)
    gross_all = me["gross"] + sum((x["gross"] for x in group), Decimal(0))
    cap = max_pct(gross_all)
    pct = min(me["pct"], cap)
    g = guaranteed(me["gross"], pct)
    if not group:
        return {"pct": pct, "cap": cap, "g": g, "fee": tier_fee(pkg, me["gross"], g, me["months"]), "group": 0, "combined_fee": None}
    g_all = g + sum((guaranteed(x["gross"], min(x["pct"], cap)) for x in group), Decimal(0))
    whole = tier_fee(pkg, gross_all, g_all, me["months"])
    paid = sum((x["stated_fee"] if x["stated_fee"] is not None else tier_fee(pkg, x["gross"], guaranteed(x["gross"], min(x["pct"], cap)), x["months"])
                for x in group), Decimal(0))
    return {"pct": pct, "cap": cap, "g": g, "fee": max(Decimal(0), whole - paid), "group": len(group), "combined_fee": whole, "paid": paid, "gross_all": gross_all}


def rate_cap(gross: Decimal) -> Decimal:
    for limit, cap in CAPS:
        if gross <= limit:
            return cap
    return LAST_CAP


def start_up(months_open: int) -> bool:
    """A 7(a) start-up is 12 months old or less."""
    return months_open <= 12
