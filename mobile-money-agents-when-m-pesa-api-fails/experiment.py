"""Pending is not failed: timeouts, lost callbacks and status polling.

Each payment request is accepted as "pending" and settles later; the final
result arrives by callback. Settlement times have a long tail, and some
callbacks never arrive. Three client strategies handle the same payments.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, N = 23, 3000
P_LOST_CALLBACK, TIMEOUT = 0.03, 60.0          # seconds the client waits before "giving up"


def payments():
    rng = random.Random(SEED)
    out = []
    for _ in range(N):
        settle = rng.lognormvariate(2.5, 0.9)      # median ~12s, long tail past a minute
        ok = rng.random() > 0.08
        lost = rng.random() < P_LOST_CALLBACK
        out.append((settle, ok, lost))
    return out


def run(strategy, data):
    rng = random.Random(SEED + 1)
    duplicates = orphans = queries = 0
    for settle, ok, lost in data:
        if strategy == "timeout = failed, resubmit":
            if (lost or settle > TIMEOUT) and ok and rng.random() > 0.08:
                duplicates += 1                        # original went through, and so did the resubmission
            continue
        if strategy == "wait for callback only":
            if lost:
                orphans += 1                           # never learns the outcome
            continue
        # callback + status query with backoff, never resubmit
        if lost or settle > TIMEOUT:
            t, delay = TIMEOUT, 5.0
            while True:
                queries += 1
                if t >= settle:
                    break                              # query returns the terminal state
                t += delay
                delay = min(delay * 2, 300.0)
    return duplicates, orphans, queries


def main():
    data = payments()
    late = sum(1 for s, _, _ in data if s > TIMEOUT)
    print("TITLE: Measured: handling pending mobile-money payments")
    print(f"{N:,} payment requests accepted as pending. Settlement times follow a long-tailed "
          f"distribution ({late} of them, {late / N:.1%}, settle after the client's {TIMEOUT:.0f}s "
          f"wait) and {P_LOST_CALLBACK:.0%} of callbacks never arrive. Seeded and deterministic.\n")
    rows, res = [], {}
    for s in ("timeout = failed, resubmit", "wait for callback only", "callback + status query, no resubmit"):
        res[s] = run(s, data)
        rows.append([s, *res[s]])
    print(table(["Strategy", "Customers charged twice", "Outcome never known", "Status queries made"], rows))
    a, b, c = (res[s] for s in ("timeout = failed, resubmit", "wait for callback only",
                                "callback + status query, no resubmit"))
    print(f"\nTreating a slow or silent payment as failed and resubmitting charged {a[0]} customers "
          f"twice. Waiting only for callbacks left {b[1]} payments in limbo. Querying status with "
          f"backoff for anything still pending after {TIMEOUT:.0f}s resolved every payment with no "
          f"duplicates, at a cost of {c[2]:,} status queries.")
    check(a[0] > 0 and b[1] > 0, "both shortcuts should fail on this data")
    check(c[0] == 0 and c[1] == 0, "status querying should resolve every payment exactly once")


if __name__ == "__main__":
    main()
