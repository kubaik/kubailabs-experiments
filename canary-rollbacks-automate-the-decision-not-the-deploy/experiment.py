"""Automated canary analysis: the same threshold rule at different sample-size floors.

Deploys are mostly good; some raise the error rate from 1.0% to 1.5%. The
canary sees a slice of traffic; the baseline error rate is known precisely.
"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, DEPLOYS, P_BAD = 67, 2000, 0.10
BASE, BAD = 0.010, 0.015


def binom(rng, n, p):
    # normal approximation is plenty for these n; deterministic given the rng
    return max(0, round(rng.gauss(n * p, math.sqrt(n * p * (1 - p)))))


def decide(rule, errors, n):
    return errors / n > BASE * 1.2


def run(rule, n):
    rng = random.Random(SEED)
    false_rb = missed = 0
    for _ in range(DEPLOYS):
        bad = rng.random() < P_BAD
        errors = binom(rng, n, BAD if bad else BASE)
        rb = decide(rule, errors, n)
        false_rb += (rb and not bad)
        missed += (bad and not rb)
    return false_rb, missed


def main():
    good = round(DEPLOYS * (1 - P_BAD))
    print("TITLE: Measured: canary rollback rules, false alarms and misses")
    print("SCOPE: simulates canary error counts in one process; the deploy mix, error rates and "
          "canary sample sizes are inputs, not measurements of any rollout tool.")
    print(f"{DEPLOYS:,} deploys, {P_BAD:.0%} of them bad (error rate {BASE:.1%} → {BAD:.1%}). The rule "
          "decides from the canary's request count alone. Seeded and deterministic.\n")
    rows, res = [], {}
    for n in (1000, 5000, 20000):
        name = f"error rate > 1.2× baseline, {n:,}-request floor"
        res[name] = run("threshold", n)
        rows.append([name, res[name][0], res[name][1]])
    print(table(["Rule", "Good deploys rolled back", "Bad deploys that passed"], rows))
    small, mid, big = (res[k] for k in res)
    print(f"\nThe same relative threshold behaves completely differently by sample size. With 1,000 "
          f"requests the canary cannot tell a 1.5% error rate from noise: {small[0]} good deploys were "
          f"rolled back and {small[1]} bad ones passed, which is how teams learn to ignore the "
          f"analyzer. A 5,000-request floor cut that to {mid[0]} and {mid[1]}; 20,000 to {big[0]} "
          "and {}. The floor, not the threshold, decides whether the canary has any power.".format(big[1]))
    check(small[0] + small[1] > 10 * (big[0] + big[1] + 1), "1,000 requests should be badly underpowered")
    check(small[0] + small[1] > mid[0] + mid[1] > big[0] + big[1], "errors should fall as the floor rises")


if __name__ == "__main__":
    main()
