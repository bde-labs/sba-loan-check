"""504: contribution tiers, third-party lender floor, debenture limits and the gross debenture. Exact Decimal."""
from decimal import Decimal, ROUND_CEILING
from typing import Any, Dict, Tuple

from .model import Package
from .sevena import cents

CAP_STANDARD = Decimal(5000000)
CAP_SPECIAL = Decimal(5500000)
TIERS = {(False, False): (Decimal("0.10"), Decimal("0.40")), (True, False): (Decimal("0.15"), Decimal("0.35")),
         (False, True): (Decimal("0.15"), Decimal("0.35")), (True, True): (Decimal("0.20"), Decimal("0.30"))}


def new_business(months_open: int) -> bool:
    """A 504 new business is 24 months old or less."""
    return months_open <= 24


def tier(pkg: Package) -> Tuple[Decimal, Decimal]:
    """Minimum borrower contribution and maximum net debenture, as shares of the project."""
    return TIERS[(new_business(pkg.months_open), pkg.lsp)]


def tpl_floor(pkg: Package) -> Decimal:
    p = pkg.proj
    floor = p["net"]
    if new_business(pkg.months_open) or pkg.lsp:
        floor = max(floor, p["cost"] / 2)
    return floor


def fees_waived(pkg: Package) -> bool:
    p = pkg.proj
    return p["refi"] and (pkg.refi_waiver == "all_three" or p["mfg"])


def round_gross(pkg: Package, raw: Decimal) -> Decimal:
    step = Decimal(1000) if pkg.gross_round == "next_thousand" else Decimal(2000)
    return (raw / step).to_integral_value(rounding=ROUND_CEILING) * step


def debenture(pkg: Package) -> Dict[str, Any]:
    p = pkg.proj
    net = p["net"]
    guaranty = Decimal(0) if fees_waived(pkg) else net * Decimal("0.005")
    funding, processing = net * Decimal("0.0025"), net * Decimal("0.015")
    divisor = Decimal("0.99625") if p["term"] == 10 else Decimal("0.996")
    uw_rate = Decimal("0.00375") if p["term"] == 10 else Decimal("0.004")
    raw = (net + guaranty + funding + processing + p["closing"]) / divisor
    gross = round_gross(pkg, raw)
    uw = gross * uw_rate
    balance = gross - (net + guaranty + funding + processing + p["closing"] + uw)
    annual_rate = Decimal("0.00204") if p["refi"] else Decimal("0.00203")
    return {"raw": raw, "gross": gross, "uw": uw, "balance": balance, "guaranty": guaranty, "annual": cents(net * (Decimal(0) if fees_waived(pkg) else annual_rate)),
            "limit": CAP_SPECIAL if p["mfg"] else CAP_STANDARD}
