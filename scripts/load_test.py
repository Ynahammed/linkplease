import argparse
import asyncio
import hmac
import hashlib
import json
import time
import random
import uuid
import httpx
from typing import List, Tuple


def generate_signature(body: bytes, secret: str) -> str:
    sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={sig}"


async def send_webhook(
    client: httpx.AsyncClient,
    url: str,
    secret: str,
    event_index: int
) -> Tuple[int, float]:
    user_id = f"usr_{random.randint(1, 50)}"  # Simulate 50 users generating comments
    comment_id = f"cmt_{uuid.uuid4().hex[:8]}"
    event_id = f"evt_{uuid.uuid4().hex[:12]}"

    payload = {
        "event_id": event_id,
        "event_type": "comment.created",
        "sent_at": "2026-08-10T09:14:22.481Z",
        "data": {
            "comment_id": comment_id,
            "post_id": "post_44de1b",
            "text": random.choice(["PRICE please 🙏", "What is the price?", "How much?", "PRICE info", "Random comment"]),
            "created_at": "2026-08-10T09:14:21.900Z",
            "from": {
                "user_id": user_id,
                "username": f"user_{user_id}",
            },
        },
    }

    body = json.dumps(payload).encode("utf-8")
    sig = generate_signature(body, secret)
    headers = {
        "Content-Type": "application/json",
        "X-PseudoGram-Signature": sig,
    }

    start_time = time.monotonic()
    try:
        response = await client.post(f"{url.rstrip('/')}/webhook", content=body, headers=headers, timeout=10.0)
        latency = time.monotonic() - start_time
        return response.status_code, latency
    except Exception:
        latency = time.monotonic() - start_time
        return 500, latency


async def main():
    parser = argparse.ArgumentParser(description="LinkPlease Webhook Load Tester")
    parser.add_argument("--url", default="http://localhost:8000", help="Base URL of the application")
    parser.add_argument("--count", type=int, default=500, help="Total number of webhooks to send")
    parser.add_argument("--duration", type=float, default=10.0, help="Duration in seconds over which to distribute sends")
    parser.add_argument("--secret", default="test_api_key_secret", help="Webhook signing secret")
    args = parser.parse_args()

    print(f"Starting load test sending {args.count} events to {args.url} over {args.duration} seconds...")

    delay_between_sends = args.duration / args.count if args.count > 0 else 0.0

    async with httpx.AsyncClient(limits=httpx.Limits(max_connections=100, max_keepalive_connections=20)) as client:
        tasks = []
        test_start = time.monotonic()

        for i in range(args.count):
            tasks.append(asyncio.create_task(send_webhook(client, args.url, args.secret, i)))
            if delay_between_sends > 0:
                await asyncio.sleep(delay_between_sends)

        results: List[Tuple[int, float]] = await asyncio.gather(*tasks)
        total_time = time.monotonic() - test_start

    # Metrics calculation
    status_codes = {}
    latencies = []

    for status_code, latency in results:
        status_codes[status_code] = status_codes.get(status_code, 0) + 1
        latencies.append(latency)

    latencies.sort()
    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
    p50 = latencies[int(len(latencies) * 0.50)] if latencies else 0.0
    p95 = latencies[int(len(latencies) * 0.95)] if latencies else 0.0
    p99 = latencies[int(len(latencies) * 0.99)] if latencies else 0.0

    print("\n================ LOAD TEST RESULTS ================")
    print(f"Total Events Sent   : {len(results)}")
    print(f"Total Time Elapsed  : {total_time:.2f} seconds")
    print(f"Throughput          : {len(results) / total_time:.2f} req/sec")
    print(f"HTTP Status Codes   : {status_codes}")
    print(f"Average Latency     : {avg_latency * 1000:.2f} ms")
    print(f"p50 Latency         : {p50 * 1000:.2f} ms")
    print(f"p95 Latency         : {p95 * 1000:.2f} ms")
    print(f"p99 Latency         : {p99 * 1000:.2f} ms")
    print("===================================================\n")


if __name__ == "__main__":
    asyncio.run(main())
