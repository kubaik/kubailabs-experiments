"""Read-your-own-writes against a lagging replica, by routing strategy.

Users write something and read it back shortly after. Replica lag is usually
small but has a long tail and occasional spikes.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, N = 47, 20_000
P_SPIKE, SPIKE_S = 0.02, (2.0, 15.0)        # share of time the replica is far behind


def sessions():
    rng = random.Random(SEED)
    out = []
    for _ in range(N):
        lag = rng.uniform(*SPIKE_S) if rng.random() < P_SPIKE else rng.lognormvariate(-3.2, 0.8)
        gap = rng.lognormvariate(-0.7, 1.0)       # seconds between the write and the read-back
        out.append((lag, gap))
    return out


def route(strategy, lag, gap):
    """Returns (stale, went_to_primary, extra_wait_s)."""
    if strategy == "all reads to replica":
        return gap < lag, False, 0.0
    if strategy == "primary for 1s after a write":
        return (False, True, 0.0) if gap < 1.0 else (gap < lag, False, 0.0)
    # wait for the replica to replay the write's log position, up to 0.5s, then use the primary
    if lag <= gap:
        return False, False, 0.0
    wait = lag - gap
    return (False, False, wait) if wait <= 0.5 else (False, True, 0.5)


def main():
    data = sessions()
    print("TITLE: Measured: stale reads after a write, by read routing")
    print("SCOPE: simulates replica lag and user read-back timing in one process; the lag "
          "distribution, spike frequency and read-back delays are inputs, not measurements of any database.")
    print(f"{N:,} write-then-read sessions. Replica lag is typically tens of milliseconds, but "
          f"{P_SPIKE:.0%} of the time it is {SPIKE_S[0]:.0f}-{SPIKE_S[1]:.0f}s behind. Users read back "
          "after a median of about half a second. Seeded and deterministic.\n")
    rows, res = [], {}
    for s in ("all reads to replica", "primary for 1s after a write",
              "wait for replica to reach the write (≤0.5s), else primary"):
        out = [route(s, lag, gap) for lag, gap in data]
        stale = sum(o[0] for o in out)
        primary = sum(o[1] for o in out)
        wait = sum(o[2] for o in out) / N * 1000
        res[s] = (stale, primary)
        rows.append([s, stale, f"{primary / N:.1%}", f"{wait:.1f} ms"])
    print(table(["Routing", "Users who saw their own write missing", "Reads sent to primary",
                 "Average added wait"], rows))
    rep, pin, lsn = (res[s] for s in res)
    print(f"\nSending every read to the replica showed {rep[0]} users a page without the change they "
          f"had just made, almost all during lag spikes. Pinning to the primary for a second after a "
          f"write still missed {pin[0]}: the spikes last longer than the pin. Waiting for the replica "
          "to catch up to the write's log position, with a primary fallback, removed them all.")
    check(rep[0] > 0 and pin[0] > 0, "replica reads and time-based pinning should both show stale reads")
    check(lsn[0] == 0, "log-position-aware routing should show none")


if __name__ == "__main__":
    main()
