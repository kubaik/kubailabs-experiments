"""Asynchronous payment callbacks arrive duplicated and out of order.

Wallet top-ups confirmed by a callback (the STK-push style flow). The callback
stream is generated with a fixed seed: some callbacks are delivered twice, and
some transactions get a late "failed" callback after their "success" one.
Three handlers process the same stream.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

N, SEED = 2000, 7
P_DUPLICATE, P_LATE_CONTRADICTION = 0.06, 0.01
TERMINAL = {"success", "failed"}


def callback_stream():
    rng = random.Random(SEED)
    truth, events = {}, []
    for i in range(N):
        tx = f"chk_{i:05d}"
        ok = rng.random() > 0.1
        truth[tx] = "success" if ok else "failed"
        events.append((rng.random(), tx, truth[tx]))
        if rng.random() < P_DUPLICATE:                       # same callback delivered twice
            events.append((rng.random() + 0.001, tx, truth[tx]))
        if ok and rng.random() < P_LATE_CONTRADICTION:       # stray late callback
            events.append((rng.random() + 1.0, tx, "failed"))
    events.sort()
    return truth, [(tx, st) for _, tx, st in events]


def handle(stream, mode):
    credits, state = {}, {}
    for tx, status in stream:
        if mode == "naive":
            state[tx] = status
            if status == "success":
                credits[tx] = credits.get(tx, 0) + 1
            continue
        if mode == "dedupe by id" and (tx, status) in state:
            continue
        if mode == "state machine" and state.get(tx) in TERMINAL:
            continue                                         # first terminal state wins
        if mode == "dedupe by id":
            state[(tx, status)] = True
            state[tx] = status
        else:
            state[tx] = status
        if status == "success":
            credits[tx] = credits.get(tx, 0) + 1
    return credits, state


def main():
    truth, stream = callback_stream()
    dupes = len(stream) - N
    print("TITLE: Measured: duplicate and contradictory callbacks")
    print(f"{N:,} top-ups, {len(stream):,} callbacks delivered ({dupes} more than transactions): "
          f"{P_DUPLICATE:.0%} of callbacks repeated and {P_LATE_CONTRADICTION:.0%} of successful "
          "transactions followed by a stray late \"failed\" callback. Seeded and deterministic.\n")
    rows, res = [], {}
    for mode in ("naive", "dedupe by id", "state machine"):
        credits, state = handle(stream, mode)
        double = sum(1 for n in credits.values() if n > 1)
        wrong = sum(1 for tx, st in truth.items() if state.get(tx) != st)
        res[mode] = (double, wrong)
        rows.append([mode, double, wrong, sum(credits.values())])
    print(table(["Handler", "Wallets credited twice", "Final status wrong", "Credits issued"], rows))
    print(f"\nDeduplicating on the transaction id stops double credits but still lets a late "
          f"contradictory callback overwrite a settled transaction ({res['dedupe by id'][1]} wrong). "
          "Treating the first terminal status as final fixes both.")
    check(res["naive"][0] > 0, "naive handler should double-credit")
    check(res["dedupe by id"][0] == 0, "dedupe should stop double credits")
    check(res["dedupe by id"][1] > 0, "dedupe alone should still mis-state some transactions")
    check(res["state machine"] == (0, 0), "terminal-state machine should be fully correct")


if __name__ == "__main__":
    main()
