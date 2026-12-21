"""Store decisions, not identity documents, and prove deletion with a scan.

Synthetic KYC verifications (fake names and ID numbers generated from a seed)
flow through two designs. Then 10% of users ask to be deleted, the deletion job
runs, and a scanner searches every store for any of their identifiers.
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, N, P_DELETE = 13, 2000, 0.10
FIRST = ["Amina", "Brian", "Chebet", "David", "Esther", "Faith", "George", "Halima"]
LAST = ["Otieno", "Mwangi", "Kamau", "Achieng", "Njoroge", "Wanjiru", "Mutua", "Barasa"]


def people():
    rng = random.Random(SEED)
    return [{"user": f"u{i}", "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
             "id_number": f"{rng.randint(10_000_000, 39_999_999)}",
             "dob": f"19{rng.randint(60, 99)}-0{rng.randint(1, 9)}-1{rng.randint(0, 9)}"} for i in range(N)]


def provider_response(p):
    return {"reference": f"kyc_{p['user']}", "decision": "approved", "subject": dict(p)}


def store_everything(ps):
    db, logs, cache = {}, [], {}
    for p in ps:
        r = provider_response(p)
        db[p["user"]] = {"kyc_payload": json.dumps(r)}
        logs.append(f"INFO kyc result {json.dumps(r)}")
        cache[r["reference"]] = r
    return {"users table": db, "application logs": logs, "response cache": cache}


def store_decisions(ps):
    db, logs = {}, []
    for p in ps:
        r = provider_response(p)
        db[p["user"]] = {"kyc_reference": r["reference"], "kyc_decision": r["decision"]}
        logs.append(f"INFO kyc result reference={r['reference']} decision={r['decision']}")
    return {"users table": db, "application logs": logs}


def delete_user(stores, user):
    stores["users table"].pop(user, None)          # the deletion job most teams write first


def scan(stores, ps):
    """Count stores and records that still contain any identifier of a deleted user."""
    hits, where = 0, set()
    needles = [p["id_number"] for p in ps]         # unique; names repeat across people
    for name, store in stores.items():
        blob = store.values() if isinstance(store, dict) else store
        for rec in blob:
            text = json.dumps(rec) if not isinstance(rec, str) else rec
            if any(i in text for i in needles):
                hits += 1
                where.add(name)
    return hits, sorted(where)


def main():
    ps = people()
    rng = random.Random(SEED + 1)
    deleted = [p for p in ps if rng.random() < P_DELETE]
    print("TITLE: Measured: what survives a KYC deletion request")
    print(f"{N:,} verifications of synthetic users; {len(deleted)} of them then request deletion. "
          "The deletion job removes the user's row; a scanner then searches every store for the "
          "deleted users' national ID numbers. Seeded and deterministic.\n")
    rows, res = [], {}
    for design, build in (("store the provider's full response", store_everything),
                          ("store decision + reference only", store_decisions)):
        stores = build(ps)
        pii_fields = 3 if build is store_everything else 0
        for p in deleted:
            delete_user(stores, p["user"])
        hits, where = scan(stores, deleted)
        res[design] = hits
        rows.append([design, pii_fields, hits, ", ".join(where) or "none"])
    print(table(["Design", "Identity fields kept per user", "Records still holding deleted users' data",
                 "Found in"], rows))
    full = res["store the provider's full response"]
    print(f"\nDeleting the user's row looked complete, but the scan found {full:,} records in logs "
          "and caches still holding the deleted users' ID numbers, names and dates of birth. Keeping only the "
          "decision and the provider's reference left nothing to find, and the scan is the cheap "
          "way to prove it in CI.")
    check(full > 0, "copies of the full payload should survive row deletion")
    check(res["store decision + reference only"] == 0, "decision-only storage should leave no identifiers")


if __name__ == "__main__":
    main()
