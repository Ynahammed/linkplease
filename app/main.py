import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.config import settings
import app.database
from app.database import engine, Base
from app.routes import rules_router, webhook_router, stats_router
from app.workers import (
    event_processor_worker_loop,
    dm_worker_loop,
    reconciliation_worker_loop,
)

# Configure structured logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger("linkplease")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Initialize database tables
    logger.info("Initializing database tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # 2. Start background worker loops
    stop_event = asyncio.Event()
    logger.info("Starting background workers...")
    event_worker_task = asyncio.create_task(event_processor_worker_loop(stop_event))
    dm_worker_task = asyncio.create_task(dm_worker_loop(stop_event))
    reconcile_worker_task = asyncio.create_task(reconciliation_worker_loop(stop_event))

    yield

    # 3. Gracefully shutdown background workers
    logger.info("Shutting down background workers...")
    stop_event.set()
    event_worker_task.cancel()
    dm_worker_task.cancel()
    reconcile_worker_task.cancel()
    await asyncio.gather(
        event_worker_task, dm_worker_task, reconcile_worker_task, return_exceptions=True
    )
    await engine.dispose()
    logger.info("Application shutdown complete.")


app = FastAPI(
    title="LinkPlease API",
    description="Automated DM response service for creator comments with un-reliable mock API resilience",
    version="1.0.0",
    lifespan=lifespan,
)

# Register endpoints
app.include_router(rules_router)
app.include_router(webhook_router)
app.include_router(stats_router)


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok"}


if __name__ == "__main__":
    import os
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=False)
