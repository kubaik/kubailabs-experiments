"""Recovering from a mass Spot eviction: restart policy and checkpointing.

A capacity pool reclaims hundreds of instances at once. Every interrupted job
must restart, and each restart hits a shared dependency (queue, database,
artifact store) that can admit a limited number of restarts per second.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, JOBS, ADMIT_PER_S = 53, 400, 20
JOB_MIN, CHECKPOINT_MIN = 60.0, 10.0


def run(policy):
    rng = random.Random(SEED)
    progress = [rng.uniform(5, JOB_MIN - 5) for _ in range(JOBS)]     # minutes done at eviction
    lost = sum(p if "checkpoint" not in policy else p % CHECKPOINT_MIN for p in progress)
    nxt = [0.0 if policy.startswith("immediate") else rng.uniform(0, 30) for _ in range(JOBS)]
    attempts = [0] * JOBS
    started, t, rejected, peak = set(), 0.0, 0, 0
    while len(started) < JOBS and t < 3600:
        due = [j for j in range(JOBS) if j not in started and nxt[j] <= t]
        peak = max(peak, len(due))
        for k, j in enumerate(due):
            if k < ADMIT_PER_S:
                started.add(j)
                continue
            rejected += 1
            attempts[j] += 1
            nxt[j] = t + (1.0 if policy.startswith("immediate") else
                          rng.uniform(0, min(60.0, 2 ** attempts[j])))
        t += 1.0
    return peak, rejected, t, lost / 60


def main():
    print("TITLE: Measured: restarting 400 jobs after a mass Spot eviction")
    print("SCOPE: simulates a fleet-wide eviction and a shared dependency in one process; the job "
          "length, eviction timing and admission rate are inputs, not measurements of any cloud provider.")
    print(f"{JOBS} one-hour jobs are evicted at the same moment, each somewhere between 5 and 55 "
          f"minutes in. The shared dependency admits {ADMIT_PER_S} restarts per second and rejects "
          "the rest. Seeded and deterministic.\n")
    rows, res = [], {}
    for p in ("immediate restart, retry every 1s", "jittered start + jittered backoff",
              "jittered backoff + checkpoint every 10 min"):
        peak, rej, done_at, lost_h = res[p] = run(p)
        rows.append([p, peak, rej, f"{done_at:.0f}s", f"{lost_h:.0f} h"])
    print(table(["Policy", "Peak restart attempts in one second", "Restarts rejected",
                 "Time until all jobs restarted", "Compute lost to the eviction"], rows))
    imm, jit, cp = (res[p] for p in res)
    print(f"\nRestarting immediately sent {imm[0]} restart attempts into a dependency that admits "
          f"{ADMIT_PER_S} a second and collected {imm[1]:,} rejections. Jitter spread the restarts "
          f"out (only {jit[1]} rejected) at the price of a slightly longer recovery. Neither changes "
          f"how much work was thrown away ({imm[3]:.0f} compute-hours); checkpointing every "
          f"{CHECKPOINT_MIN:.0f} minutes cut that to {cp[3]:.0f}.")
    check(imm[1] > 5 * max(jit[1], 1), "jitter should cut restart rejections sharply")
    check(cp[3] < imm[3] / 3, "checkpointing should cut lost compute")


if __name__ == "__main__":
    main()
