"""What idempotency keys fix, and three things a naive implementation misses.

Payment requests carry an idempotency key. Clients misbehave in realistic
ways: double-clicks send the same request twice milliseconds apart, some
retries arrive after the stored key has expired, and a client bug reuses a key
for a different amount. Four server implementations handle the same traffic.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, N = 29, 20_000
P_DOUBLE_CLICK, P_LATE_RETRY, P_KEY_REUSE = 0.03, 0.01, 0.005
RACE_WINDOW_MS = 40                       # time between "check key" and "store key" when not atomic
LATE_RETRY_H = (25, 72)                   # hours after the original request


def traffic():
    rng = random.Random(SEED)
    events = []
    for i in range(N):
        key, amount = f"k{i}", rng.randint(100, 90_000)
        events.append((i, key, amount, "original", 0.0))
        if rng.random() < P_DOUBLE_CLICK:
            events.append((i, key, amount, "double click", rng.uniform(0, 200) / 1000 / 3600))
        if rng.random() < P_LATE_RETRY:
            events.append((i, key, amount, "late retry", rng.uniform(*LATE_RETRY_H)))
        if rng.random() < P_KEY_REUSE:
            events.append((i, key, amount + 500, "key reused, new amount", rng.uniform(0.1, 5)))
    return events


def run(atomic, fingerprint, retention_h, events):
    store = {}                                # key -> (amount, stored_at_hours)
    double = wrong = 0
    executed = {}
    for i, key, amount, kind, at in events:
        hit = store.get(key)
        if hit and at - hit[1] > retention_h:
            hit = None                        # key expired
        if kind == "double click" and not atomic and at * 3600 * 1000 < RACE_WINDOW_MS:
            hit = None                        # both requests passed the check before either stored
        if hit is None:
            executed[i] = executed.get(i, 0) + 1
            if kind != "key reused, new amount":
                store[key] = (amount, at)
            continue
        if hit[0] != amount and not fingerprint:
            wrong += 1                        # replayed the old response for a different payment
    double = sum(1 for n in executed.values() if n > 1)
    return double, wrong


def main():
    events = traffic()
    print("TITLE: Measured: idempotency keys under double-clicks, late retries and key reuse")
    print("SCOPE: simulates an idempotency store in one process; the client behaviour rates, the "
          "non-atomic race window and the retry delays are inputs, not measurements of any API.")
    print(f"{N:,} payment requests: {P_DOUBLE_CLICK:.0%} double-clicked (0-200 ms apart), "
          f"{P_LATE_RETRY:.0%} retried {LATE_RETRY_H[0]}-{LATE_RETRY_H[1]} hours later, and "
          f"{P_KEY_REUSE:.1%} reusing their key for a different amount. Seeded and deterministic.\n")
    rows, res = [], {}
    for name, atomic, fp, ret in (("check-then-store, 24h retention", False, False, 24),
                                  ("atomic insert, 24h retention", True, False, 24),
                                  ("atomic + payload fingerprint, 24h", True, True, 24),
                                  ("atomic + fingerprint, 7-day retention", True, True, 24 * 7)):
        res[name] = run(atomic, fp, ret, events)
        rows.append([name, *res[name]])
    print(table(["Implementation", "Payments executed twice", "Old response replayed for a different amount"], rows))
    a, b, c, d = (res[k] for k in res)
    print(f"\nA check-then-store implementation let {a[0] - b[0]} double-clicks race through. An atomic "
          f"insert closed the race but still replayed a stale response {b[1]} times when a key was "
          "reused for a different amount; fingerprinting the payload turns those into errors. The "
          f"remaining {c[0]} duplicates are retries that arrived after the key expired, which only "
          "a retention window longer than your clients' retry horizon removes.")
    check(a[0] > b[0], "atomic insert should remove the double-click race")
    check(b[1] > 0 and c[1] == 0, "fingerprinting should stop wrong replays")
    check(c[0] > 0 and d[0] == 0, "longer retention should remove late-retry duplicates")


if __name__ == "__main__":
    main()
