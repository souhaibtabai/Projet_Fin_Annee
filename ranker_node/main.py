from fastapi import FastAPI
from pydantic import BaseModel
from typing import List


app = FastAPI(
    title="Ranker Node",
    description="Ranking service - scores and sorts scraped content items",
    version="0.1.0"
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

    Scoring:
    - Headings score highest (100 + text length)
    - Paragraphs score medium (50 + text length)
    - Links score lowest (10 + text length)

    Returns items sorted from highest to lowest score.
    """
    ranked = sorted(items, key=score_item, reverse=True)
    return RankResponse(total=len(ranked), ranked_items=ranked)
