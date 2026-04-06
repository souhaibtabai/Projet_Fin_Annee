from contextlib import asynccontextmanager
from fastapi import FastAPI
from pydantic import BaseModel
from typing import List
import hashlib
import redis.asyncio as aioredis
from redis.exceptions import RedisError
import json
import os


# --- Config from environment variables ---
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_ENABLED = os.getenv("REDIS_ENABLED", "true").lower() != "false"
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "600"))  # 10 minutes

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
    title="Ranker Node",
    description="Ranking service - scores and sorts scraped content items",
    version="0.1.0",
    lifespan=lifespan,
)


# --- Request / Response Models ---

class Item(BaseModel):
    type: str
    text: str
    url: str = ""


class RankResponse(BaseModel):
    total: int
    ranked_items: List[Item]


# --- Helpers ---

def score_item(item: Item) -> int:
    """
    Simple scoring rule (beginner-friendly):
    - Headings are more important than paragraphs, which beat links.
    - Within the same type, longer text gets a higher score.
    """
    type_bonus = {"heading": 100, "paragraph": 50, "link": 10}
    base = type_bonus.get(item.type, 0)
    return base + len(item.text)


def _cache_key(items: List[Item]) -> str:
    """Return a stable Redis cache key derived from the list of items."""
    payload = json.dumps([item.model_dump() for item in items], sort_keys=True)
    items_hash = hashlib.sha256(payload.encode()).hexdigest()
    return f"ranker:rank:{items_hash}"


# --- Endpoints ---

@app.get("/")
async def root():
    return {
        "service": "ranker-node",
        "status": "running"
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/rank", response_model=RankResponse)
async def rank(items: List[Item]):
    """
    Rank a list of content items by importance.

    Results are cached in Redis for CACHE_TTL_SECONDS (default 10 minutes).

    Scoring:
    - Headings score highest (100 + text length)
    - Paragraphs score medium (50 + text length)
    - Links score lowest (10 + text length)

    Returns items sorted from highest to lowest score.
    """
    cache_key = _cache_key(items)

    # --- Try cache first ---
    if redis_client:
        try:
            cached = await redis_client.get(cache_key)
            if cached:
                return RankResponse(**json.loads(cached))
        except RedisError:
            pass  # Cache miss on error; proceed to live computation

    ranked = sorted(items, key=score_item, reverse=True)
    rank_result = RankResponse(total=len(ranked), ranked_items=ranked)

    # --- Store in cache ---
    if redis_client:
        try:
            await redis_client.setex(
                cache_key, CACHE_TTL_SECONDS,
                json.dumps(rank_result.model_dump())
            )
        except RedisError:
            pass  # Non-fatal: cache write failure

    return rank_result
