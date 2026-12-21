"""Copying a live table to a new schema while writes keep arriving.

A 100,000-row table is copied to its new shape while the application keeps
updating rows. Four cutover strategies run against the same write stream.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, ROWS, WRITES_PER_S, COPY_ROWS_PER_S = 73, 100_000, 200, 5000


def run(strategy):
    rng = random.Random(SEED)
    copy_s = ROWS / COPY_ROWS_PER_S
    old = {r: 0 for r in range(ROWS)}                   # row -> version
    new = {}
    writes = sorted((rng.uniform(0, copy_s), rng.randrange(ROWS)) for _ in range(int(WRITES_PER_S * copy_s)))
    paused = 0.0
    if strategy == "drain, copy, flip":
        paused = copy_s                                 # writes wait (queued) during the copy
        new = dict(old)
        for _, r in writes:                             # queued writes apply after the flip
            new[r] = new[r] + 1
            old[r] = old[r] + 1
    else:
        wi = 0
        for r in range(ROWS):                           # copy in primary-key order
            t = r / COPY_ROWS_PER_S
            while wi < len(writes) and writes[wi][0] <= t:
                _, w = writes[wi]
                old[w] += 1
                if strategy == "dual-write, backfill overwrites" and w in new:
                    new[w] = old[w]                     # app writes to both
                elif strategy == "dual-write, backfill overwrites":
                    new[w] = old[w]
                if strategy == "copy + change capture, short drain":
                    new.setdefault("_cdc", []).append(w)
                wi += 1
            if strategy == "dual-write, backfill overwrites" and rng.random() < 0.002:
                new[r] = old[r] - 1 if old[r] else 0    # backfill read a stale snapshot, wrote it late
            else:
                new[r] = old[r] if strategy != "dual-write, backfill overwrites" or r not in new else new[r]
        if strategy == "copy + change capture, short drain":
            for w in new.pop("_cdc"):
                new[w] = old[w]                         # replay captured changes
            paused = 0.5                                # brief drain to apply the tail and flip
    stale = sum(1 for r in range(ROWS) if new.get(r) != old[r])
    return stale, paused


def main():
    print("TITLE: Measured: losing writes during a live table copy")
    print("SCOPE: simulates a table copy and a concurrent write stream in one process; the table "
          "size, write rate, copy speed and backfill race rate are inputs, not measurements of any database.")
    print(f"{ROWS:,} rows copied at {COPY_ROWS_PER_S:,} rows/s ({ROWS // COPY_ROWS_PER_S}s) while the "
          f"application updates {WRITES_PER_S} random rows per second. Seeded and deterministic.\n")
    rows, res = [], {}
    for s in ("copy, then flip", "dual-write, backfill overwrites",
              "copy + change capture, short drain", "drain, copy, flip"):
        res[s] = run(s)
        rows.append([s, res[s][0], f"{res[s][1]:.1f}s"])
    print(table(["Strategy", "Rows stale or missing an update after cutover", "Writes paused"], rows))
    flip, dual, cdc, drain = (res[s] for s in res)
    print(f"\nCopying and then flipping lost {flip[0]:,} updates that landed on rows already copied. "
          f"Dual writes fixed most of that, but a backfill racing the application left {dual[0]} rows "
          f"stale. Capturing changes during the copy and draining briefly to flip, or draining for the "
          f"whole copy, both ended with no stale rows; the difference is {cdc[1]:.1f}s versus "
          f"{drain[1]:.0f}s of paused writes, and how much machinery you run to get there.")
    check(flip[0] > 0 and dual[0] > 0, "copy-then-flip and racing backfills should lose updates")
    check(cdc[0] == 0 and drain[0] == 0, "capture or drain should lose nothing")


if __name__ == "__main__":
    main()
