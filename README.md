# kubailabs-experiments

[![experiments](https://github.com/kubaik/kubailabs-experiments/actions/workflows/ci.yml/badge.svg)](https://github.com/kubaik/kubailabs-experiments/actions/workflows/ci.yml)

Small, runnable simulations behind the "Measured" sections on
[kubailabs.com](https://kubailabs.com). Each one models the behaviour an article
argues about (retries, idempotency keys, callback handling, reconciliation,
locks, replica lag, migrations...) and checks that the article's claim holds.

**What these are, and what they are not**

- Standard-library Python only. No dependencies, no network, no API keys.
- Seeded and deterministic: identical output on every run and on Python 3.10-3.12
  (checked in CI).
- They simulate **client-side logic against local mock components**. Failure
  rates, latencies and sizes are **inputs**, printed with every result. Nothing
  here is a measurement of M-Pesa, Postgres or any other real system.
- Each experiment exits non-zero if its claim stops holding. The blog's build
  runs them and fails rather than publish a result its code no longer supports.

## Experiments

| Code | What it measures | Article |
|---|---|---|
| [`ai-payments-break-in-m-pesa-first/`](ai-payments-break-in-m-pesa-first/experiment.py) | Duplicate and contradictory callbacks | [AI payments break in M-Pesa first](https://kubailabs.com/ai-payments-break-in-m-pesa-first/) |
| [`canary-rollbacks-automate-the-decision-not-the-deploy/`](canary-rollbacks-automate-the-decision-not-the-deploy/experiment.py) | Canary rollback rules, false alarms and misses | [Canary rollbacks: automate the decision, not the deploy](https://kubailabs.com/canary-rollbacks-automate-the-decision-not-the-deploy/) |
| [`currency-switch-fails-in-ghana-one-config-file-to-rule/`](currency-switch-fails-in-ghana-one-config-file-to-rule/experiment.py) | Resolving currency and minor units deterministically | [Currency switch fails in Ghana: one config file to rule them all](https://kubailabs.com/currency-switch-fails-in-ghana-one-config-file-to-rule/) |
| [`dead-letter-queues-stop-poison-messages/`](dead-letter-queues-stop-poison-messages/experiment.py) | Poison messages with and without a dead-letter queue | [Dead-letter queues: stop poison messages](https://kubailabs.com/dead-letter-queues-stop-poison-messages/) |
| [`distributed-locks-safe-only-with-fencing/`](distributed-locks-safe-only-with-fencing/experiment.py) | Lease expiry with and without fencing tokens | [Distributed locks: safe only with fencing](https://kubailabs.com/distributed-locks-safe-only-with-fencing/) |
| [`double-entry-ledger-concurrent-write-errors/`](double-entry-ledger-concurrent-write-errors/experiment.py) | Concurrent transfers and the debit-equals-credit invariant | [Double-entry ledger: concurrent write errors](https://kubailabs.com/double-entry-ledger-concurrent-write-errors/) |
| [`flaky-tests-reliability-bug-not-test-noise/`](flaky-tests-reliability-bug-not-test-noise/experiment.py) | What retrying flaky tests does to a real race condition | [Flaky tests: reliability bug, not test noise](https://kubailabs.com/flaky-tests-reliability-bug-not-test-noise/) |
| [`idempotency-keys-what-they-fix-what-they-dont/`](idempotency-keys-what-they-fix-what-they-dont/experiment.py) | Idempotency keys under double-clicks, late retries and key reuse | [Idempotency keys: what they fix, what they don't](https://kubailabs.com/idempotency-keys-what-they-fix-what-they-dont/) |
| [`jwt-sessions-revocation-rotation-storage/`](jwt-sessions-revocation-rotation-storage/experiment.py) | How long stolen jwts keep working | [JWT sessions: revocation, rotation, storage](https://kubailabs.com/jwt-sessions-revocation-rotation-storage/) |
| [`kyc-integrations-the-data-you-shouldnt-store/`](kyc-integrations-the-data-you-shouldnt-store/experiment.py) | What survives a kyc deletion request | [KYC integrations: the data you shouldn't store](https://kubailabs.com/kyc-integrations-the-data-you-shouldnt-store/) |
| [`m-pesa-daraja-20-your-2026-migration-checklist/`](m-pesa-daraja-20-your-2026-migration-checklist/experiment.py) | Access-token caching and the expiry boundary | [M-Pesa Daraja 2.0: your 2026 migration checklist](https://kubailabs.com/m-pesa-daraja-20-your-2026-migration-checklist/) |
| [`merge-three-payment-apis-into-one-system/`](merge-three-payment-apis-into-one-system/experiment.py) | Dedup keys and status mapping across three providers | [Merge three payment APIs into one system](https://kubailabs.com/merge-three-payment-apis-into-one-system/) |
| [`mobile-money-agents-when-m-pesa-api-fails/`](mobile-money-agents-when-m-pesa-api-fails/experiment.py) | Handling pending mobile-money payments | [Mobile money agents: when M-Pesa API fails](https://kubailabs.com/mobile-money-agents-when-m-pesa-api-fails/) |
| [`poolers-wont-save-your-serverless-db/`](poolers-wont-save-your-serverless-db/experiment.py) | A serverless burst against a 100-connection database | [Poolers won’t save your serverless DB](https://kubailabs.com/poolers-wont-save-your-serverless-db/) |
| [`read-replicas-the-bug-factory-you-built/`](read-replicas-the-bug-factory-you-built/experiment.py) | Stale reads after a write, by read routing | [Read replicas: the bug factory you built](https://kubailabs.com/read-replicas-the-bug-factory-you-built/) |
| [`reconciling-mobile-money-edge-cases-banks-ignore/`](reconciling-mobile-money-edge-cases-banks-ignore/experiment.py) | Same-day matching vs two-stage reconciliation | [Reconciling mobile money: edge cases banks ignore](https://kubailabs.com/reconciling-mobile-money-edge-cases-banks-ignore/) |
| [`saga-pattern-orchestration-vs-choreography-in-payments/`](saga-pattern-orchestration-vs-choreography-in-payments/experiment.py) | Stalled sagas when messages get lost | [Saga pattern: orchestration vs choreography in payments](https://kubailabs.com/saga-pattern-orchestration-vs-choreography-in-payments/) |
| [`settlement-vs-clearing-backend-engineers-guide/`](settlement-vs-clearing-backend-engineers-guide/experiment.py) | Payouts from cleared vs settled balances | [Settlement vs clearing: backend engineer's guide](https://kubailabs.com/settlement-vs-clearing-backend-engineers-guide/) |
| [`spot-evictions-the-retry-logic-that-holds-up/`](spot-evictions-the-retry-logic-that-holds-up/experiment.py) | Restarting 400 jobs after a mass spot eviction | [Spot evictions: the retry logic that holds up](https://kubailabs.com/spot-evictions-the-retry-logic-that-holds-up/) |
| [`stop-assuming-payment-apis-never-fail/`](stop-assuming-payment-apis-never-fail/experiment.py) | What retries do to duplicate charges | [Stop assuming payment APIs never fail](https://kubailabs.com/stop-assuming-payment-apis-never-fail/) |
| [`stop-the-writes-zero-downtime-db-migrations/`](stop-the-writes-zero-downtime-db-migrations/experiment.py) | Losing writes during a live table copy | [Stop the writes — zero-downtime DB migrations](https://kubailabs.com/stop-the-writes-zero-downtime-db-migrations/) |
| [`tool-calls-why-retries-stampede/`](tool-calls-why-retries-stampede/experiment.py) | Retry storms after a 30-second tool outage | [Tool calls: why retries stampede](https://kubailabs.com/tool-calls-why-retries-stampede/) |

## Run

```bash
python stop-assuming-payment-apis-never-fail/experiment.py   # one
python -m pytest -q tests                                    # all, with claim + determinism checks
```

Each experiment prints `TITLE:` (and optionally `SCOPE:`) followed by markdown;
the blog embeds that output verbatim. Shared helpers (mock provider, simulated
clock, table formatting) live in [`_lib/sim.py`](_lib/sim.py).

## License

[MIT](LICENSE). The articles on kubailabs.com are not covered by this license.
