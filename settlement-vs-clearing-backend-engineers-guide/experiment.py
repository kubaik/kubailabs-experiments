"""Paying out from cleared balances vs settled money.

Merchants sell every day. A sale clears immediately (an obligation exists) but
the money settles one business day later, net of refunds and the provider fee.
Some sales are refunded the next day. A single-ledger design lets merchants
withdraw what has cleared; a two-ledger design lets them withdraw only what has
settled.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, MERCHANTS, DAYS = 17, 40, 20
FEE_BPS, P_REFUND = 150, 0.04            # fee in basis points (a parameter, not a quote)


def generate():
    rng = random.Random(SEED)
    sales = {}                            # (merchant, day) -> list of (amount, refunded_next_day)
    for m in range(MERCHANTS):
        for d in range(DAYS):
            sales[(m, d)] = [(rng.randint(500, 50_000), rng.random() < P_REFUND)
                             for _ in range(rng.randint(5, 40))]
    return sales


def simulate(sales, design):
    received_by_platform = paid_out = 0
    exposure_peak, negative_days = 0, 0
    balance = [0] * MERCHANTS                       # what the merchant may withdraw
    for d in range(DAYS + 1):
        for m in range(MERCHANTS):
            # settlement for yesterday's sales lands today: net of refunds and fee
            if d > 0:
                gross = sum(a for a, _ in sales[(m, d - 1)])
                refunds = sum(a for a, r in sales[(m, d - 1)] if r)
                net = (gross - refunds) * (10_000 - FEE_BPS) // 10_000
                received_by_platform += net
                if design == "two ledgers: pay out settled":
                    balance[m] += net
                else:                                # cleared balance already counted gross
                    balance[m] -= refunds + (gross - refunds) - net
            if balance[m] < 0:                       # after settlement, before today's sales
                negative_days += 1
            if d < DAYS and design == "one ledger: pay out cleared":
                balance[m] += sum(a for a, _ in sales[(m, d)])
            if balance[m] > 0:                        # merchant withdraws everything each evening
                paid_out += balance[m]
                balance[m] = 0
        exposure_peak = max(exposure_peak, paid_out - received_by_platform)
    return paid_out, received_by_platform, exposure_peak, negative_days


def main():
    sales = generate()
    print("TITLE: Measured: payouts from cleared vs settled balances")
    print(f"{MERCHANTS} merchants, {DAYS} business days, settlement one day after the sale, net of "
          f"refunds ({P_REFUND:.0%} of sales, refunded the next day) and a {FEE_BPS / 100:.1f}% fee. "
          "Merchants withdraw their full available balance every evening. Amounts in minor units; "
          "seeded and deterministic.\n")
    rows, res = [], {}
    for design in ("one ledger: pay out cleared", "two ledgers: pay out settled"):
        paid, recv, peak, neg = res[design] = simulate(sales, design)
        rows.append([design, peak, neg, paid - recv])
    print(table(["Design", "Peak paid out before money arrived", "Merchant-days with negative balance",
                 "Owed back by merchants (end)"], rows))
    one, two = res["one ledger: pay out cleared"], res["two ledgers: pay out settled"]
    print(f"\nPaying out cleared balances meant the platform was, at its peak, {one[2]:,} minor units "
          f"ahead of the money it had actually received, and merchants went negative on {one[3]} "
          "merchant-days (every merchant, every settlement day: the fee alone guarantees it) once "
          f"refunds and fees settled. {one[0] - one[1]:,} minor units ended up paid out that the "
          "platform never received. Paying out only settled money kept all three at zero.")
    check(one[2] > 0 and one[3] > 0, "paying out cleared balances should create exposure")
    check(two[2] <= 0 and two[3] == 0, "paying out settled balances should create none")


if __name__ == "__main__":
    main()
