"""Listed vacancies from public employer career boards."""
from datetime import UTC, datetime

import httpx

from app.nlp.extractor import clean_description
from app.providers.base import ProviderJob
from app.providers.greenhouse import indian_location

BOARDS = {
    "ashby": {"notion": "Notion", "openai": "OpenAI", "zapier": "Zapier", "elevenlabs": "ElevenLabs"},
    "lever": {"coupa": "Coupa", "meesho": "Meesho"},
}


def fetch(source, board):
    if board not in BOARDS[source]:
        raise ValueError("Unknown employer")
    if source == "ashby":
        response = httpx.get(f"https://api.ashbyhq.com/posting-api/job-board/{board}",
                             params={"includeCompensation": "true"}, timeout=55)
    else:
        response = httpx.get(f"https://api.lever.co/v0/postings/{board}", params={"mode": "json"}, timeout=40)
    response.raise_for_status()
    data = response.json()
    rows = data["jobs"] if source == "ashby" else data
    if not isinstance(rows, list):
        raise ValueError("Unexpected job board response")
    return rows


def normalize(source, board, row):
    low = high = None
    if source == "ashby":
        if row.get("isListed") is not True:
            return None
        country = ((row.get("address") or {}).get("postalAddress") or {}).get("addressCountry")
        if country and country.lower() not in ("in", "india"):
            return None
        raw = row.get("location") or ""
        if not indian_location(raw) and not country:
            return None
        posted = datetime.fromisoformat(row["publishedAt"])
        title, url = row["title"], row["jobUrl"]
        key = url.rstrip("/").split("/")[-1]
        description = row.get("descriptionPlain") or ""
        kind = row.get("employmentType")
        basis = "published"
        ranges = [c for tier in (row.get("compensation") or {}).get("compensationTiers", [])
                  for c in tier["components"] if c.get("currencyCode") == "INR"
                  and c.get("compensationType") == "Salary" and c.get("interval") == "1 YEAR"]
        if len(ranges) == 1 and 0 < (ranges[0].get("minValue") or 0) <= (ranges[0].get("maxValue") or 0):
            low, high = ranges[0]["minValue"], ranges[0]["maxValue"]
    else:
        if row.get("country") != "IN":
            return None
        posted = datetime.fromtimestamp(row["createdAt"] / 1000, tz=UTC)
        raw = row["categories"].get("location") or ""
        title, url, key = row["text"], row["hostedUrl"], row["id"]
        description = (row.get("descriptionPlain") or "") + " " + " ".join(
            clean_description(item.get("content") or "") for item in row.get("lists", []))
        kind = row["categories"].get("commitment")
        basis = "created"
    if not url.startswith("https://") or not key or not posted.tzinfo:
        raise ValueError("Missing public posting details")
    return ProviderJob(
        source=source, source_job_id=f"{board}:{key}", company_name=BOARDS[source][board],
        title=title.strip(), source_url=url, country_code="IN", posted_at=posted,
        location=indian_location(raw + ", India"), employment_type=kind,
        description=description.strip() or None, description_is_snippet=not description.strip(),
        salary_min=low, salary_max=high, salary_period="year" if low else None,
        salary_currency="INR" if low else None, salary_is_predicted=False if low else None,
        metadata={"board": board, "original_city": raw, "date_basis": basis, "workplace": row.get("workplaceType")},
    )
