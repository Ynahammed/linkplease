# LinkPlease - Automated Creator DM Response Backend Service

LinkPlease is a backend service built with **Python, FastAPI, PostgreSQL, SQLAlchemy 2.x, and httpx** designed to automatically send Instagram/PseudoGram Direct Messages (DMs) to users who leave specific keyword comments on creator posts.

The system is built to handle an unreliable third-party mock API characterized by duplicate webhooks, out-of-order events, 500 server errors, 429 rate limits, asynchronous DM acceptance (202 Accepted != Delivered), user username changes, and comment deletions.

---

## Architecture Diagram

```mermaid
flowchart TD
    Client[PseudoGram / Load Test] -->|POST /webhook + HMAC Sig| WebhookAPI[FastAPI Webhook Route]
    WebhookAPI -->|1. Verify HMAC-SHA256| SigCheck[Signature Service]
    WebhookAPI -->|2. Idempotent Raw Persist| EventsDB[(PostgreSQL events)]
    WebhookAPI -->|3. Immediate HTTP 200 OK| Client

    subgraph Background Processing Pipeline
        EventsDB -->|Poll RECEIVED events| EventWorker[Event Processor Worker]
        EventWorker -->|Match Rules| RulesEngine[Rule Engine]
        RulesEngine -->|Atomic INSERT ON CONFLICT| DMJobsDB[(PostgreSQL dm_jobs)]
        EventWorker -->|On Conflict: Log Duplicate| DupDB[(PostgreSQL duplicate_events)]
        
        DMJobsDB -->|Poll QUEUED jobs| DMWorker[DM Worker]
        DMWorker -->|Check 10 req/60s Window| RateLimiter[Sliding Window Rate Limiter]
        RateLimiter -->|POST /v1/dm/send| ExternalAPI[PseudoGram External API]
        
        ExternalAPI -->|HTTP 202: Accepted| DMWorker
        DMWorker -->|Status -> ACCEPTED + dm_id| DMJobsDB
        
        DMJobsDB -->|Poll ACCEPTED jobs| ReconcileWorker[Reconciliation Worker]
        ReconcileWorker -->|GET /v1/dm/dm_id| ExternalAPI
        ExternalAPI -->|Status: delivered| ReconcileWorker
        ReconcileWorker -->|Status -> SENT| DMJobsDB
    end

    Admin[User / Monitoring] -->|GET /stats| StatsAPI[Stats Route]
    StatsAPI -->|Transactional SQL Counts| DMJobsDB
```

---

## Key Design Decisions & Reliability Features

### 1. Choice of PostgreSQL
PostgreSQL was selected as the core persistence engine because:
* **Atomic ACID Guarantees**: Enforces strict transactional boundaries during concurrent webhook ingestion.
* **Database-Level Unique Constraints**: Guarantees zero duplicate DMs at the storage engine layer (`UNIQUE(rule_id, user_id)`), preventing race conditions even under high concurrency.
* **Persistence & Durability**: Survives process crashes, container restarts, and worker failures without losing pending jobs or webhook events.

### 2. Webhook Idempotency (`events` Table)
Webhook events arrive with a unique `event_id`.
* The raw HTTP request body is verified against the `X-PseudoGram-Signature` HMAC-SHA256 header before parsing.
* Events are persisted into `events` table with `PRIMARY KEY(event_id)`.
* If a duplicate `event_id` arrives, PostgreSQL raises an integrity conflict, and the endpoint immediately returns HTTP 200 OK without re-triggering duplicate background work.

### 3. Duplicate DM Protection (`UNIQUE(rule_id, user_id)`)
The assignment requires that a user (`user_id`, NOT username) NEVER receives the same rule's DM twice.
* Duplicate prevention relies on PostgreSQL constraint `UNIQUE(rule_id, user_id)` on the `dm_jobs` table.
* When a matching comment arrives, an atomic `INSERT ... ON CONFLICT DO NOTHING` is executed.
* If a conflict occurs, no new job is created, and an entry is logged in `duplicate_events` table to accurately track `duplicates_blocked` stats.

### 4. Background Job Processing & Rate Limiting
* `POST /webhook` returns HTTP 200 within < 100ms without synchronously waiting for external API calls.
* **Rate Limiter**: PseudoGram enforces a strict **10 requests per rolling 60 seconds** limit for DM sends. Retries also count against this limit.
* Rate limiting is managed via PostgreSQL table `api_send_logs`. Workers count sends within `NOW() - 60s` before attempting API requests. If limit (10) is reached or dynamic `Retry-After` is received, workers pause execution until a slot opens up.

### 5. Exponential Backoff & Retry Policy
* **HTTP 500 (Internal Error)**: Retried using exponential backoff ($1s, 2s, 4s, 8s, 16s...$) up to `MAX_DM_ATTEMPTS` (default 5). After max attempts, job transitions to `FAILED`.
* **HTTP 429 (Rate Limited)**: Retried respecting the `Retry-After` header value.
* **HTTP 400 (Invalid Request)**: Permanently marked as `FAILED` immediately (no retries).

### 6. DM Status Reconciliation
When `POST /v1/dm/send` returns HTTP 202 Accepted, the DM is **queued, NOT delivered**.
* Job status is set to `ACCEPTED` with `dm_id` saved.
* A background reconciliation worker periodically calls `GET /v1/dm/{dm_id}` (which does NOT count toward the send rate limit).
* When PseudoGram reports `status = "delivered"`, job status is updated to `SENT`. If it reports `status = "failed"`, the job is re-queued for retry.

### 7. Comment Deletion Handling (`comment.deleted`)
When a `comment.deleted` event arrives:
* If the corresponding DM job is still in `QUEUED` status, it is updated to `CANCELLED`.
* If the DM has already been `ACCEPTED` or `SENT`, it cannot be undone.

---

## Local Setup & Installation

### Prerequisites
* Python 3.11+
* PostgreSQL 15+ (or Docker & Docker Compose)

### 1. Clone & Environment Setup
```bash
cp .env.example .env
```

### 2. Running with Docker Compose (Recommended)
```bash
docker-compose up --build -d
```
The application will start at `http://localhost:8000`.

### 3. Local Python Setup
```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: .\venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run migrations
alembic upgrade head

# Start server
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## Running Automated Tests

Run the complete test suite covering all 17 required scenarios:
```bash
pytest -v
```

---

## Running Load Tests

To simulate 500 incoming webhooks over 10 seconds:
```bash
python scripts/load_test.py --url http://localhost:8000 --count 500 --duration 10
```

---

## API Documentation & Examples

### 1. Create a Rule
`POST /rules`
```bash
curl -X POST http://localhost:8000/rules \
  -H "Content-Type: application/json" \
  -d '{
    "keyword": "PRICE",
    "dm_message": "Here is our price list: https://example.com/prices"
  }'
```
**Response (201 Created)**:
```json
{
  "rule_id": "rule_a1b2c3d4",
  "keyword": "PRICE",
  "dm_message": "Here is our price list: https://example.com/prices"
}
```

### 2. Send Webhook Event
`POST /webhook`
```bash
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -H "X-PseudoGram-Signature: sha256=<computed_hex>" \
  -d '{
    "event_id": "evt_01J8ZQ4K2N7RXA",
    "event_type": "comment.created",
    "sent_at": "2026-08-10T09:14:22.481Z",
    "data": {
      "comment_id": "cmt_9f2a7c",
      "post_id": "post_44de1b",
      "text": "PRICE please 🙏",
      "created_at": "2026-08-10T09:14:21.900Z",
      "from": {
        "user_id": "usr_3b91fe",
        "username": "arjun.shoots"
      }
    }
  }'
```
**Response (200 OK)**:
```json
{
  "status": "ok",
  "event_id": "evt_01J8ZQ4K2N7RXA"
}
```

### 3. Get Application Stats
`GET /stats`
```bash
curl -X GET http://localhost:8000/stats
```
**Response (200 OK)**:
```json
{
  "sent": 142,
  "failed": 3,
  "queued": 8,
  "duplicates_blocked": 57
}
```

### 4. Health Check
`GET /health`
```bash
curl -X GET http://localhost:8000/health
```
**Response (200 OK)**: `{"status": "ok"}`

---

## Deployment Instructions

### Render / Railway / Fly.io Deployment
1. Set Environment Variables on host platform:
   - `DATABASE_URL` = PostgreSQL async connection string (`postgresql+asyncpg://...`)
   - `PSEUDOGRAM_BASE_URL` = `https://pseudogram-api.onrender.com`
   - `PSEUDOGRAM_API_KEY` = `<your_api_key>`
   - `WEBHOOK_SECRET` = `<your_api_key>`
   - `PORT` = assigned dynamic port
2. Deploy Dockerfile or connect repository. Application automatically binds to `0.0.0.0:$PORT`.
