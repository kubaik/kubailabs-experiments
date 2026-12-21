"""A burst of serverless invocations against Postgres: direct, pooler, multiplexer.

Hundreds of functions start at once, each opening a connection and running a
short query. The database allows a fixed number of connections. Each design
pays a different connection cost from the function's point of view.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, BURST, MAX_CONN, BURST_MS = 59, 600, 100, 200
QUERY_MS, FUNCTION_MS = (5, 25), (300, 900)       # query time; whole function run
COST_MS = {"direct to Postgres": 45,                    # TCP + TLS + auth + backend start (input)
           "transaction pooler in front": 25,          # TCP + TLS + auth to the pooler (input)
           "HTTP/WebSocket multiplexer": 8}            # reuses a warm channel (input)


def run(design):
    rng = random.Random(SEED)
    arrivals = sorted(rng.uniform(0, BURST_MS) for _ in range(BURST))
    jobs = [(t, rng.uniform(*QUERY_MS), rng.uniform(*FUNCTION_MS)) for t in arrivals]
    free_at, rejected, latency = [0.0] * MAX_CONN, 0, []
    for t, q, life in jobs:
        connect = COST_MS[design]
        if design == "direct to Postgres":
            # the function holds its own server connection for its whole lifetime
            slot = next((i for i in range(MAX_CONN) if free_at[i] <= t), None)
            if slot is None:
                rejected += 1                          # "too many connections"
                continue
            free_at[slot] = t + connect + life
            latency.append(connect + q)
            continue
        # pooler / multiplexer: a server connection is held only for the query (transaction mode)
        slot = min(range(MAX_CONN), key=lambda i: free_at[i])
        start = max(t + connect, free_at[slot])        # queue for a server connection
        free_at[slot] = start + q
        latency.append(start + q - t)
    latency.sort()
    return rejected, latency[len(latency) // 2], latency[int(len(latency) * 0.95)]


def main():
    print("TITLE: Measured: a serverless burst against a 100-connection database")
    print("SCOPE: simulates connection setup and queueing in one process; the connection costs, "
          "query times and connection limit are inputs, not measurements of Postgres or any pooler.")
    print(f"{BURST} function invocations arrive within {BURST_MS} ms; Postgres allows {MAX_CONN} "
          f"connections; each function runs {FUNCTION_MS[0]}-{FUNCTION_MS[1]} ms and its query takes "
          f"{QUERY_MS[0]}-{QUERY_MS[1]} ms. Connected directly, a function keeps its connection for its "
          "whole run; through a pooler, a server connection is used only for the query. Connection cost as seen by the "
          "function: " + ", ".join(f"{k} {v} ms" for k, v in COST_MS.items()) + ". Seeded and deterministic.\n")
    rows, res = [], {}
    for d in COST_MS:
        res[d] = run(d)
        rej, p50, p95 = res[d]
        rows.append([d, rej, f"{p50:.0f} ms", f"{p95:.0f} ms"])
    print(table(["Design", "Invocations rejected", "p50 latency", "p95 latency"], rows))
    direct, pooler, mux = (res[d] for d in COST_MS)
    print(f"\nGoing direct, {direct[0]} of {BURST} invocations hit the connection limit, because each "
          f"function held a connection for its whole run. A transaction pooler removed every "
          f"rejection by sharing {MAX_CONN} server connections across all {BURST} functions. It did not "
          f"remove the cost of each cold function opening its own connection: with the connection "
          f"costs assumed here, p50 was {pooler[1]:.0f} ms through the pooler versus {mux[1]:.0f} ms "
          "over a reused channel. The pooler protects the database; the function's latency depends "
          "on what it reconnects to.")
    check(direct[0] > 0 and pooler[0] == 0 and mux[0] == 0, "a pooler should remove connection-limit rejections")
    check(pooler[1] >= COST_MS["transaction pooler in front"],
          "pooler latency cannot fall below the per-invocation connect cost")


if __name__ == "__main__":
    main()
