import datetime
import json
import os
from dataclasses import dataclass
from typing import List

import requests

QUOTA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quota_state.json")
MONTHLY_FREE_QUERIES = 100
SERPAPI_ENDPOINT = "https://serpapi.com/search"
RESULTS_PER_SERPAPI_PAGE = 100
REQUEST_TIMEOUT = 15


@dataclass
class ImageResult:
    thumbnail_url: str
    full_image_url: str
    source_page_url: str
    source_title: str


class QuotaExceededError(Exception):
    pass


class QuotaTracker:
    """Tracks SerpApi calls per local calendar month, matching SerpApi's
    free-tier reset (100 searches/month) so the user isn't surprised mid-run."""

    def __init__(self, monthly_limit: int = MONTHLY_FREE_QUERIES, path: str = QUOTA_PATH):
        self.monthly_limit = monthly_limit
        self.path = path
        self._state = self._load()

    def _this_month(self) -> str:
        today = datetime.date.today()
        return f"{today.year:04d}-{today.month:02d}"

    def _load(self) -> dict:
        if os.path.isfile(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                data = {}
        else:
            data = {}
        if data.get("month") != self._this_month():
            data = {"month": self._this_month(), "count": 0}
        return data

    def _save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._state, f, indent=2)

    def remaining_this_month(self) -> int:
        self._state = self._load()
        return max(0, self.monthly_limit - self._state.get("count", 0))

    def record_query(self):
        self._state = self._load()
        self._state["count"] = self._state.get("count", 0) + 1
        self._save()


def search_images_page(api_key: str, query: str, quota: QuotaTracker, page: int = 0) -> List[ImageResult]:
    """Fetches one SerpApi page (up to 100 image results) for the query.
    Consumes exactly one query against the monthly quota, regardless of how
    many images come back in the page."""
    if quota.remaining_this_month() <= 0:
        raise QuotaExceededError(
            "Monthly SerpApi search quota (100 free searches) is used up. It resets next calendar month."
        )

    params = {
        "engine": "google_images",
        "q": query,
        "api_key": api_key,
        "ijn": page,
    }
    response = requests.get(SERPAPI_ENDPOINT, params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    data = response.json()

    if "error" in data:
        raise RuntimeError(f"SerpApi error: {data['error']}")

    quota.record_query()

    results = []
    for item in data.get("images_results", []):
        results.append(
            ImageResult(
                thumbnail_url=item.get("thumbnail", ""),
                full_image_url=item.get("original", item.get("thumbnail", "")),
                source_page_url=item.get("link", ""),
                source_title=item.get("title", item.get("source", "")),
            )
        )
    return results
