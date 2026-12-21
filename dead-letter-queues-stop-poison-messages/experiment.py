"""Poison messages: retry forever vs retry cap + dead-letter queue.

One worker drains a queue in which a few messages can never succeed and many
fail transiently (succeed on a later attempt). Each attempt costs 10 ms of
worker time; the worker has a fixed 10-minute budget.
"""
import random
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, N, P_POISON, P_TRANSIENT = 9, 50_000, 0.002, 0.05
ATTEMPT_MS, BUDGET_MS, MAX_ATTEMPTS = 10, 10 * 60 * 1000, 5


def messages():
    rng = random.Random(SEED)
    return [("poison" if rng.random() < P_POISON else
             "transient" if rng.random() < P_TRANSIENT else "ok") for _ in range(N)]


def run(policy, msgs):
    rng = random.Random(SEED + 1)
    q = deque((i, kind, 0) for i, kind in enumerate(msgs))
    t = done = poison_attempts = 0
    dlq = []
    while q and t + ATTEMPT_MS <= BUDGET_MS:
        i, kind, attempts = q.popleft()
        t += ATTEMPT_MS
        attempts += 1
        ok = kind == "ok" or (kind == "transient" and rng.random() < 0.5)
        if ok:
            done += 1
            continue
        if kind == "poison":
            poison_attempts += 1
        if policy == "retry in place (head of line)":
            q.appendleft((i, kind, attempts))
        elif policy == "requeue to tail forever" or attempts < MAX_ATTEMPTS:
            q.append((i, kind, attempts))
        else:
            dlq.append(kind)
    good_left = sum(1 for _, k, _ in q if k != "poison")
    return done, good_left, poison_attempts, dlq.count("poison"), dlq.count("transient")


def main():
    msgs = messages()
    poison = msgs.count("poison")
    print("TITLE: Measured: poison messages with and without a dead-letter queue")
    print("SCOPE: simulates one queue worker in a single process; the poison and transient-failure "
          "rates and the per-attempt cost are inputs, not measurements of any queue product.")
    print(f"{N:,} messages; {poison} of them ({P_POISON:.1%}) can never succeed and {P_TRANSIENT:.0%} "
          f"fail transiently (50% success per retry). One worker, {ATTEMPT_MS} ms per attempt, "
          f"{BUDGET_MS // 60000}-minute budget. Seeded and deterministic.\n")
    rows, res = [], {}
    for p in ("retry in place (head of line)", "requeue to tail forever",
              f"max {MAX_ATTEMPTS} attempts, then DLQ"):
        res[p] = run(p, msgs)
        done, left, wasted, dlq_poison, dlq_transient = res[p]
        rows.append([p, done, left, wasted, dlq_poison, dlq_transient])
    print(table(["Policy", "Good messages processed", "Good messages still waiting",
                 "Attempts spent on poison", "Poison in DLQ", "Recoverable messages in DLQ"], rows))
    hol, tail, capped = (res[p] for p in res)
    print(f"\nRetrying in place let the first poison message block the queue: {hol[0]:,} messages "
          f"got through and {hol[1]:,} were stuck behind it. Requeueing to the tail kept traffic "
          f"moving but spent {tail[2]:,} attempts on messages that can never succeed. Capping at "
          f"{MAX_ATTEMPTS} attempts left nothing waiting and parked all {capped[3]} poison messages in "
          f"the DLQ after {capped[2]:,} attempts. The cost: {capped[4]} recoverable messages that "
          "happened to fail five times in a row were parked too, which is why a DLQ needs a redrive "
          "path and an alert, not just a bucket.")
    check(hol[1] > 0, "head-of-line retry should strand good messages")
    check(capped[1] == 0 and capped[3] == poison, "a retry cap + DLQ should clear the queue")
    check(capped[4] > 0, "a retry cap should also dead-letter some recoverable messages")
    check(capped[2] <= poison * MAX_ATTEMPTS, "poison attempts should be bounded by the cap")


if __name__ == "__main__":
    main()
