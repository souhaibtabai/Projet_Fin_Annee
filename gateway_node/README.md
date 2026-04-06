# Gateway Node

API Gateway service that orchestrates requests between scraper and ranker microservices.

## Features

- Routes requests to appropriate microservices
- Health monitoring for all services
- Inter-service communication with error handling
- Redis caching for `GET /scrape-and-rank` (single async client, URL-hash cache keys)

## Endpoints

### `GET /`
Service information and configuration

### `GET /health`
Health check for gateway service

### `GET /services/health`
Check health status of all downstream services (scraper, ranker, redis)

### `GET /scrape-and-rank`
Complete workflow that:
1. Checks Redis cache by hashed URL key
2. Calls scraper service to extract data from URL
3. Sends scraped data to ranker service
4. Caches the result in Redis
5. Returns ranked results with a `from_cache` flag

**Parameters:**
- `url` (query param): URL to scrape

**Example:**
```bash
curl "http://localhost:8000/scrape-and-rank?url=https://example.com"
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SCRAPER_URL` | `http://localhost:8001` | Scraper service URL |
| `RANKER_URL` | `http://localhost:8002` | Ranker service URL |
| `REDIS_HOST` | `localhost` | Redis host |
| `REDIS_PORT` | `6379` | Redis port |
| `REDIS_DB` | `0` | Redis database index |
| `REDIS_ENABLED` | `true` | Set to `false` to disable caching |
| `CACHE_TTL_SECONDS` | `300` | Cache TTL in seconds (5 minutes) |

## Dependencies

- `fastapi` - Web framework
- `uvicorn` - ASGI server
- `httpx` - Async HTTP client for inter-service communication
- `redis>=5.0.0` - Async Redis client (`redis.asyncio`)

## Development

```bash
uv sync
uv run uvicorn main:app --reload --port 8000
```
