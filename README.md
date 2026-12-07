# sba-loan-check

Recompute SBA 7(a) and 504 guaranty, fee, rate-cap and debenture numbers on a made-up loan package and flag every mismatch.

[![Checks](https://github.com/bde-labs/sba-loan-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/sba-loan-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/sba-loan-check sba-loan-check path/to/bad_7a.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/sba-loan-check
sba-loan-check path/to/bad_7a.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/sba-loan-check.git && cd sba-loan-check
python3 -B -m sba_loan_check samples/bad_7a.json
python3 -B -m sba_loan_check samples/clean_7a.json samples/clean_504.json
bash check
```

Output of `python3 -B -m sba_loan_check samples/bad_7a.json` (exit code 1) (findings trimmed; the full run prints info lines as well):

```text
samples/bad_7a.json L2 upfront-fee error: upfront fee mismatch: expected 12000.00, stated 9000.00
samples/bad_7a.json L3 guaranty error: guaranty 85 percent is over the 75 percent limit for 150001.00 combined
samples/bad_7a.json L3 upfront-fee error: upfront fee mismatch: expected 3375.02, stated 2550.00
samples/bad_7a.json L3 rate-cap error: spread 7 over the base rate is over the 6 point cap for a 150001.00 loan
samples/bad_7a.json package guaranty error: aggregate guaranteed amount 4477500.85 is over the 3750000 limit
files: 1, errors: 5, warnings: 1
```

An engineering checker and teaching aid for SBA 7(a) and 504 loan math (13 CFR Part 120, SOP 50 10 8.1 and Information Notices 5000-881797 and 5000-881796), run on made-up business loan packages. It gives no eligibility, lending or legal advice and holds no real borrower data. Standard library only, Python 3.9, offline, no floats.

    python3 -B -m sba_loan_check FILE...
    bash check

One line per finding, `<file> <loan> <check-id> <severity>: <message>`, then `files: N, errors: X, warnings: W`. Exit 1 on any `error`, 0 otherwise, 2 on malformed input or a float literal. Money and rates are decimal strings. Nothing is fetched. The fiscal year `FY2027` is the only one supported.

## Checks

1. `guaranty` (13 CFR 120.151, 120.210): the gross amount may not exceed 5,000,000; the guaranty is at most 85 percent when the loan, combined with earlier loans of more than 12 months approved within 90 days, is 150,000 or less, else 75 percent; the guaranteed amounts of all loans in the package may not exceed 3,750,000.
2. `upfront-fee` (Notice 5000-881797; 120.220): the fee is charged on the guaranteed portion: 0.25 percent for 12 months or less; 2 percent up to 150,000; 3 percent up to 700,000; above that 3.5 percent of the guaranteed portion up to 1,000,000 plus 3.75 percent of the excess. It is 0 for a loan of 700,000 or less in NAICS 31 to 33, a food-supply prefix the caller declares, or a rural business (short terms follow `settings.waiver_short_term`), and 0 for a veteran Express loan. A later loan in a 90-day group pays the combined fee less the fees already paid, never below 0. An `info` line gives the 120.220 ceiling and the lender's share of up to 25 percent for loans of 150,000 or less. A stated fee that is wrong by more than 0.01 is an `error`.
3. `rate-cap` (120.214; SOP 50 10 8.1): variable and Optional Peg loans may add at most 6.5, 6.0, 4.5 or 3.0 points to the base rate for gross amounts up to 50,000, 250,000, 350,000 or more. An application received before 2026-10-01 is a `warn`.
4. `structure-504` (120.910 to 120.931; Notice 5000-881796): a 504 new business is 24 months old or less (a 7(a) start-up is 12 or less). The borrower contribution is at least 10, 15, 15 or 20 percent of the cost without admin costs and the net debenture at most 40, 35, 35 or 30 percent of the cost (neither, new only, limited or special purpose only, both). The third-party lender amount is at least the net debenture, and at least half the project cost for a new or limited-purpose project. The net debenture is at most 5,000,000 (5,500,000 for manufacturers and energy). The gross debenture is (net + 0.5 percent guaranty + 0.25 percent funding + 1.5 percent processing + closing costs) / 0.996 (0.99625 for 10 years), rounded up per `settings.gross_round`; the underwriter's fee is 0.4 percent (0.375) of it and the rest goes to the borrower. A refinance without expansion has the guaranty fee and annual fee waived under `settings.refi_no_expansion_waiver`.

Not modelled: size standards and eligibility, credit and collateral, Express and CAPLines special rules, PPP, E-Tran.

## Contributing

Bug reports, new synthetic samples and rule corrections with a cited source are welcome.
Open an issue at https://github.com/bde-labs/sba-loan-check/issues or start a thread at https://github.com/bde-labs/sba-loan-check/discussions.
Run `bash check` before you send a pull request; it must exit 0.
