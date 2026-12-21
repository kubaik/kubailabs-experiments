"""
experiments/_lib/sim.py — deterministic building blocks for the article experiments.

Standard library only, seeded randomness, simulated clock: every run on every
machine prints byte-identical output, so CI can embed the numbers in a post and
only touch the post when the code (not the weather) changes.

What this models is CLIENT-SIDE behaviour (retries, idempotency, callback
handling, reconciliation, rounding) against a local mock provider. It does not
claim anything about the latency or error rates of a real provider: failure
rates are parameters, printed next to every result.
"""
from __future__ import annotations

import random
from typing import Dict, List, Optional, Sequence


class Timeout(Exception):
    """Client gave up waiting. The provider may or may not have committed."""


class ServerError(Exception):
    """5xx before the provider committed anything."""


class RateLimited(Exception):
    def __init__(self, retry_after: float):
        super().__init__(f"429, retry after {retry_after}s")
        self.retry_after = retry_after


class SimClock:
    def __init__(self) -> None:
        self.t = 0.0

    def sleep(self, seconds: float) -> None:
        self.t += seconds

    def now(self) -> float:
        return self.t


class MockProvider:
    """A payment API that charges money and can fail in the ways that matter:

    * 429 / 5xx BEFORE committing (safe to retry),
    * timeout AFTER committing (the charge exists, the client never hears).
    Honours idempotency keys when given one.
    """

    def __init__(self, seed: int, *, p_429: float = 0.0, p_5xx: float = 0.0,
                 p_timeout_after_commit: float = 0.0, latency: float = 0.3,
                 clock: Optional[SimClock] = None) -> None:
        self.rng = random.Random(seed)
        self.p_429, self.p_5xx, self.p_timeout = p_429, p_5xx, p_timeout_after_commit
        self.latency = latency
        self.clock = clock or SimClock()
        self.charges: List[tuple] = []          # (charge_id, account, amount, key)
        self.by_key: Dict[str, str] = {}
        self.calls = 0

    def charge(self, account: str, amount: int, idempotency_key: Optional[str] = None) -> str:
        self.calls += 1
        self.clock.sleep(self.latency)
        r = self.rng.random()
        if r < self.p_429:
            raise RateLimited(1.0)
        if r < self.p_429 + self.p_5xx:
            raise ServerError()
        if idempotency_key is not None and idempotency_key in self.by_key:
            return self.by_key[idempotency_key]   # replay: same result, no new charge
        cid = f"ch_{len(self.charges) + 1}"
        self.charges.append((cid, account, amount, idempotency_key))
        if idempotency_key is not None:
            self.by_key[idempotency_key] = cid
        if self.rng.random() < self.p_timeout:
            raise Timeout()
        return cid

    def charges_per_account(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for _, acct, _, _ in self.charges:
            out[acct] = out.get(acct, 0) + 1
        return out


def table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    """GitHub-flavoured markdown table."""
    def cell(v: object) -> str:
        if isinstance(v, float):
            return f"{v:,.2f}"
        if isinstance(v, int):
            return f"{v:,}"
        return str(v)
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(v) for v in r) + " |" for r in rows]
    return "\n".join(lines)


def check(condition: bool, message: str) -> None:
    """Fail the experiment (non-zero exit) if the article's claim does not hold."""
    if not condition:
        raise SystemExit(f"CLAIM FAILED: {message}")
