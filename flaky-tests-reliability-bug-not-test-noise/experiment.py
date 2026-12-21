"""Retrying flaky tests away hides a real race condition.

A suite has a few tests that are flaky for test-only reasons (timing), and one
test that fails intermittently because the production code has a real race.
Three CI policies run the same 300 builds.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, BUILDS = 61, 300
TEST_FLAKES = {f"test_timing_{i}": 0.02 for i in range(8)}     # test-only flakiness
REAL_BUG = ("test_concurrent_refund", 0.03)                    # real race in production code


def run(policy):
    first = random.Random(SEED)                   # first attempts: identical for every policy
    rng = random.Random(SEED + 1)                 # retries
    red = 0
    recorded = {}
    for _ in range(BUILDS):
        failed_build = False
        for name, p in list(TEST_FLAKES.items()) + [REAL_BUG]:
            first_fail = first.random() < p
            if not first_fail:
                continue
            if policy != "retry 2×, discard first-attempt failures":
                recorded[name] = recorded.get(name, 0) + 1     # failure kept for triage
            if policy == "no retries":
                failed_build = True
            elif not all(rng.random() < p for _ in range(2)):
                continue                                       # a retry passed: build stays green
            else:
                failed_build = True
                recorded[name] = recorded.get(name, 0) + 1
        red += failed_build
    return red, recorded.get(REAL_BUG[0], 0), sorted(recorded.items(), key=lambda kv: -kv[1])[:1]


def main():
    print("TITLE: Measured: what retrying flaky tests does to a real race condition")
    print("SCOPE: simulates CI runs of a test suite in one process; the flake rates and the bug's "
          "failure rate are inputs, not measurements of any real suite.")
    print(f"{BUILDS} CI builds. Eight tests fail {list(TEST_FLAKES.values())[0]:.0%} of the time "
          f"for test-only timing reasons; {REAL_BUG[0]} fails {REAL_BUG[1]:.0%} of the time because "
          "of a real race in the code under test. Seeded and deterministic.\n")
    rows, res = [], {}
    for p in ("no retries", "retry 2×, discard first-attempt failures",
              "retry 2× for the gate, record every first-attempt failure"):
        red, seen, top = res[p] = run(p)
        rows.append([p, red, seen, f"{top[0][0]} ({top[0][1]})" if top else "nothing recorded"])
    print(table(["CI policy", "Red builds", "Times the real race was recorded",
                 "Most-failing test in the record"], rows))
    none, hide, track = (res[p] for p in res)
    print(f"\nWithout retries, {none[0]} of {BUILDS} builds went red, mostly from test-only flakes, "
          f"and people learn to click re-run. Retrying and discarding failures turned the build "
          f"green but recorded the real race {hide[1]} times. Retrying for the gate while keeping "
          f"every first-attempt failure kept builds green ({track[0]} red) and recorded the race "
          f"{track[1]} times. Those failures sit in the same record as the timing flakes, so triage "
          "still has to tell them apart, but only this policy keeps the evidence while keeping the "
          "build usable.")
    check(none[0] > 3 * max(track[0], 1), "no-retry CI should be much noisier")
    check(hide[1] == 0 and track[1] > 0, "discarding first failures should hide the real race")


if __name__ == "__main__":
    main()
