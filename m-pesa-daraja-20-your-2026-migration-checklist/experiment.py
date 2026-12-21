"""OAuth access-token handling: per-request vs cached vs cached with a refresh margin.

Eight hours of traffic against a mock API whose access tokens expire after
TOKEN_TTL seconds (read the real value from `expires_in` in the provider's token
response). Requests take time in flight, so a token that is valid when the
request leaves can be expired when it arrives.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, HOURS, TOKEN_TTL, MARGIN = 11, 8, 3600, 60
MEAN_GAP, IN_FLIGHT = 2.0, (0.2, 1.5)      # seconds between requests, one-way latency range


def schedule():
    """Same request times for every strategy."""
    rng, t, out = random.Random(SEED), 0.0, []
    while t < HOURS * 3600:
        t += rng.expovariate(1 / MEAN_GAP)
        out.append(t)
    return out


def simulate(strategy, times):
    rng = random.Random(SEED + 1)
    token_exp, token_calls, unauthorized, added = -1.0, 0, 0, 0.0
    for t in times:
        need_new = (strategy == "new token per request" or t >= token_exp or
                    (strategy == "cache + refresh margin" and t >= token_exp - MARGIN))
        if need_new:
            rtt = rng.uniform(*IN_FLIGHT) * 2          # round trip to the token endpoint
            token_calls += 1
            added += rtt
            t += rtt
            token_exp = t + TOKEN_TTL
        arrival = t + rng.uniform(*IN_FLIGHT)
        if arrival >= token_exp:                       # expired in flight -> 401, refetch, retry
            unauthorized += 1
            token_calls += 1
            retry = rng.uniform(*IN_FLIGHT) * 2 + (arrival - t) * 2
            added += retry
            token_exp = arrival + retry + TOKEN_TTL
    return len(times), token_calls, unauthorized, added


def main():
    print("TITLE: Measured: access-token caching and the expiry boundary")
    print(f"{HOURS} hours of traffic (one request every {MEAN_GAP:.0f}s on average, "
          f"{IN_FLIGHT[0]}-{IN_FLIGHT[1]}s in flight) against a mock API with a {TOKEN_TTL}s token "
          f"lifetime. Seeded and deterministic.\n")
    rows, res, times = [], {}, schedule()
    for s in ("new token per request", "cache until expiry", "cache + refresh margin"):
        req, calls, unauth, added = res[s] = simulate(s, times)
        rows.append([s, req, calls, unauth, round(added / 60, 1)])
    print(table(["Strategy", "API requests", "Token requests", "401s from expired tokens",
                 "Latency added by token handling (min, total)"], rows))
    print(f"\nCaching cuts token requests from {res['new token per request'][1]:,} to "
          f"{res['cache + refresh margin'][1]:,}. Caching right up to `expires_in` still produced "
          f"{res['cache until expiry'][2]} requests that left with a valid token and arrived with an "
          f"expired one; refreshing {MARGIN}s early removed all of them.")
    check(res["cache until expiry"][2] > 0, "caching to the exact expiry should cause in-flight 401s")
    check(res["cache + refresh margin"][2] == 0, "a refresh margin should remove expiry 401s")
    check(res["cache + refresh margin"][1] < res["new token per request"][1] / 100,
          "caching should cut token requests by orders of magnitude")


if __name__ == "__main__":
    main()
