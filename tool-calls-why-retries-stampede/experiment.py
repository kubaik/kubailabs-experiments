"""Retry storms after a tool API outage, by retry policy.

Hundreds of agent workers call one tool API that serves 100 requests per
second and rejects the excess (429). The API is down for 30 seconds. Each
worker retries a failed call according to its policy, then continues its
normal work.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, CLIENTS, CAPACITY, THINK = 37, 500, 100, 4.0      # req/s served; seconds between calls
OUT_FROM, OUT_TO, END, TICK = 20.0, 50.0, 150.0, 0.1


def run(policy):
    rng = random.Random(SEED)
    nxt = [rng.uniform(0, THINK) for _ in range(CLIENTS)]
    fails = [0] * CLIENTS
    per_second, rejected_after, tokens = {}, 0, CAPACITY * 0.9
    t = 0.0
    while t < END:
        due = [c for c in range(CLIENTS) if nxt[c] <= t]
        rng.shuffle(due)
        if policy == "backoff + jitter + shared token bucket":
            tokens = min(CAPACITY * 0.9, tokens + CAPACITY * 0.9 * TICK)
            allowed, held = due[:int(tokens)], due[int(tokens):]
            tokens -= len(allowed)
            for c in held:
                nxt[c] = t + TICK                          # wait locally; no request sent
            due = allowed
        sec = int(t)
        for c in due:
            per_second[sec] = per_second.get(sec, 0) + 1
            served = per_second[sec] <= CAPACITY and not (OUT_FROM <= t < OUT_TO)
            if served:
                fails[c] = 0
                nxt[c] = t + rng.uniform(0.5, 1.5) * THINK
                continue
            if t >= OUT_TO:
                rejected_after += 1
            fails[c] += 1
            if policy == "fixed 1s retry":
                delay = 1.0
            else:
                delay = min(30.0, 0.5 * 2 ** fails[c])
                if policy != "exponential backoff, no jitter":
                    delay = rng.uniform(0, delay)
            nxt[c] = t + delay
        t = round(t + TICK, 6)
    after = [n for s, n in per_second.items() if s >= OUT_TO]
    recovered = next((s for s in range(int(OUT_TO), int(END) - 5)
                      if all(per_second.get(x, 0) <= CAPACITY for x in range(s, s + 5))), None)
    return max(after), rejected_after, (recovered - OUT_TO) if recovered is not None else None


def main():
    print("TITLE: Measured: retry storms after a 30-second tool outage")
    print("SCOPE: simulates agent workers and a rate-limited tool API in one process; the worker "
          "count, capacity, call rate and outage length are inputs, not measurements of any real API.")
    print(f"{CLIENTS} workers each calling a tool every ~{THINK:.0f}s (about {CLIENTS / THINK:.0f} req/s "
          f"normally) against an API that serves {CAPACITY} req/s and rejects the rest. The API is "
          f"down from t={OUT_FROM:.0f}s to t={OUT_TO:.0f}s. Seeded and deterministic.\n")
    rows, res = [], {}
    for p in ("fixed 1s retry", "exponential backoff, no jitter", "exponential backoff + full jitter",
              "backoff + jitter + shared token bucket"):
        peak, rejected, rec = res[p] = run(p)
        rows.append([p, peak, rejected, "not within run" if rec is None else f"{rec:.0f}s"])
    print(table(["Retry policy", "Peak req/s after recovery", "Requests rejected after recovery",
                 "Time until load ≤ capacity for 5s"], rows))
    fixed, expo, jit, bucket = (res[p] for p in res)
    print(f"\nWhen the API came back, fixed-interval retries hit it with {fixed[0]} req/s against a "
          f"capacity of {CAPACITY} and never settled. Per-client exponential backoff still produced "
          f"{expo[1]:,} rejections without jitter (returning in waves that kept load over capacity "
          f"through the end of the run) and {jit[1]:,} with full jitter, which retries sooner on "
          f"average. Neither fixes a fan-out workload on its own. A token bucket shared by the "
          f"whole fleet capped load at {bucket[0]} req/s and left {bucket[1]} rejections.")
    check(fixed[0] > CAPACITY * 2, "fixed retries should stampede the recovered API")
    check(min(expo[1], jit[1]) > 20 * max(bucket[1], 1),
          "per-client backoff should reject far more than a shared token bucket")
    check(bucket[1] < 100, "a shared token bucket should keep rejections near zero")


if __name__ == "__main__":
    main()
