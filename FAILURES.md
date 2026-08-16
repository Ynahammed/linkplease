# Real-World System Failure Modes & Limitations (FAILURES.md)

No distributed system can guarantee absolute perfection under all hardware, network, and third-party failures. Below is an honest breakdown of real-world scenarios where this system could experience lost DMs, duplicate sends, or temporary metric discrepancies, along with their root causes and architectural trade-offs.

---

## 1. Process Crash Between External API 202 Acceptance and Database Persistence

* **Scenario**: The DM worker sends `POST /v1/dm/send` to PseudoGram. PseudoGram accepts the DM, returns HTTP 202 with `dm_id`, and dispatches the DM. Before the worker executes `session.commit()` to save `status = 'ACCEPTED'` and `dm_id` into PostgreSQL, the host process crashes (e.g., OOM killer, power failure, SIGKILL).
* **Impact**: Upon restart, the system finds the job still in `QUEUED` status and re-issues `POST /v1/dm/send`.
* **Risk**: Although our system attaches a deterministic `Idempotency-Key: dm_job_{id}` header, if PseudoGram's upstream service fails to honor idempotency or loses its idempotency cache, the recipient user may receive a duplicate DM.

---

## 2. Hard Database Outage During Webhook Ingestion

* **Scenario**: PostgreSQL becomes completely unreachable (network partition, disk full, master failover delay) when an incoming `comment.created` webhook hits `POST /webhook`.
* **Impact**: The signature check succeeds, but persisting the event into `events` table fails. The endpoint raises HTTP 500.
* **Risk**: If PseudoGram's webhook delivery system does not implement exponential backoff retries for failed webhooks (500), that comment event is permanently lost and will never be evaluated by the rule engine.

---

## 3. Permanent Failure After Exceeding Maximum Retry Attempts (`MAX_DM_ATTEMPTS`)

* **Scenario**: PseudoGram experiences an extended outage (returning HTTP 500 or continuous 429 rate limits) lasting longer than the backoff window across `MAX_DM_ATTEMPTS` (default 5 attempts).
* **Impact**: The job status is transitioned to `FAILED` with `last_error` recorded in PostgreSQL.
* **Risk**: The DM is never delivered to the user. The job correctly appears under the `failed` count in `GET /stats`, but automated delivery is abandoned unless an operator manually resets the job status.

---

## 4. Reconciliation Lag and External API Outage Impact on `/stats` Accuracy

* **Scenario**: A DM is sent, returning HTTP 202 (`ACCEPTED`). The job remains in `queued` stats until the reconciliation worker successfully polls `GET /v1/dm/{dm_id}` and receives `"status": "delivered"`.
* **Impact**: If PseudoGram's `GET /v1/dm/{dm_id}` status endpoint suffers a prolonged outage or degradation while `POST /v1/dm/send` continues to work:
* **Risk**: Confirmed DMs will remain stuck in status `ACCEPTED` (`queued` stat) instead of transitioning to `SENT` (`sent` stat). The `sent` counter will under-report real-world deliveries until reconciliation connectivity is restored.

---

## 5. Multiple Independent Workers with Clock Drift

* **Scenario**: In a horizontally scaled deployment with multiple app instances, worker instances rely on database timestamps for the sliding window rate limiter (`api_send_logs`). If server clocks drift out of synchronization by several seconds:
* **Impact**: One worker may view `NOW() - 60s` differently than another worker.
* **Risk**: Brief bursts of requests exceeding 10 req/60s may reach PseudoGram, triggering HTTP 429 rate limits. While our 429 backoff handler gracefully retries these requests after sleeping, it causes artificial delivery delays.
