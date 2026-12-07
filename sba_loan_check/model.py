"""Load and validate one package file. Every problem raises InputError (exit 2). No floats."""
import json
from datetime import date
from decimal import Decimal, getcontext
from typing import Any, Callable, Dict, List, Optional, Tuple

getcontext().prec = 60
DIGITS = "0123456789"
IDCHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
PROGRAMS = ("7a", "504")
ROUNDS = ("next_thousand", "next_even_thousand")
WAIVERS = ("all_three", "manufacturers_only")
RATE_TYPES = ("fixed", "variable", "peg")
MAX_BYTES = 1000000


class InputError(Exception):
    pass


class Package:
    def __init__(self, v: Dict[str, Any]) -> None:
        self.__dict__.update(v)


def _obj(v: Any, keys: Tuple[str, ...], where: str) -> Dict[str, Any]:
    if not isinstance(v, dict) or sorted(v) != sorted(keys):
        raise InputError("%s must be an object with exactly the keys %s" % (where, ", ".join(keys)))
    return v


def _dec(v: Any, where: str) -> Decimal:
    if not isinstance(v, str) or not 0 < len(v) <= 20 or v.count(".") > 1 or v[0] == "." or v[-1] == "." or any(c not in DIGITS + "." for c in v):
        raise InputError("%s must be an unsigned decimal string" % where)
    return Decimal(v)


def _opt(v: Any, where: str) -> Optional[Decimal]:
    return None if v is None else _dec(v, where)


def _int(v: Any, where: str, low: int, high: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
        raise InputError("%s must be an integer from %d to %d" % (where, low, high))
    return v


def _bool(v: Any, where: str) -> bool:
    if not isinstance(v, bool):
        raise InputError("%s must be true or false" % where)
    return v


def _date(v: Any, where: str) -> date:
    if not isinstance(v, str) or len(v) != 10 or v[4] != "-" or v[7] != "-" or any(c not in DIGITS for c in v[:4] + v[5:7] + v[8:]):
        raise InputError("%s must be a date like 2026-12-01" % where)
    try:
        return date(int(v[:4]), int(v[5:7]), int(v[8:]))
    except ValueError:
        raise InputError("%s must be a real date" % where)


def _digits(v: Any, where: str, low: int, high: int) -> str:
    if not isinstance(v, str) or not low <= len(v) <= high or any(c not in DIGITS for c in v):
        raise InputError("%s must be %d to %d digits" % (where, low, high))
    return v


def _list(v: Any, where: str, high: int, item: Callable[[Any, str], Any]) -> List[Any]:
    if not isinstance(v, list) or len(v) > high:
        raise InputError("%s must be a list of at most %d items" % (where, high))
    return [item(x, where) for x in v]


def _loan(x: Any, w: str) -> Dict[str, Any]:
    o = _obj(x, ("id", "gross_amount", "maturity_months", "approval_date", "guaranty_pct", "rate_type", "spread_over_base", "stated_upfront_fee"), w)
    if not isinstance(o["id"], str) or not 1 <= len(o["id"]) <= 20 or any(c not in IDCHARS for c in o["id"]):
        raise InputError("%s.id must be 1 to 20 letters, digits, - or _" % w)
    if o["rate_type"] not in RATE_TYPES:
        raise InputError("%s.rate_type must be one of %s" % (w, ", ".join(RATE_TYPES)))
    pct = _dec(o["guaranty_pct"], w + ".guaranty_pct")
    if not 0 < pct <= 100:
        raise InputError("%s.guaranty_pct must be above 0 and at most 100" % w)
    return {"id": o["id"], "gross": _dec(o["gross_amount"], w + ".gross_amount"), "months": _int(o["maturity_months"], w + ".maturity_months", 1, 600),
            "date": _date(o["approval_date"], w + ".approval_date"), "pct": pct, "rate_type": o["rate_type"],
            "spread": _dec(o["spread_over_base"], w + ".spread_over_base"), "stated_fee": _opt(o["stated_upfront_fee"], w + ".stated_upfront_fee")}


def load_package(data: Any) -> Package:
    keys = ("program", "fiscal_year", "approval_date", "application_received_date", "naics", "rural", "veteran_express", "months_in_operation",
            "limited_special_purpose", "loans", "project", "settings")
    d = dict(_obj(data, keys, "package"))
    if d["program"] not in PROGRAMS:
        raise InputError("program must be one of %s" % ", ".join(PROGRAMS))
    if d["fiscal_year"] != "FY2027":
        raise InputError("fiscal_year must be FY2027")
    d["approval"] = _date(d["approval_date"], "approval_date")
    d["received"] = _date(d["application_received_date"], "application_received_date")
    if d["received"] > d["approval"]:
        raise InputError("application_received_date must not be after approval_date")
    d["naics"] = _digits(d["naics"], "naics", 2, 6)
    d["rural"] = _bool(d["rural"], "rural")
    d["veteran"] = _bool(d["veteran_express"], "veteran_express")
    d["months_open"] = _int(d["months_in_operation"], "months_in_operation", 0, 1200)
    d["lsp"] = _bool(d["limited_special_purpose"], "limited_special_purpose")
    s = _obj(d["settings"], ("gross_round", "waiver_short_term", "refi_no_expansion_waiver", "food_supply_prefixes"), "settings")
    if s["gross_round"] not in ROUNDS or s["refi_no_expansion_waiver"] not in WAIVERS:
        raise InputError("settings.gross_round must be one of %s and settings.refi_no_expansion_waiver one of %s" % (", ".join(ROUNDS), ", ".join(WAIVERS)))
    d["gross_round"], d["refi_waiver"] = s["gross_round"], s["refi_no_expansion_waiver"]
    d["waiver_short"] = _bool(s["waiver_short_term"], "settings.waiver_short_term")
    d["food"] = _list(s["food_supply_prefixes"], "settings.food_supply_prefixes", 20, lambda x, y: _digits(x, y, 2, 6))
    d["loan_list"] = _list(d["loans"], "loans", 20, _loan)
    if len({x["id"] for x in d["loan_list"]}) != len(d["loan_list"]):
        raise InputError("loan ids must be unique")
    d["proj"] = None
    if d["program"] == "7a":
        if not d["loan_list"] or d["project"] is not None:
            raise InputError("a 7a package needs at least one loan and project must be null")
    else:
        if d["loan_list"]:
            raise InputError("a 504 package must have an empty loans list")
        p = _obj(d["project"], ("project_cost", "admin_costs", "tpl_amount", "borrower_contribution", "net_debenture", "debenture_term", "closing_costs",
                                "manufacturer_or_energy", "refinance_no_expansion", "stated_gross_debenture", "stated_balance_to_borrower"), "project")
        if p["debenture_term"] not in (10, 20, 25) or isinstance(p["debenture_term"], bool):
            raise InputError("project.debenture_term must be 10, 20 or 25")
        d["proj"] = {"cost": _dec(p["project_cost"], "project.project_cost"), "admin": _dec(p["admin_costs"], "project.admin_costs"),
                     "tpl": _dec(p["tpl_amount"], "project.tpl_amount"), "contribution": _dec(p["borrower_contribution"], "project.borrower_contribution"),
                     "net": _dec(p["net_debenture"], "project.net_debenture"), "term": p["debenture_term"], "closing": _dec(p["closing_costs"], "project.closing_costs"),
                     "mfg": _bool(p["manufacturer_or_energy"], "project.manufacturer_or_energy"),
                     "refi": _bool(p["refinance_no_expansion"], "project.refinance_no_expansion"),
                     "stated_gross": _opt(p["stated_gross_debenture"], "project.stated_gross_debenture"),
                     "stated_balance": _opt(p["stated_balance_to_borrower"], "project.stated_balance_to_borrower")}
        if d["proj"]["cost"] <= 0 or d["proj"]["admin"] >= d["proj"]["cost"]:
            raise InputError("project.project_cost must be above 0 and above project.admin_costs")
    return Package(d)


def _no_float(text: str) -> Any:
    raise InputError("a float literal is not allowed; use a decimal string")


def read_package(path: str) -> Package:
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_BYTES + 1)
    except OSError:
        raise InputError("cannot read file")
    if len(raw) > MAX_BYTES:
        raise InputError("larger than %d bytes" % MAX_BYTES)
    try:
        return load_package(json.loads(raw.decode("utf-8"), parse_float=_no_float, parse_constant=_no_float))
    except UnicodeDecodeError:
        raise InputError("not valid UTF-8")
    except (ValueError, RecursionError):
        raise InputError("invalid JSON")
