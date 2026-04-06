from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List
from urllib.parse import urlparse
import hashlib
import httpx
import redis.asyncio as aioredis
from redis.exceptions import RedisError
import json
import os
from bs4 import BeautifulSoup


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
    title="Scraper Node",
    description="Web scraping service - extracts content from URLs",
    version="0.1.0",
    lifespan=lifespan,
)


# --- Response Models ---

class ScrapedItem(BaseModel):
    type: str   # e.g. "heading", "paragraph", "link"
    text: str
    url: str = ""  # only for links


class ScrapeResponse(BaseModel):
    url: str
    title: str
    data: List[ScrapedItem]


# --- Helpers ---

def validate_url(url: str) -> None:
    """
    Basic SSRF protection: only allow http/https URLs pointing at
    public hostnames (not localhost or private IP ranges).
    """
    try:
        parsed = urlparse(url)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid URL format")

    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="Only http and https URLs are allowed")

    hostname = parsed.hostname or ""
    # Block requests to localhost and common private/internal addresses
    blocked = ("localhost", "127.0.0.1", "::1", "0.0.0.0")
    if hostname.lower() in blocked or hostname.startswith("192.168.") \
            or hostname.startswith("10.") or hostname.startswith("172."):
        raise HTTPException(status_code=400, detail="Requests to internal addresses are not allowed")


def _cache_key(url: str) -> str:
    """Return a safe Redis cache key by hashing the raw URL."""
    url_hash = hashlib.sha256(url.encode()).hexdigest()
    return f"scraper:scrape:{url_hash}"


# --- Endpoints ---

@app.get("/")
async def root():
    return {
        "service": "scraper-node",
        "status": "running"
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/scrape", response_model=ScrapeResponse)
async def scrape(url: str):
    """
    Scrape a web page and return its title, headings, paragraphs and links.

    Results are cached in Redis for CACHE_TTL_SECONDS (default 10 minutes).

    Args:
        url: The full URL to scrape (e.g. https://example.com)

    Returns:
        Page title and a list of extracted content items.
    """
    validate_url(url)

    cache_key = _cache_key(url)

    # --- Try cache first ---
    if redis_client:
        try:
            cached = await redis_client.get(cache_key)
            if cached:
                return ScrapeResponse(**json.loads(cached))
        except RedisError:
            pass  # Cache miss on error; proceed to live fetch

    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            response = await client.get(url)
            response.raise_for_status()
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail=f"Could not reach URL: {exc}")
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code,
                            detail=f"URL returned an error: {exc}")

    soup = BeautifulSoup(response.text, "html.parser")

    # Page title
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else "No title"

    items: List[ScrapedItem] = []

    # Headings (h1 -> h3)
    for tag in soup.find_all(["h1", "h2", "h3"]):
        text = tag.get_text(strip=True)
        if text:
            items.append(ScrapedItem(type="heading", text=text))

    # First 5 paragraphs
    for tag in soup.find_all("p")[:5]:
        text = tag.get_text(strip=True)
        if text:
            items.append(ScrapedItem(type="paragraph", text=text))

    # First 10 links
    for tag in soup.find_all("a", href=True)[:10]:
        text = tag.get_text(strip=True)
        if text:
            items.append(ScrapedItem(type="link", text=text, url=tag["href"]))

    scrape_result = ScrapeResponse(url=url, title=title, data=items)

    # --- Store in cache ---
    if redis_client:
        try:
            await redis_client.setex(
                cache_key, CACHE_TTL_SECONDS,
                json.dumps(scrape_result.model_dump())
            )
        except RedisError:
            pass  # Non-fatal: cache write failure

    return scrape_result
