# Ranker Node

Ranking and scoring microservice for processing and ordering scraped content items.

## Features

- Score-based ranking (headings > paragraphs > links, boosted by text length)
- Redis caching of ranking results by input hash (default TTL: 10 minutes)
- Future: ML-based ranking, personalization

## Endpoints

### `GET /`
Service information

### `GET /health`
Health check endpoint

### `POST /rank`
Rank a list of content items by importance. Returns cached result when available.

**Request Body:**
```json
[
  {"type": "heading", "text": "Example Domain", "url": ""},
  {"type": "paragraph", "text": "This domain is for use...", "url": ""},
  {"type": "link", "text": "More information...", "url": "https://www.iana.org/domains/reserved"}
]
```

**Response:**
```json
{
  "total": 3,
  "ranked_items": [
    {"type": "heading", "text": "Example Domain", "url": ""},
    {"type": "paragraph", "text": "This domain is for use...", "url": ""},
    {"type": "link", "text": "More information...", "url": "https://www.iana.org/domains/reserved"}
  ]
}
```

## Scoring

| Type | Base Score | Final Score |
|------|-----------|-------------|
| `heading` | 100 | 100 + len(text) |
| `paragraph` | 50 | 50 + len(text) |
| `link` | 10 | 10 + len(text) |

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
- `redis>=5.0.0` - Async Redis client (`redis.asyncio`)

## Development

```bash
uv sync
uv run uvicorn main:app --reload --port 8000
```
