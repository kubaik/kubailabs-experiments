"""Reconciling a webhook-built ledger against the provider's statement.

A month of transactions. The provider statement is the source of truth. The
internal ledger is built from webhooks, so it contains: duplicates (webhook
delivered twice), gaps (webhook never arrived), amount mismatches, and many
harmless timing differences (transaction just before midnight, webhook after).
Two reconciliation approaches run over the same data.
"""
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, N = 31, 5000
P_DUP, P_MISSING, P_AMOUNT, P_LATE = 0.01, 0.004, 0.002, 0.03


def generate():
    rng = random.Random(SEED)
    statement, ledger, real_issues = [], [], set()
    for i in range(N):
        ref, day = f"RCP{i:06d}", rng.randint(1, 30)
        amount = rng.randint(50, 250_000)                       # minor units
        statement.append((ref, day, amount))
        if rng.random() < P_MISSING:
            real_issues.add(ref)
            continue
        led_day = day + 1 if rng.random() < P_LATE else day     # webhook after midnight
        led_amount = amount
        if rng.random() < P_AMOUNT:
            led_amount = amount + rng.choice([-100, 100, 1000])
            real_issues.add(ref)
        ledger.append((ref, led_day, led_amount))
        if rng.random() < P_DUP:
            ledger.append((ref, led_day, led_amount))
            real_issues.add(ref)
    return statement, ledger, real_issues


def same_day_exact(statement, ledger):
    """Match each statement line to a ledger line with the same ref, day and amount."""
    led = Counter(ledger)
    flagged = set()
    for line in statement:
        if led[line]:
            led[line] -= 1
        else:
            flagged.add(line[0])
    flagged |= {ref for (ref, _, _), n in led.items() if n > 0}
    return flagged


def two_stage(statement, ledger, window=1):
    """Stage 1: group by provider ref (dedup key), tolerate +/- window days.
    Stage 2: anything left is a real exception: missing, duplicate or amount."""
    by_ref = {}
    for ref, day, amount in ledger:
        by_ref.setdefault(ref, []).append((day, amount))
    flagged = set()
    for ref, day, amount in statement:
        rows = by_ref.pop(ref, [])
        if len(rows) != 1:
            flagged.add(ref)                                    # missing or duplicated
            continue
        led_day, led_amount = rows[0]
        if led_amount != amount or abs(led_day - day) > window:
            flagged.add(ref)
    flagged |= set(by_ref)                                      # ledger lines with no statement line
    return flagged


def main():
    statement, ledger, real = generate()
    print("TITLE: Measured: same-day matching vs two-stage reconciliation")
    print(f"{N:,} statement lines for one month; the webhook ledger has {len(ledger):,} rows. "
          f"Injected: {P_DUP:.1%} duplicated webhooks, {P_MISSING:.1%} missing webhooks, "
          f"{P_AMOUNT:.1%} amount mismatches, and {P_LATE:.0%} of transactions recorded a day late "
          f"(harmless). {len(real)} transactions have a real problem. Seeded and deterministic.\n")
    rows, res = [], {}
    for name, fn in (("same-day exact match", same_day_exact), ("two-stage, ±1 day window", two_stage)):
        flagged = fn(statement, ledger)
        found, false_alarms, missed = len(flagged & real), len(flagged - real), len(real - flagged)
        res[name] = (found, false_alarms, missed)
        rows.append([name, len(flagged), found, false_alarms, missed])
    print(table(["Approach", "Exceptions raised", "Real problems found", "False alarms", "Real problems missed"], rows))
    sd, ts = res["same-day exact match"], res["two-stage, ±1 day window"]
    print(f"\nSame-day matching buries the {sd[0]} real problems under {sd[1]} false alarms from "
          f"timing alone. Matching on the provider reference with a one-day window finds all "
          f"{ts[0]} and raises {ts[1]} false alarms. The window here matches the one-day delay injected "
          f"above; size yours from the delays you actually observe between transaction and webhook.")
    check(sd[1] > sd[0], "same-day matching should produce more false alarms than real findings")
    check(ts == (len(real), 0, 0), "two-stage should find every real problem with no false alarms")


if __name__ == "__main__":
    main()
