from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from typing import Any
import hashlib
import httpx
import redis.asyncio as aioredis
from redis.exceptions import RedisError
import json
import os


# --- Config from environment variables ---
SCRAPER_URL = os.getenv("SCRAPER_URL", "http://localhost:8001")
RANKER_URL = os.getenv("RANKER_URL", "http://localhost:8002")
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_ENABLED = os.getenv("REDIS_ENABLED", "true").lower() != "false"
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "300"))

# Module-level Redis client; populated at startup.
redis_client: aioredis.Redis | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create a single Redis client at startup and close it on shutdown."""
    global redis_client
    if REDIS_ENABLED:
        try:
            client = aioredis.Redis(
                host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB,
                decode_responses=True
            )
            await client.ping()
            redis_client = client
        except RedisError:
            redis_client = None
    yield
    if redis_client:
        await redis_client.aclose()


app = FastAPI(
    title="Gateway Node",
    description="API Gateway that orchestrates the scraper and ranker services",
    version="0.1.0",
    lifespan=lifespan,
)


def _cache_key(url: str) -> str:
    """Return a safe Redis cache key by hashing the raw URL."""
    url_hash = hashlib.sha256(url.encode()).hexdigest()
    return f"gateway:scrape-and-rank:{url_hash}"


# --- Endpoints ---

@app.get("/")
async def root():
    return {
        "service": "gateway-node",
        "status": "running",
        "scraper_url": SCRAPER_URL,
        "ranker_url": RANKER_URL,
        "redis_host": REDIS_HOST
    }


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy"}


@app.get("/services/health")
async def check_services_health():
    """Check health of all downstream services"""
    health_status = {
        "gateway": "healthy",
        "scraper": "unknown",
        "ranker": "unknown",
        "redis": "unknown"
    }

    # Check Redis
    if redis_client:
        try:
            await redis_client.ping()
            health_status["redis"] = "healthy"
        except RedisError:
            health_status["redis"] = "unavailable"
    else:
        health_status["redis"] = "unavailable"

    async with httpx.AsyncClient(timeout=5.0) as client:
        # Check scraper
        try:
            response = await client.get(f"{SCRAPER_URL}/health")
            health_status["scraper"] = "healthy" if response.status_code == 200 else "unhealthy"
        except Exception as e:
            health_status["scraper"] = f"error: {str(e)}"

        # Check ranker
        try:
            response = await client.get(f"{RANKER_URL}/health")
            health_status["ranker"] = "healthy" if response.status_code == 200 else "unhealthy"
        except Exception as e:
            health_status["ranker"] = f"error: {str(e)}"

    return health_status


@app.get("/scrape-and-rank")
async def scrape_and_rank(url: str) -> Any:
    """
    Complete workflow: scrape a URL and return ranked results.

    Results are cached in Redis for CACHE_TTL_SECONDS (default 5 minutes) to
    avoid repeating the same scrape for the same URL.

    Args:
        url: URL to scrape

    Returns:
        Ranked content items extracted from the page.
    """
    cache_key = _cache_key(url)

    # --- Try cache first ---
    if redis_client:
        try:
            cached = await redis_client.get(cache_key)
            if cached:
                result = json.loads(cached)
                result["from_cache"] = True
                return result
        except RedisError:
            pass  # Cache miss on error; proceed to live fetch

    # --- Call scraper ---
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            scrape_response = await client.get(
                f"{SCRAPER_URL}/scrape",
                params={"url": url}
            )
            scrape_response.raise_for_status()
            scrape_data = scrape_response.json()

            # --- Call ranker if there is data ---
            ranked_items = []
            if scrape_data.get("data"):
                rank_response = await client.post(
                    f"{RANKER_URL}/rank",
                    json=scrape_data["data"]
                )
                rank_response.raise_for_status()
                rank_data = rank_response.json()
                ranked_items = rank_data.get("ranked_items", [])

            result = {
                "success": True,
                "url": url,
                "title": scrape_data.get("title", ""),
                "scraped_items": len(scrape_data.get("data", [])),
                "ranked_results": ranked_items,
                "from_cache": False
            }

            # --- Store in cache ---
            if redis_client:
                try:
                    await redis_client.setex(cache_key, CACHE_TTL_SECONDS, json.dumps(result))
                except RedisError:
                    pass  # Non-fatal: cache write failure

            return result

    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Service error: {str(e)}"
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Service unavailable: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Internal error: {str(e)}"
        )
