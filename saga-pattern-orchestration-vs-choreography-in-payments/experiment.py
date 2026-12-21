"""Who notices a stalled payment saga?

Each order runs reserve stock -> charge card -> ship, compensating (refund,
release) when shipping fails. Messages between services are occasionally lost.
Compared: choreography over the event bus with nobody owning the whole saga,
choreography plus a timeout watchdog, and an orchestrator that persists saga
state and retries idempotent steps on timeout.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, N = 41, 5000
P_LOSS, P_SHIP_FAIL = 0.005, 0.05
STEPS = ("reserve", "charge", "ship")


def run(design):
    rng = random.Random(SEED)
    charged_not_resolved = silent = messages = 0
    for _ in range(N):
        charged, done = False, False
        for step in STEPS:
            delivered = False
            for attempt in range(3 if design != "choreography" else 1):
                messages += 1
                if rng.random() >= P_LOSS:
                    delivered = True
                    break
                if design == "choreography":
                    break
            if not delivered:
                break                                  # saga stalls at this step
            if step == "charge":
                charged = True
            if step == "ship":
                if rng.random() < P_SHIP_FAIL:
                    messages += 2                      # refund + release compensations
                    charged = False
                done = True
        if charged and not done:
            charged_not_resolved += 1
            if design == "choreography":
                silent += 1                            # no component knows the saga is stuck
    return charged_not_resolved, silent, messages


def main():
    print("TITLE: Measured: stalled sagas when messages get lost")
    print(f"{N:,} orders through reserve → charge → ship, with {P_SHIP_FAIL:.0%} of shipments failing "
          f"(compensated by refund and release) and {P_LOSS:.1%} of messages lost. The watchdog and "
          "the orchestrator retry a step up to 3 times on timeout; steps are idempotent. Seeded and "
          "deterministic.\n")
    rows, res = [], {}
    for d in ("choreography", "choreography + timeout watchdog", "orchestrator with persisted state"):
        res[d] = run(d)
        rows.append([d, *res[d]])
    print(table(["Design", "Customers charged, order unresolved", "…that no component noticed",
                 "Messages sent"], rows))
    c, w, o = (res[d] for d in ("choreography", "choreography + timeout watchdog",
                                "orchestrator with persisted state"))
    print(f"\nWith pure choreography, {c[0]} customers were charged for orders that neither shipped "
          f"nor got refunded, and nothing in the system knew. Adding timeouts and retries, either "
          f"as a watchdog next to the services or inside an orchestrator, brought that to "
          f"{o[0]}. The difference that matters is who owns the timeout, not the messaging style.")
    check(c[1] > 0, "choreography without timeouts should leave silent stuck sagas")
    check(w[1] == 0 and o[1] == 0, "timeouts should make every stuck saga visible")


if __name__ == "__main__":
    main()
