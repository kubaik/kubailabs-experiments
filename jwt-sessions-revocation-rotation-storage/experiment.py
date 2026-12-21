"""How long stolen tokens keep working, by token design.

A user's tokens are stolen. Later the user resets their password, which
revokes their sessions. Access tokens are stateless JWTs that stay valid until
they expire; refresh tokens are checked against the server on every use.
"""
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, USERS, ACTIVE_H = 71, 5000, 8          # users; active hours per day
REFRESH_TTL_H = 30 * 24


def run(access_ttl_min, rotation):
    rng = random.Random(SEED)
    after_reset, refresh_window = [], []
    for _ in range(USERS):
        # 1. access token stolen, password reset some time later
        age = rng.uniform(0, access_ttl_min)     # how old the stolen access token is at reset
        after_reset.append(access_ttl_min - age)
        # 2. refresh token stolen while the user is active
        if not rotation:
            refresh_window.append(REFRESH_TTL_H)               # valid until it expires
        else:
            # the legit client refreshes every access TTL while active; its next refresh
            # presents the now-rotated token, reuse is detected and the family revoked
            wait = rng.uniform(0, access_ttl_min) / 60
            if rng.random() < 1 - ACTIVE_H / 24:
                wait += rng.uniform(0, 24 - ACTIVE_H)          # user was about to go idle
            refresh_window.append(wait)
    q = statistics.quantiles(after_reset, n=20)
    refresh_calls = ACTIVE_H * 60 / access_ttl_min
    return max(after_reset), statistics.median(refresh_window), refresh_calls


def main():
    print("TITLE: Measured: how long stolen JWTs keep working")
    print("SCOPE: simulates token lifetimes and theft timing in one process; the TTLs, active hours "
          "and theft timing are inputs, not measurements of any identity provider.")
    print(f"{USERS:,} users with stolen tokens. Refresh tokens last {REFRESH_TTL_H // 24} days; users "
          f"are active {ACTIVE_H} hours a day. Seeded and deterministic.\n")
    rows, res = [], {}
    for name, ttl, rot in (("60-min access token, static refresh token", 60, False),
                           ("5-min access token, static refresh token", 5, False),
                           ("5-min access token, rotation + reuse detection", 5, True)):
        worst, refresh_med, calls = res[name] = run(ttl, rot)
        rows.append([name, f"{worst:.0f} min", f"{refresh_med:.1f} h", f"{calls:.0f}"])
    print(table(["Design", "Stolen access token works after reset, up to",
                 "Stolen refresh token works for (median)", "Refresh calls per user per day"], rows))
    long_, short, rot = (res[k] for k in res)
    print(f"\nA password reset cannot touch a stateless access token: a stolen 60-minute token kept "
          f"working for up to {long_[0]:.0f} minutes, a 5-minute one for {short[0]:.0f}, at the cost "
          f"of {short[2]:.0f} refresh calls per user per day instead of {long_[2]:.0f}. Short access "
          f"tokens do nothing about a stolen refresh token, which stayed usable for "
          f"{short[1]:.0f} hours. Rotating refresh tokens with reuse detection cut that to a median "
          f"of {rot[1]:.1f} hours, because the legitimate client's next refresh exposes the thief.")
    check(long_[0] > 10 * short[0], "short access TTL should bound post-revocation access")
    check(rot[1] < short[1] / 50, "rotation with reuse detection should cut refresh-token abuse")


if __name__ == "__main__":
    main()
