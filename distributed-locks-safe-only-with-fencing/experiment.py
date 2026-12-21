"""A lease can expire while its holder is paused; fencing tokens catch it.

Workers take a lease-based lock, read a record, do some work, and write it
back. Occasionally a holder stalls (GC pause, VM migration, network hiccup)
longer than the lease. Another worker then gets the lock and writes; when the
first resumes, it writes too. The storage either accepts every write, or
rejects writes carrying an older fencing token than one it has already seen.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, JOBS, LEASE = 19, 5000, 10.0
P_STALL, STALL = 0.02, (5.0, 40.0)        # stall probability and length in seconds


def run(fenced):
    rng = random.Random(SEED)
    lost_updates = stale_rejected = dup_side_effects = 0
    token = 0
    for _ in range(JOBS):
        token += 1
        a_token, work = token, rng.uniform(1.0, 6.0)
        stall = rng.uniform(*STALL) if rng.random() < P_STALL else 0.0
        if work + stall <= LEASE:
            continue                                 # finished inside its lease: no overlap
        # lease expired mid-job: B acquires a newer token, reads, writes
        token += 1
        b_token, highest_seen = token, token
        # A resumes and writes based on the value it read before B's write
        if fenced and a_token < highest_seen:
            stale_rejected += 1
        else:
            lost_updates += 1                        # A overwrites B's update
        dup_side_effects += 1                        # A had already sent its email/webhook
    return lost_updates, stale_rejected, dup_side_effects


def main():
    print("TITLE: Measured: lease expiry with and without fencing tokens")
    print("SCOPE: simulates lock holders and a storage service in one process; the stall "
          "probability, stall lengths and lease time are inputs, not measurements of any lock service.")
    print(f"{JOBS:,} jobs, each holding a {LEASE:.0f}s lease for 1-6s of work; {P_STALL:.0%} of "
          f"holders stall for {STALL[0]:.0f}-{STALL[1]:.0f}s mid-job. Seeded and deterministic.\n")
    rows, res = [], {}
    for name, fenced in (("lease only", False), ("lease + fencing token checked by storage", True)):
        res[name] = run(fenced)
        rows.append([name, *res[name]])
    print(table(["Design", "Lost updates (stale write accepted)", "Stale writes rejected",
                 "Side effects outside storage sent twice"], rows))
    lo, fe = res["lease only"], res["lease + fencing token checked by storage"]
    print(f"\nWithout fencing, every expired lease became a lost update ({lo[0]}). With the storage "
          f"rejecting older tokens, all {fe[1]} stale writes bounced. The last column is what "
          "fencing does not fix: anything the paused holder already did outside the fenced "
          f"storage, such as sending an email, still happened twice ({fe[2]} times).")
    check(lo[0] > 0, "lease-only should lose updates")
    check(fe[0] == 0 and fe[1] == lo[0], "fencing should reject every stale write")
    check(fe[2] > 0, "fencing should not prevent external duplicate side effects")


if __name__ == "__main__":
    main()
