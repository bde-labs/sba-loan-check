import contextlib
import copy
import io
import json
import os
import unittest
from decimal import Decimal
from typing import Any, Dict, List

from sba_loan_check.checks import file_findings
from sba_loan_check.cli import main
from sba_loan_check.model import InputError, Package, load_package
from sba_loan_check.p504 import debenture, new_business, round_gross, tier, tpl_floor
from sba_loan_check.sevena import ceiling, guaranteed, loan_numbers, max_pct, rate_cap, start_up

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = Decimal


def path(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


def sample(name: str) -> Dict[str, Any]:
    with open(path(name), "rb") as fh:
        data: Dict[str, Any] = json.loads(fh.read().decode("utf-8"))
    return data


def one(gross: str, pct: str = "75", months: int = 120, day: str = "2026-10-15", fee: Any = None, kind: str = "fixed", spread: str = "0", **top: Any) -> Package:
    d = copy.deepcopy(sample("clean_7a.json"))
    d["loans"] = [{"id": "L1", "gross_amount": gross, "maturity_months": months, "approval_date": day, "guaranty_pct": pct, "rate_type": kind,
                   "spread_over_base": spread, "stated_upfront_fee": fee}]
    d.update(top)
    return load_package(d)


def many(*rows: Any, **top: Any) -> Package:
    d = copy.deepcopy(sample("clean_7a.json"))
    d["loans"] = [{"id": "L%d" % i, "gross_amount": r[0], "maturity_months": r[1], "approval_date": r[2], "guaranty_pct": "75", "rate_type": "fixed",
                   "spread_over_base": "0", "stated_upfront_fee": r[3]} for i, r in enumerate(rows, 1)]
    d.update(top)
    return load_package(d)


def p504(months: int = 60, lsp: bool = False, settings: Any = None, **project: Any) -> Package:
    d = copy.deepcopy(sample("clean_504.json"))
    d["months_in_operation"], d["limited_special_purpose"] = months, lsp
    d["project"].update(project)
    d["settings"].update(settings or {})
    return load_package(d)


def fee(pkg: Package, i: int = 0) -> Decimal:
    value: Decimal = loan_numbers(pkg, i)["fee"]
    return value


def lines(pkg: Package) -> List[str]:
    return [f.line() for f in file_findings("f", pkg)]


def run_cli(*args: str) -> List[Any]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return [code, out.getvalue(), err.getvalue()]


class SbaLoanCheckTests(unittest.TestCase):
    def test_guaranty_cliff_150k(self) -> None:
        self.assertEqual([max_pct(D("150000")), max_pct(D("150001"))], [D(85), D(75)])
        self.assertEqual(guaranteed(D("150000"), D(85)), D("127500"))
        self.assertEqual(guaranteed(D("150001"), D(75)), D("112500.75"))
        self.assertEqual(fee(one("150000", "85")), D("2550.00"))
        self.assertEqual(fee(one("150001", "75")), D("3375.02"))
        over = lines(one("150001", "85"))
        self.assertIn("f L1 guaranty error: guaranty 85 percent is over the 75 percent limit for 150001.00 combined", over)
        self.assertEqual(fee(one("150001", "85")), D("3375.02"))
        self.assertTrue(any(" error: gross amount 5000001.00 is over the 5000000 limit" in x for x in lines(one("5000001", "50"))))
        two = many(("2500000", 120, "2026-10-15", None), ("2500000", 120, "2027-03-01", None))
        self.assertFalse(any("aggregate" in x for x in lines(two)))
        three = many(("2600000", 120, "2026-10-15", None), ("2600000", 120, "2027-03-01", None))
        self.assertTrue(any("package guaranty error: aggregate guaranteed amount 3900000.00 is over the 3750000 limit" in x for x in lines(three)))

    def test_fee_split_on_guaranteed_portion(self) -> None:
        a = one("1500000")
        self.assertEqual([fee(a), ceiling(D("1500000"), loan_numbers(a, 0)["g"])], [D("39687.50"), D("42187.50")])
        self.assertEqual(fee(one("5000000")), D("138125.00"))
        self.assertEqual(fee(one("1000000")), D("26250.00"))
        self.assertEqual(fee(one("1000001")), D("26250.03"))
        self.assertEqual(fee(one("700000")), D("15750.00"))
        self.assertEqual(fee(one("700001")), D("18375.03"))
        self.assertEqual(fee(one("100000", "85", 12)), D("212.50"))
        self.assertTrue(any("expected upfront fee 39687.50; 120.220 ceiling 42187.50" in x for x in lines(a)))
        self.assertTrue(any("the lender may keep up to 637.50" in x for x in lines(one("150000", "85"))))
        self.assertFalse(any("the lender may keep" in x for x in lines(a)))

    def test_waiver_manufacturer_rural_700k(self) -> None:
        self.assertEqual(fee(one("700000", naics="311111")), D("0"))
        self.assertEqual(fee(one("700001", naics="311111")), D("18375.03"))
        self.assertEqual(fee(one("700000", naics="445110")), D("0"))
        self.assertEqual(fee(one("700000", rural=True)), D("0"))
        self.assertEqual(fee(one("700000")), D("15750.00"))
        self.assertEqual(fee(one("100000", "85", 12, naics="332710")), D("0"))
        flip = copy.deepcopy(sample("clean_7a.json")["settings"])
        flip["waiver_short_term"] = False
        self.assertEqual(fee(one("100000", "85", 12, naics="332710", settings=flip)), D("212.50"))
        self.assertEqual(fee(one("100000", "85", 120, naics="332710", settings=flip)), D("0"))
        self.assertTrue(any("upfront-fee error: upfront fee mismatch: expected 0.00, stated 15750.00" in x for x in lines(one("700000", naics="311111", fee="15750.00"))))

    def test_veteran_express_zero(self) -> None:
        for gross in ("100000", "700000", "5000000"):
            self.assertEqual(fee(one(gross, veteran_express=True)), D("0"))
        out = lines(one("100000", "85", fee="850.00", veteran_express=True))
        self.assertIn("f L1 upfront-fee error: upfront fee mismatch: expected 0.00, stated 850.00", out)
        self.assertEqual(fee(one("100000", "85")), D("2550.00") * D("100000") / D("150000"))

    def test_ninety_day_combination(self) -> None:
        pkg = many(("400000", 120, "2026-10-15", "9000.00"), ("400000", 120, "2026-12-01", None))
        self.assertEqual([fee(pkg, 0), fee(pkg, 1)], [D("9000.00"), D("12000.00")])
        info = [x for x in lines(pkg) if "L2 upfront-fee info" in x][0]
        self.assertIn("expected upfront fee 12000.00 (combined fee 21000.00 less 9000.00 already paid)", info)
        edge = many(("400000", 120, "2026-10-15", "9000.00"), ("400000", 120, "2027-01-13", None))
        self.assertEqual(fee(edge, 1), D("12000.00"))
        late = many(("400000", 120, "2026-10-15", "9000.00"), ("400000", 120, "2027-01-14", None))
        self.assertEqual(fee(late, 1), D("9000.00"))
        short = many(("400000", 120, "2026-10-15", "9000.00"), ("400000", 12, "2026-12-01", None))
        self.assertEqual(fee(short, 1), D("750.00"))
        never = many(("400000", 120, "2026-10-15", "30000.00"), ("400000", 120, "2026-12-01", None))
        self.assertEqual(fee(never, 1), D("0"))
        small = many(("50000", 120, "2026-10-15", None), ("50000", 120, "2026-11-15", None))
        self.assertEqual([loan_numbers(small, 0)["cap"], loan_numbers(small, 1)["cap"]], [D(85), D(85)])
        pair = many(("100000", 120, "2026-10-15", None), ("100000", 120, "2026-11-15", None))
        self.assertEqual([loan_numbers(pair, 0)["cap"], loan_numbers(pair, 1)["cap"]], [D(85), D(75)])
        big = many(("100000", 120, "2026-10-15", None), ("100000", 120, "2026-11-15", None), ("100000", 120, "2026-12-15", None))
        self.assertEqual(loan_numbers(big, 2)["cap"], D(75))

    def test_rate_cap_bands(self) -> None:
        caps = [rate_cap(D(x)) for x in ("50000", "50001", "250000", "250001", "350000", "350001")]
        self.assertEqual(caps, [D("6.5"), D("6.0"), D("6.0"), D("4.5"), D("4.5"), D("3.0")])
        over = lines(one("250001", kind="variable", spread="4.6"))
        self.assertIn("f L1 rate-cap error: spread 4.6 over the base rate is over the 4.5 point cap for a 250001.00 loan", over)
        self.assertTrue(any("rate-cap info: spread 4.5 is within the 4.5 point cap" in x for x in lines(one("250001", kind="peg", spread="4.5"))))
        self.assertFalse(any("rate-cap" in x for x in lines(one("250001", kind="fixed", spread="9"))))
        early = lines(one("100000", application_received_date="2026-09-30"))
        self.assertTrue(any("package rate-cap warn: application received 2026-09-30, before 2026-10-01" in x for x in early))

    def test_504_contribution_tiers(self) -> None:
        got = [tier(p504(m, s)) for m, s in ((60, False), (18, False), (60, True), (18, True))]
        self.assertEqual(got, [(D("0.10"), D("0.40")), (D("0.15"), D("0.35")), (D("0.15"), D("0.35")), (D("0.20"), D("0.30"))])
        low = lines(p504(borrower_contribution="97999"))
        self.assertIn("f project structure-504 error: borrower contribution 97999.00 is under 10 percent of 980000.00 (excluding admin costs)", low)
        self.assertFalse(any("borrower contribution" in x for x in lines(p504(borrower_contribution="98000"))))
        over = lines(p504(net_debenture="400001", tpl_amount="500000"))
        self.assertTrue(any("net debenture 400001.00 is over 40 percent of the project cost 1000000.00" in x for x in over))
        both = lines(p504(18, True, net_debenture="300001", borrower_contribution="196000", tpl_amount="500000"))
        self.assertTrue(any("net debenture 300001.00 is over 30 percent" in x for x in both))
        big = lines(p504(project_cost="20000000", admin_costs="0", net_debenture="5000001", tpl_amount="10000000", borrower_contribution="4999999"))
        self.assertTrue(any("net debenture 5000001.00 is over the 5000000.00 program limit" in x for x in big))
        self.assertFalse(any("program limit" in x for x in lines(p504(project_cost="20000000", admin_costs="0", net_debenture="5500000", tpl_amount="10000000",
                                                                    borrower_contribution="4500000", manufacturer_or_energy=True))))

    def test_tpl_floor_base_vs_new_business(self) -> None:
        self.assertEqual(tpl_floor(p504(60, False)), D("350000"))
        self.assertEqual(tpl_floor(p504(18, False)), D("500000"))
        self.assertEqual(tpl_floor(p504(60, True)), D("500000"))
        self.assertFalse(any("third-party lender" in x for x in lines(p504(60, False, tpl_amount="400000"))))
        new = lines(p504(18, False, tpl_amount="400000"))
        self.assertIn("f project structure-504 error: third-party lender amount 400000.00 is under the floor 500000.00", new)
        small = lines(p504(60, False, tpl_amount="349999"))
        self.assertTrue(any("under the floor 350000.00" in x for x in small))

    def test_new_business_24_vs_startup_12_months(self) -> None:
        self.assertEqual([new_business(m) for m in (0, 18, 24, 25)], [True, True, True, False])
        self.assertEqual([start_up(m) for m in (0, 12, 13, 24)], [True, True, False, False])
        self.assertTrue(any("start-up (12 months or less): yes" in x for x in lines(one("100000", months_in_operation=12))))
        self.assertTrue(any("start-up (12 months or less): no" in x for x in lines(one("100000", months_in_operation=13))))
        self.assertTrue(any("new business (24 months or less): yes" in x for x in lines(p504(24))))
        self.assertTrue(any("new business (24 months or less): no" in x for x in lines(p504(25))))

    def test_sop_gross_debenture_example(self) -> None:
        d = debenture(p504())
        self.assertEqual(d["raw"], D("360375") / D("0.996"))
        self.assertEqual([round(d["raw"], 2), d["gross"], d["uw"], d["balance"]], [D("361822.29"), D("362000"), D("1448.000"), D("177.000")])
        self.assertTrue(lines(p504())[-1].endswith("balance to borrower 177.00"))
        out = lines(p504(stated_gross_debenture="360065", stated_balance_to_borrower="931"))
        self.assertIn("f project structure-504 error: gross debenture mismatch: expected 362000.00, stated 360065.00", out)
        self.assertIn("f project structure-504 error: balance to borrower mismatch: expected 177.00, stated 931.00", out)
        ten = debenture(p504(debenture_term=10))
        self.assertEqual([ten["raw"], ten["uw"]], [D("360375") / D("0.99625"), ten["gross"] * D("0.00375")])
        waived = debenture(p504(refinance_no_expansion=True))
        self.assertEqual([waived["guaranty"], waived["annual"]], [D("0"), D("0")])
        manu = debenture(p504(refinance_no_expansion=True, settings={"refi_no_expansion_waiver": "manufacturers_only"}))
        self.assertEqual(manu["guaranty"], D("1750.000"))
        self.assertEqual(manu["annual"], D("714.00"))

    def test_round_next_vs_even_thousand(self) -> None:
        nxt, even = p504(settings={"gross_round": "next_thousand"}), p504(settings={"gross_round": "next_even_thousand"})
        self.assertEqual([round_gross(nxt, D("360500")), round_gross(even, D("360500"))], [D("361000"), D("362000")])
        self.assertEqual([round_gross(nxt, D("361000")), round_gross(even, D("361000"))], [D("361000"), D("362000")])
        self.assertEqual([round_gross(nxt, D("361000.01")), round_gross(even, D("362000.01"))], [D("362000"), D("364000")])
        self.assertEqual([debenture(nxt)["gross"], debenture(even)["gross"]], [D("362000"), D("362000")])

    def test_float_input_exit_2(self) -> None:
        code, out, err = run_cli(path("float.json"))
        self.assertEqual([code, out], [2, ""])
        self.assertIn("a float literal is not allowed", err)
        for key, value in (("fiscal_year", "FY2026"), ("program", "7b"), ("naics", "72"), ("rural", "no")):
            bad = copy.deepcopy(sample("clean_7a.json"))
            bad[key] = value
            if key == "naics":
                bad[key] = "7"
            with self.assertRaises(InputError):
                load_package(bad)
        bad = copy.deepcopy(sample("clean_504.json"))
        bad["loans"] = copy.deepcopy(sample("clean_7a.json")["loans"])
        with self.assertRaises(InputError):
            load_package(bad)
        bad = copy.deepcopy(sample("clean_7a.json"))
        bad["loans"][0]["gross_amount"] = 150000
        with self.assertRaises(InputError):
            load_package(bad)
        self.assertEqual(run_cli("--bogus")[0], 2)
        self.assertEqual(run_cli()[0], 2)
        self.assertEqual(run_cli(path("missing.json"))[0], 2)

    def test_cli_clean_sample_exit_0(self) -> None:
        code, out, err = run_cli(path("clean_7a.json"), path("clean_504.json"))
        self.assertEqual([code, err], [0, ""])
        self.assertTrue(out.endswith("files: 2, errors: 0, warnings: 0" + chr(10)))
        self.assertTrue(all(32 <= ord(c) < 127 or c == chr(10) for c in out))

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = run_cli(path("bad_7a.json"), path("bad_504.json"))
        self.assertEqual([code, err], [1, ""])
        for check in ("guaranty error", "upfront-fee error", "rate-cap error", "rate-cap warn", "structure-504 error"):
            self.assertIn(check, out)
        self.assertTrue(out.endswith("files: 2, errors: 10, warnings: 1" + chr(10)))


if __name__ == "__main__":
    unittest.main()
