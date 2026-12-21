"""One gateway over three providers: dedup keys and status mapping.

Three mock providers send webhooks. Two of them use short numeric references
that can overlap; each has its own status vocabulary, and one adds a status
("reversed") that the gateway was never told about. The gateway deduplicates
webhooks and maps statuses to its own model.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, N = 5, 9000
VOCAB = {
    "provider_a": {"ok": "succeeded", "fail": "failed", "extra": "reversed"},
    "provider_b": {"ok": "SUCCESS", "fail": "DECLINED", "extra": None},
    "provider_c": {"ok": "0", "fail": "1032", "extra": None},
}
EXPLICIT_MAP = {("provider_a", "succeeded"): "paid", ("provider_a", "failed"): "failed",
                ("provider_b", "SUCCESS"): "paid", ("provider_b", "DECLINED"): "failed",
                ("provider_c", "0"): "paid", ("provider_c", "1032"): "failed"}


def webhooks():
    rng = random.Random(SEED)
    out, truth = [], {}
    counters = {"provider_a": 100000, "provider_b": 100000}       # each numbers its own payments
    for i in range(N):
        prov = rng.choice(list(VOCAB))
        if prov in counters:
            counters[prov] += 1
            ref = str(counters[prov])                             # unique per provider, overlaps across
        else:
            ref = f"C{i:07d}"
        r = rng.random()
        kind = "extra" if (VOCAB[prov]["extra"] and r < 0.01) else ("ok" if r < 0.9 else "fail")
        status = VOCAB[prov][kind]
        pid = f"pay_{i}"
        truth[pid] = {"ok": "paid", "fail": "failed", "extra": "reversed"}[kind]
        out.append((pid, prov, ref, status))
        if rng.random() < 0.05:                                  # genuine redelivery
            out.append((pid, prov, ref, status))
    return out, truth


def gateway(events, key_mode, map_mode):
    seen, result, dropped = set(), {}, 0
    for pid, prov, ref, status in events:
        key = ref if key_mode == "bare ref" else f"{prov}:{ref}"
        if key in seen:
            if pid not in result:
                dropped += 1                                     # a different payment, discarded
            continue
        seen.add(key)
        if map_mode == "anything not failed = paid":
            result[pid] = "failed" if status in ("failed", "DECLINED", "1032") else "paid"
        else:
            result[pid] = EXPLICIT_MAP.get((prov, status), "needs_review")
    return result, dropped


def main():
    events, truth = webhooks()
    print("TITLE: Measured: dedup keys and status mapping across three providers")
    print(f"{N:,} payments across three mock providers ({len(events):,} webhooks including "
          "redeliveries). Two providers number their references sequentially from the same starting point, so references are unique per provider but repeat across them; one sends a status the "
          "gateway was never configured for. Seeded and deterministic.\n")
    rows, res = [], {}
    for key_mode, map_mode in (("bare ref", "anything not failed = paid"),
                               ("provider:ref", "anything not failed = paid"),
                               ("provider:ref", "explicit map, unknown → review")):
        result, dropped = gateway(events, key_mode, map_mode)
        wrongly_paid = sum(1 for p, s in result.items() if s == "paid" and truth[p] != "paid")
        review = sum(1 for s in result.values() if s == "needs_review")
        res[(key_mode, map_mode)] = (dropped, wrongly_paid, review)
        rows.append([key_mode, map_mode, dropped, wrongly_paid, review])
    print(table(["Dedup key", "Status mapping", "Real payments dropped as duplicates",
                 "Marked paid but not paid", "Sent to review"], rows))
    bare = res[("bare ref", "anything not failed = paid")]
    best = res[("provider:ref", "explicit map, unknown → review")]
    loose = res[("provider:ref", "anything not failed = paid")]
    print(f"\nKeying dedup on the bare reference silently discarded {bare[0]:,} real payments whose "
          f"references collided across providers. A permissive status mapping treated "
          f"{loose[1]} reversed payments as paid; an explicit map that routes unknown statuses to review "
          f"marked none of them paid and flagged {best[2]} for a human.")
    check(bare[0] > 0, "bare references should collide across providers")
    check(loose[1] > 0, "a permissive mapping should mark reversals as paid")
    check(best[0] == 0 and best[1] == 0, "namespaced keys + explicit map should be correct")


if __name__ == "__main__":
    main()
