from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import re

from dotenv import dotenv_values
from sqlalchemy import create_engine, text

from app.providers.jsearch import JSearchClient
from app.nlp.extractor import get_skill_extractor


ROOT = Path(__file__).resolve().parents[2]
env = dotenv_values(ROOT / ".env")
queries = [
    "Python Developer",
    "Machine Learning Engineer",
    "AI Engineer",
    "Data Scientist",
    "Backend Developer",
]

client = JSearchClient(
    api_key=env["JSEARCH_API_KEY"],
    api_host=env.get("JSEARCH_API_HOST", "jsearch.p.rapidapi.com"),
    requests_per_minute=10,
    timeout_seconds=30,
)

rows = []
request_count = 0
errors = []
with client:
    for query in queries:
        try:
            request_count += 1
            page = client.search(
                country="gb",
                title=query,
                keywords=None,
                location=None,
                page=1,
                page_size=10,
            )
            for job in page.jobs:
                rows.append({"query": query, "job": job})
        except Exception as exc:
            errors.append({"query": query, "status": getattr(exc, "status_code", None), "code": getattr(exc, "code", type(exc).__name__)})

extractor = get_skill_extractor()


def normalize(value):
    return re.sub(r"[^a-z0-9]+", " ", (value or "").casefold()).strip()


dedup = {}
skill_counts = Counter()
descriptions = []
usable_descriptions = 0
jobs_with_skills = 0
salary_complete = 0
salary_any = 0
job_records = []

for row in rows:
    job = row["job"]
    description = job.description or ""
    if description.strip():
        usable_descriptions += 1
        descriptions.append(description)
    extracted = extractor.extract(description)
    if extracted:
        jobs_with_skills += 1
        skill_counts.update(item.canonical_name for item in extracted)

    if job.salary_currency and job.salary_period and (job.salary_min is not None or job.salary_max is not None):
        salary_complete += 1
    if job.salary_currency or job.salary_period or job.salary_min is not None or job.salary_max is not None:
        salary_any += 1

    identity = (
        normalize(job.source_url),
        normalize(job.company_name),
        normalize(job.title),
        normalize(job.location),
    )
    if identity[0]:
        key = ("url", identity[0])
    else:
        key = ("fields", *identity[1:])
    dedup.setdefault(key, []).append(job.source_job_id)

    job_records.append({
        "query": row["query"],
        "provider_id": job.source_job_id,
        "title": job.title,
        "company": job.company_name,
        "location": job.location,
        "description_length": len(description),
        "description_complete": bool(description.strip()),
        "job_url": job.source_url,
        "salary_currency": job.salary_currency,
        "salary_period": job.salary_period,
        "salary_min": str(job.salary_min) if job.salary_min is not None else None,
        "salary_max": str(job.salary_max) if job.salary_max is not None else None,
        "extracted_skills": [item.canonical_name for item in extracted],
    })

# Cross-check provider URL and normalized title/company/location against stored Adzuna jobs.
database_url = env["DATABASE_URL"]
engine = create_engine(database_url)
with engine.connect() as conn:
    adzuna_jobs = conn.execute(text("select source_job_id,title,company_id,location,source_url from jobs where source='adzuna'")).mappings().all()
    adzuna_companies = conn.execute(text("select id,name from companies")).mappings().all()
    company_names = {row["id"]: row["name"] for row in adzuna_companies}

cross_duplicates = 0
stored_cross_matches = []
for record in job_records:
    record_url = normalize(record["job_url"])
    record_company = normalize(record["company"])
    record_title = normalize(record["title"])
    record_location = normalize(record["location"])
    matched = False
    for stored in adzuna_jobs:
        same_url = record_url and normalize(stored["source_url"])
        if same_url and record_url == normalize(stored["source_url"]):
            matched = True
        stored_company = normalize(company_names.get(stored["company_id"]))
        if record_company and record_title and stored_company and normalize(stored["title"]):
            if record_company == stored_company and record_title == normalize(stored["title"]):
                same_location = not record_location or not normalize(stored["location"]) or record_location == normalize(stored["location"])
                if same_location:
                    matched = True
        if matched:
            cross_duplicates += 1
            stored_cross_matches.append(record["provider_id"])
            break

sample_duplicates = sum(len(ids) - 1 for ids in dedup.values() if len(ids) > 1)
unique_in_sample = len(dedup)

# Compare Adzuna persisted data.
with engine.connect() as conn:
    adzuna = conn.execute(text("select count(*) jobs,count(description) descriptions,sum(case when description_is_snippet then 1 else 0 end) snippets,count(salary_currency) currencies,count(salary_period) periods,count(salary_min) mins,count(salary_max) maxs from jobs where source='adzuna'")).mappings().first()
    adzuna_skills = conn.execute(text("select count(distinct job_id) jobs,count(*) links from job_skills js join jobs j on j.id=js.job_id where j.source='adzuna'")).mappings().first()

report = {
    "queries": queries,
    "api_requests": request_count,
    "request_errors": errors,
    "jobs_returned": len(job_records),
    "unique_provider_ids_in_sample": len({record["provider_id"] for record in job_records}),
    "jobs_with_usable_descriptions": usable_descriptions,
    "usable_description_rate": round(usable_descriptions / len(job_records), 4) if job_records else 0,
    "average_description_length": round(sum(record["description_length"] for record in job_records) / len(job_records), 1) if job_records else 0,
    "jobs_with_extracted_skills": jobs_with_skills,
    "extraction_success_rate": round(jobs_with_skills / len(job_records), 4) if job_records else 0,
    "average_extracted_skills_per_job": round(sum(len(record["extracted_skills"]) for record in job_records) / len(job_records), 2) if job_records else 0,
    "most_common_skills": skill_counts.most_common(20),
    "salary_any_fields": salary_any,
    "salary_complete_currency_period_and_bound": salary_complete,
    "within_sample_duplicate_rows": sample_duplicates,
    "unique_job_signatures_in_sample": unique_in_sample,
    "cross_provider_matches_against_adzuna": cross_duplicates,
    "cross_provider_match_provider_ids": stored_cross_matches,
    "adzuna_comparison": dict(adzuna),
    "adzuna_skill_comparison": dict(adzuna_skills),
    "jobs": job_records,
}
print(json.dumps(report, indent=2, default=str))
