"""Retries without idempotency keys double-charge customers; with keys they don't.

1,000 checkouts against a mock provider that sometimes rate-limits, sometimes
returns 5xx before committing, and sometimes times out AFTER committing.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import MockProvider, RateLimited, ServerError, SimClock, Timeout, check, table

N, SEED = 1000, 20261221
RATES = dict(p_429=0.02, p_5xx=0.03, p_timeout_after_commit=0.05)


def run(strategy: str):
    clock = SimClock()
    api = MockProvider(SEED, clock=clock, **RATES)
    failed = 0
    failed_accts = set()
    for i in range(N):
        acct, key = f"cust_{i}", f"order_{i}"
        attempts = 1 if strategy == "no retry" else 4
        for a in range(attempts):
            try:
                api.charge(acct, 1500, idempotency_key=key if strategy.startswith("retry + key") else None)
                break
            except RateLimited as e:
                clock.sleep(e.retry_after if "backoff" in strategy else 0)
            except (ServerError, Timeout):
                clock.sleep(0.5 * 2 ** a if "backoff" in strategy else 0)
        else:
            failed += 1
            failed_accts.add(acct)
    per = api.charges_per_account()
    doubled = sum(1 for n in per.values() if n > 1)
    # customer saw an error although the provider took the money
    charged_but_failed = sum(1 for a in failed_accts if per.get(a, 0) > 0)
    return dict(doubled=doubled, failed=failed, calls=api.calls, charges=len(api.charges),
                extra_charges=len(api.charges) - len(per), charged_but_failed=charged_but_failed)


def main():
    print("TITLE: Measured: what retries do to duplicate charges")
    rows, res = [], {}
    for s in ("no retry", "naive retry (no key)", "retry + key + backoff"):
        r = res[s] = run(s)
        rows.append([s, r["failed"], r["charged_but_failed"], r["doubled"], r["extra_charges"], r["calls"]])
    print(f"{N:,} checkouts against a local mock payment API configured to rate-limit "
          f"{RATES['p_429']:.0%} of calls, return a 5xx before charging {RATES['p_5xx']:.0%}, "
          f"and time out after charging {RATES['p_timeout_after_commit']:.0%}. Seeded, so every run "
          "prints the same numbers.\n")
    print(table(["Strategy", "Checkouts failed", "…of which actually charged", "Customers charged twice+",
                 "Extra charges", "API calls"], rows))
    nr, naive, safe = res["no retry"], res["naive retry (no key)"], res["retry + key + backoff"]
    print(f"\nWith no retry, {nr['charged_but_failed']} of the {nr['failed']} failed checkouts had in fact been "
          f"charged: the customer saw an error but was charged anyway. "
          f"Retrying cut failed checkouts from {nr['failed']} to {safe['failed']}. Without an idempotency "
          f"key the same retries charged {naive['doubled']} customers more than once; with the key the "
          f"provider replayed the original charge and nobody was charged twice.")
    check(nr["charged_but_failed"] > 0, "timeouts after commit should leave charged-but-failed checkouts")
    check(naive["doubled"] > 0, "naive retries should double-charge some customers")
    check(safe["doubled"] == 0, "idempotency keys should prevent double charges")
    check(safe["failed"] < nr["failed"], "retries should reduce failed checkouts")


if __name__ == "__main__":
    main()
