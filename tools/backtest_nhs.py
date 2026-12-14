"""Back-tests forecasting methods on NHS open data (per hospital x product, 12 months).
Role: member 4 (quality and domain: test cases, measurement, documentation).

Rule fixed before testing: choose the method on months 10-12/2025 only, then score it once on 1-3/2026.
Error measure: WAPE = sum|actual - forecast| / sum|actual|. Lower is better.

  uv run --no-project --python 3.11 tools/backtest_nhs.py
"""
import csv, os
from collections import defaultdict

SRC = os.path.join(os.path.dirname(__file__), "..", "data", "open", "nhs_scmd_3_biologics_by_org.csv")
MONTHS = [f"2025{m:02d}" for m in range(4, 13)] + [f"2026{m:02d}" for m in range(1, 4)]
WORKDAYS = [20, 20, 21, 23, 20, 22, 23, 20, 21, 21, 20, 22]  # England, bank holidays removed
VAL, TEST = [6, 7, 8], [9, 10, 11]
mean = lambda xs: sum(xs) / len(xs)
METHODS = {
    "last month (baseline)": lambda h, n: h[-1],
    "average of 3 months": lambda h, n: mean(h[-3:]),
    "average of 6 months": lambda h, n: mean(h[-6:]),
    "6 months, working-day adjusted": lambda h, n: mean([x / WORKDAYS[n - 6 + i] for i, x in enumerate(h[-6:])]) * WORKDAYS[n],
}


def wape(series, f, months):
    err = tot = 0.0
    for s in series:
        for n in months:
            err += abs(s[n] - f(s[:n], n)); tot += abs(s[n])
    return 100 * err / tot


def main():
    by = defaultdict(lambda: [None] * 12)
    for r in csv.DictReader(open(SRC, encoding="utf-8")):
        by[(r["ods_code"], r["product"])][MONTHS.index(r["year_month"])] = float(r["quantity"])
    series = [s for s in by.values() if all(v is not None for v in s)]  # hospitals with data in all 12 months
    print(f"{len(series)} hospital-product series with 12 complete months\n")
    val = {m: wape(series, f, VAL) for m, f in METHODS.items()}
    chosen = min((m for m in METHODS if "baseline" not in m), key=val.get)
    print(f"{'method':34} {'validation':>10} {'test':>8}")
    for m, f in METHODS.items():
        print(f"{m:34} {val[m]:9.1f}% {wape(series, f, TEST):7.1f}%")
    print(f"\nchosen on validation only: {chosen}")
    print(f"test error: {wape(series, METHODS[chosen], TEST):.1f}% vs baseline {wape(series, METHODS['last month (baseline)'], TEST):.1f}%")


if __name__ == "__main__":
    main()
