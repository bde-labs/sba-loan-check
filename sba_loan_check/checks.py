"""The four checks. One finding list per file."""
from decimal import Decimal
from typing import List, Optional

from .model import Package
from .p504 import debenture, new_business, tier, tpl_floor
from .sevena import MAX_GROSS, MAX_GUARANTEED, ceiling, cents, guaranteed, loan_numbers, rate_cap, start_up

CENT = Decimal("0.01")
GUARANTY, FEE, RATE, STRUCTURE = "guaranty", "upfront-fee", "rate-cap", "structure-504"
FIRST_DAY = (2026, 10, 1)


class Finding:
    def __init__(self, name: str, loan: str, check: str, severity: str, message: str) -> None:
        self.name, self.loan, self.check, self.severity, self.message = name, loan, check, severity, message

    def line(self) -> str:
        return "%s %s %s %s: %s" % (self.name, self.loan, self.check, self.severity, self.message)


def money(v: Decimal) -> str:
    return "%s" % cents(v)


def differs(expected: Decimal, stated: Optional[Decimal]) -> bool:
    return stated is not None and abs(expected - stated) > CENT


def pct(v: Decimal) -> str:
    return "%s" % v.normalize().to_eng_string()


def share(v: Decimal) -> str:
    return "%s" % (v * 100).normalize().to_eng_string()


def file_findings(name: str, pkg: Package) -> List[Finding]:
    out: List[Finding] = []

    def add(loan: str, check: str, sev: str, msg: str) -> None:
        out.append(Finding(name, loan, check, sev, msg))

    if pkg.program == "7a":
        total_g = Decimal(0)
        add("package", GUARANTY, "info", "7(a) FY2027, %d loans, start-up (12 months or less): %s" % (len(pkg.loan_list), "yes" if start_up(pkg.months_open) else "no"))
        if (pkg.received.year, pkg.received.month, pkg.received.day) < FIRST_DAY:
            add("package", RATE, "warn", "application received %s, before 2026-10-01; the FY2027 rules may not apply" % pkg.received.isoformat())
        for i, ln in enumerate(pkg.loan_list):
            lid = ln["id"]
            n = loan_numbers(pkg, i)
            total_g += guaranteed(ln["gross"], ln["pct"])
            if ln["gross"] > MAX_GROSS:
                add(lid, GUARANTY, "error", "gross amount %s is over the 5000000 limit" % money(ln["gross"]))
            if ln["pct"] > n["cap"]:
                add(lid, GUARANTY, "error", "guaranty %s percent is over the %s percent limit for %s combined" % (
                    pct(ln["pct"]), pct(n["cap"]), money(n.get("gross_all", ln["gross"]))))
            add(lid, GUARANTY, "info", "guaranty %s percent, guaranteed portion %s%s" % (
                pct(n["pct"]), money(n["g"]), "" if not n["group"] else ", combined with %d earlier loan(s) within 90 days" % n["group"]))
            note = "" if n["combined_fee"] is None else " (combined fee %s less %s already paid)" % (money(n["combined_fee"]), money(n["paid"]))
            add(lid, FEE, "info", "expected upfront fee %s%s; 120.220 ceiling %s%s" % (
                money(n["fee"]), note, money(ceiling(ln["gross"], n["g"])),
                "; the lender may keep up to %s" % money(n["fee"] / 4) if ln["gross"] <= 150000 else ""))
            if differs(n["fee"], ln["stated_fee"]):
                add(lid, FEE, "error", "upfront fee mismatch: expected %s, stated %s" % (money(n["fee"]), money(ln["stated_fee"] or Decimal(0))))
            if ln["rate_type"] != "fixed":
                cap = rate_cap(ln["gross"])
                if ln["spread"] > cap:
                    add(lid, RATE, "error", "spread %s over the base rate is over the %s point cap for a %s loan" % (pct(ln["spread"]), pct(cap), money(ln["gross"])))
                else:
                    add(lid, RATE, "info", "spread %s is within the %s point cap" % (pct(ln["spread"]), pct(cap)))
        if total_g > MAX_GUARANTEED:
            add("package", GUARANTY, "error", "aggregate guaranteed amount %s is over the 3750000 limit" % money(total_g))
        return out

    p = pkg.proj
    d = debenture(pkg)
    min_contribution, max_net = tier(pkg)
    new = new_business(pkg.months_open)
    add("project", STRUCTURE, "info", "new business (24 months or less): %s, limited or special purpose: %s; contribution at least %s percent, net debenture at most %s percent" % (
        "yes" if new else "no", "yes" if pkg.lsp else "no", share(min_contribution), share(max_net)))
    base = p["cost"] - p["admin"]
    if p["contribution"] < base * min_contribution:
        add("project", STRUCTURE, "error", "borrower contribution %s is under %s percent of %s (excluding admin costs)" % (
            money(p["contribution"]), share(min_contribution), money(base)))
    floor = tpl_floor(pkg)
    if p["tpl"] < floor:
        add("project", STRUCTURE, "error", "third-party lender amount %s is under the floor %s" % (money(p["tpl"]), money(floor)))
    if p["net"] > p["cost"] * max_net:
        add("project", STRUCTURE, "error", "net debenture %s is over %s percent of the project cost %s" % (money(p["net"]), share(max_net), money(p["cost"])))
    if p["net"] > d["limit"]:
        add("project", STRUCTURE, "error", "net debenture %s is over the %s program limit" % (money(p["net"]), money(d["limit"])))
    add("project", STRUCTURE, "info", "504 guaranty fee %s, annual fee %s, raw gross %s, gross debenture %s, underwriter's fee %s, balance to borrower %s" % (
        money(d["guaranty"]), money(d["annual"]), money(d["raw"]), money(d["gross"]), money(d["uw"]), money(d["balance"])))
    if differs(d["gross"], p["stated_gross"]):
        add("project", STRUCTURE, "error", "gross debenture mismatch: expected %s, stated %s" % (money(d["gross"]), money(p["stated_gross"] or Decimal(0))))
    if differs(d["balance"], p["stated_balance"]):
        add("project", STRUCTURE, "error", "balance to borrower mismatch: expected %s, stated %s" % (money(d["balance"]), money(p["stated_balance"] or Decimal(0))))
    return out
