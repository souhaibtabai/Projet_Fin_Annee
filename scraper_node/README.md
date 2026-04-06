# Scraper Node

Web scraping microservice for extracting data from URLs.

## Features

- SSRF-safe URL validation (blocks localhost and private IP ranges)
- HTML content extraction (headings, paragraphs, links) via BeautifulSoup4
- Redis caching of scrape results by URL hash (default TTL: 10 minutes)
- Future: JavaScript rendering, proxy support, rate limiting

## Endpoints

### `GET /`
Service information

### `GET /health`
Health check endpoint

### `GET /scrape`
Scrape data from a given URL. Returns cached result when available.

**Parameters:**
- `url` (query param): URL to scrape

**Response:**
```json
{
  "url": "https://example.com",
  "title": "Example Domain",
  "data": [
    {"type": "heading", "text": "Example Domain", "url": ""},
    {"type": "paragraph", "text": "This domain is for use...", "url": ""},
    {"type": "link", "text": "More information...", "url": "https://www.iana.org/domains/reserved"}
  ]
}
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `REDIS_HOST` | `redis` | Redis host |
| `REDIS_PORT` | `6379` | Redis port |
| `REDIS_DB` | `0` | Redis database index |
| `REDIS_ENABLED` | `true` | Set to `false` to disable caching |
| `CACHE_TTL_SECONDS` | `600` | Cache TTL in seconds (10 minutes) |

## Dependencies

- `fastapi` - Web framework
- `uvicorn` - ASGI server
- `httpx` - Async HTTP client
- `beautifulsoup4` - HTML parsing
- `redis>=5.0.0` - Async Redis client (`redis.asyncio`)

## Development

```bash
uv sync
uv run uvicorn main:app --reload --port 8000
```
