"""Concurrent transfers against a balance table, by concurrency control.

Workers run transfers between a small set of hot accounts. Transactions that
run at the same time can touch the same account. Each strategy processes the
same transfers; afterwards balances are compared with the true result.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _lib.sim import check, table

SEED, ACCOUNTS, TRANSFERS, CONCURRENCY = 43, 30, 20_000, 8


def transfers():
    rng = random.Random(SEED)
    out = []
    for _ in range(TRANSFERS):
        a, b = rng.sample(range(ACCOUNTS), 2)
        out.append((a, b, rng.randint(1, 5000)))
    return out


def run(strategy, txs):
    bal = [1_000_000] * ACCOUNTS
    pending, deadlocks, retries = list(txs), 0, 0
    while pending:
        batch, pending = pending[:CONCURRENCY], pending[CONCURRENCY:]
        if strategy == "read-modify-write, READ COMMITTED":
            snapshot = list(bal)                       # every txn reads before any of them writes
            for a, b, amt in batch:
                bal[a] = snapshot[a] - amt             # last writer wins: lost updates
                bal[b] = snapshot[b] + amt
            continue
        if strategy == "SERIALIZABLE + retry on conflict":
            touched, retry = set(), []
            for a, b, amt in batch:
                if a in touched or b in touched:
                    retry.append((a, b, amt))          # serialization failure: abort and retry
                    retries += 1
                    continue
                touched |= {a, b}
                bal[a] -= amt
                bal[b] += amt
            pending = retry + pending
            continue
        # Row locks. Each txn takes its first lock, then waits for its second.
        # Wait-for graph: i -> owner of i's second lock. A cycle is a deadlock.
        orders = [(a, b) if strategy == "row locks in request order" else tuple(sorted((a, b)))
                  for a, b, _ in batch]
        owner = {}
        for i, (first, _) in enumerate(orders):
            owner.setdefault(first, i)
        waits_for = {i: owner.get(second) for i, (first, second) in enumerate(orders)
                     if owner.get(first) == i and owner.get(second) not in (None, i)}
        victims = set()
        for start in waits_for:
            seen, node = [], start
            while node in waits_for and node not in seen:
                seen.append(node)
                node = waits_for[node]
            if node in seen and not victims & set(seen[seen.index(node):]):
                victims.add(max(seen[seen.index(node):]))   # database aborts one txn per cycle
        retry = []
        for i, (a, b, amt) in enumerate(batch):
            if i in victims:
                deadlocks += 1
                retry.append((a, b, amt))
                continue
            bal[a] -= amt                              # locks serialise the writes
            bal[b] += amt
        pending = retry + pending
    return bal, deadlocks, retries


def truth(txs):
    bal = [1_000_000] * ACCOUNTS
    for a, b, amt in txs:
        bal[a] -= amt
        bal[b] += amt
    return bal


def main():
    txs = transfers()
    expect = truth(txs)
    print("TITLE: Measured: concurrent transfers and the debit-equals-credit invariant")
    print("SCOPE: simulates concurrent transactions against a balance table in one process with a "
          "simplified model of each isolation level; the account count, transfer volume and "
          "concurrency are inputs, not measurements of a specific database.")
    print(f"{TRANSFERS:,} transfers between {ACCOUNTS} hot accounts, {CONCURRENCY} running at a time. "
          "Seeded and deterministic.\n")
    rows, res = [], {}
    for s in ("read-modify-write, READ COMMITTED", "row locks in request order",
              "row locks in account-id order", "SERIALIZABLE + retry on conflict"):
        bal, dl, rt = run(s, txs)
        drift = sum(bal) - sum(expect)
        wrong = sum(1 for x, y in zip(bal, expect) if x != y)
        res[s] = (drift, wrong, dl, rt)
        rows.append([s, drift, wrong, dl, rt])
    print(table(["Strategy", "Money created (+) or destroyed (−)", "Accounts with wrong balance",
                 "Deadlocks", "Serialization retries"], rows))
    rmw, req, ordered, ser = (res[s] for s in res)
    print(f"\nPlain read-modify-write under READ COMMITTED left {rmw[1]} of {ACCOUNTS} accounts wrong "
          f"and the books out of balance by {rmw[0]:,}. Row locks fixed the balances but, taken in "
          f"request order, deadlocked {req[2]} times; taking them in account-id order removed the "
          f"deadlocks. SERIALIZABLE was correct at the cost of {ser[3]:,} retries, so it is only "
          "safe with retry logic and idempotent transfers.")
    check(rmw[1] > 0, "read-modify-write should corrupt balances")
    check(req[1] == ordered[1] == ser[1] == 0, "locking and SERIALIZABLE should keep balances right")
    check(req[2] > 0 and ordered[2] == 0, "ordered locking should remove deadlocks")


if __name__ == "__main__":
    main()
