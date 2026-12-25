"""India job feed. See https://blogs.youth4work.com/knowledgebase/free-jobs-api-india/."""
import re
import time
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import urlparse

import httpx

from app.providers.base import ProviderJob

SEARCH_URL = "https://mcp.youth4work.com/api/v1/public/tools/search_jobs"


def annual_inr(raw: str | None) -> tuple[Decimal | None, Decimal | None]:
    """Keep only unambiguous LPA ranges. Do not average an unspecified zero floor."""
    match = re.fullmatch(r"(\d{1,3}(?:\.\d{1,2})?)\s*[-–]\s*(\d{1,3}(?:\.\d{1,2})?)", str(raw).strip())
    if match:
        low, high = (Decimal(part) * 100_000 for part in match.groups())
        if 0 < low <= high:
            return low, high
    return None, None


def normalize(row: dict) -> ProviderJob:
    from app.services.markets import canonical_city

    low, high = annual_inr(row.get("salaryLakhsPerYear"))
    url = row["url"]
    parsed = urlparse(url)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".youth4work.com"):
        raise ValueError("Unexpected Youth4work link")
    skills = (row.get("skills") or "").strip()
    return ProviderJob(
        source="youth4work", source_job_id=str(int(row["id"])),
        title=row["title"].strip(), company_name=row.get("company"),
        location=canonical_city(row.get("city")), country_code="IN",
        description=f"Listed skills: {skills}" if skills else None, description_is_snippet=True,
        employment_type=row.get("type"), source_url=url,
        salary_min=low, salary_max=high, salary_currency="INR" if low else None,
        salary_period="year" if low else None, salary_is_predicted=False if low else None,
        posted_at=datetime.strptime(row["posted"], "%Y-%m-%d").replace(tzinfo=UTC),
        metadata={"listed_skills": skills, "original_city": row.get("city"),
                  "salary_lpa": row.get("salaryLakhsPerYear"), "experience": row.get("experienceYears")},
    )


def fetch_pages(pages: int = 50, *, city: str | None = None):
    if not 1 <= pages <= 50:
        raise ValueError("Youth4work allows pages 1–50")
    with httpx.Client(timeout=30) as client:
        for page in range(1, pages + 1):
            payload = {"page": page}
            if city:
                payload["city"] = city
            for attempt in range(3):
                try:
                    response = client.post(SEARCH_URL, json=payload)
                    response.raise_for_status()
                    break
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code < 500 or attempt == 2:
                        raise
                except httpx.TransportError:
                    if attempt == 2:
                        raise
                time.sleep(2 ** (attempt + 1))
            data = response.json()
            if data.get("page") != page or not isinstance(data.get("results"), list):
                raise ValueError("Unexpected Youth4work response")
            yield from data["results"]
            if not data.get("hasMore"):
                break
            time.sleep(1.15)
