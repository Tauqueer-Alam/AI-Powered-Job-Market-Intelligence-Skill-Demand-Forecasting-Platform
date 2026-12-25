"""Public employer job boards. Use first_published, never the last edit date."""
from datetime import datetime
from html import unescape
import re
from urllib.parse import urlparse

import httpx

from app.nlp.extractor import clean_description
from app.providers.base import ProviderJob
from app.services.markets import canonical_city, CITY_PATTERN


def indian_location(raw: str) -> str | None:
    cities = list(dict.fromkeys(canonical_city(m.group()) for m in CITY_PATTERN.finditer(raw)))
    if cities:
        return " | ".join(cities)
    if re.search(r"\bindia\b", raw, re.I):
        return "Remote India" if re.search("remote", raw, re.I) else "India (unspecified)"
    return None


def annual_inr(description: str):
    # Ignore benefits, equity, monthly stipends and pay ranges with ambiguous units.
    match = re.search(
        r"\bannual (?:base )?(?:salary|pay) range(?: \(excluding equity and bonus\))?"
        r"(?: for this position is)?\s*:?\s*₹([\d,]+)\s*[-–—]\s*₹([\d,]+)\s*INR\b",
        description, re.I,
    )
    if match:
        low, high = (int(v.replace(",", "")) for v in match.groups())
        if 10_000 <= low <= high < 10**12:
            return low, high
    return None, None


def normalize(board: str, row: dict) -> ProviderJob | None:
    original = row["location"]["name"]
    city = indian_location(original)
    if not city or not row.get("first_published"):
        return None
    if urlparse(row["absolute_url"]).scheme != "https":
        raise ValueError("A valid application link is required")
    description = clean_description(unescape(row.get("content") or ""))
    low, high = annual_inr(description)
    return ProviderJob(
        source="greenhouse", source_job_id=f"{board}:{int(row['id'])}",
        title=unescape(row["title"]).strip(), company_name=row.get("company_name") or board,
        country_code="IN", location=city, source_url=row["absolute_url"],
        posted_at=datetime.fromisoformat(row["first_published"]),
        salary_min=low, salary_max=high, salary_currency="INR" if low else None,
        salary_period="year" if low else None, salary_is_predicted=False if low else None,
        description=description or None, description_is_snippet=not description,
        metadata={"board": board, "original_city": original},
    )


def fetch_board(board: str):
    if not re.fullmatch("[a-z0-9_-]+", board):
        raise ValueError("Invalid public board name")
    response = httpx.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
                         params={"content": "true"}, timeout=45)
    response.raise_for_status()
    return response.json()["jobs"]
