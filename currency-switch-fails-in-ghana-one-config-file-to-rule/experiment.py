"""Where the currency code gets lost, and what a fixed resolution order fixes.

Payment payloads put the currency in different places (top level, nested under
the amount, in metadata, or nowhere: fall back to the account's currency), with
inconsistent casing. Amounts arrive as decimal strings in major units and must
become integer minor units: ISO 4217 gives KES, GHS and NGN two decimals and
XOF none.
"""
import random
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, N, DEFAULT = 3, 6000, "KES"
EXPONENT = {"KES": 2, "GHS": 2, "NGN": 2, "XOF": 0}            # ISO 4217 minor units


def payloads():
    rng = random.Random(SEED)
    out = []
    for i in range(N):
        cur = rng.choice(list(EXPONENT))
        shown = rng.choice([cur, cur.lower(), cur.title()])
        major = Decimal(rng.randint(1, 500_000)) if EXPONENT[cur] == 0 else \
            Decimal(rng.randint(100, 5_000_000)) / 100
        p, where = {"amount": {"value": str(major)}, "account_currency": cur}, rng.random()
        if where < 0.60:
            p["currency"] = shown
        elif where < 0.85:
            p["amount"]["currency"] = shown
        elif where < 0.95:
            p["metadata"] = {"currency": shown}
        out.append((p, cur, int(major * 10 ** EXPONENT[cur])))
    return out


def naive(p):
    cur = p.get("currency") or DEFAULT
    if cur not in EXPONENT:
        cur = DEFAULT
    return cur, int(Decimal(p["amount"]["value"]) * 100)          # "everything has cents"


def resolved(p):
    for c in (p.get("currency"), p["amount"].get("currency"),
              (p.get("metadata") or {}).get("currency"), p.get("account_currency")):
        if c and c.strip().upper() in EXPONENT:
            cur = c.strip().upper()
            return cur, int(Decimal(p["amount"]["value"]) * 10 ** EXPONENT[cur])
    return None, None                                             # unresolvable: review, never default


def main():
    data = payloads()
    print("TITLE: Measured: resolving currency and minor units deterministically")
    print(f"{N:,} payloads across KES, GHS, NGN and XOF. 60% carry the currency at the top level, "
          "25% nested under the amount, 10% in metadata and 5% nowhere (the account currency "
          "applies); casing varies. Seeded and deterministic.\n")
    rows, res = [], {}
    for name, fn in (("top-level field, default KES, assume cents", naive),
                     ("fixed precedence + uppercase + ISO exponent", resolved)):
        wrong_cur = wrong_amt = ghs_as_kes = 0
        for p, cur, minor in data:
            c, m = fn(p)
            wrong_cur += c != cur
            wrong_amt += m != minor
            ghs_as_kes += (cur == "GHS" and c == "KES")
        res[name] = (wrong_cur, wrong_amt, ghs_as_kes)
        rows.append([name, wrong_cur, ghs_as_kes, wrong_amt])
    print(table(["Resolution", "Wrong currency", "…Ghana cedi booked as shillings",
                 "Wrong amount in minor units"], rows))
    n, r = res["top-level field, default KES, assume cents"], res["fixed precedence + uppercase + ISO exponent"]
    print(f"\nThe naive resolver booked {n[0]:,} payments in the wrong currency ({n[2]:,} cedi "
          f"payments as shillings) and got {n[1]:,} amounts wrong, mostly XOF amounts multiplied "
          "by 100. Checking every location in a fixed order, uppercasing, and using the ISO "
          "exponent got all of them right.")
    check(n[2] > 0 and n[1] > 0, "naive resolution should mis-book cedi and XOF amounts")
    check(r == (0, 0, 0), "deterministic resolution should be fully correct")


if __name__ == "__main__":
    main()
