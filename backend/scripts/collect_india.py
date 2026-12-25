"""Refresh public Indian listings. Preview by default. Run from backend with -m scripts.collect_india."""
import argparse
from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
import time

import httpx
from app.database.session import SessionLocal
from app.providers import greenhouse, youth4work
from app.repositories.jobs import upsert_provider_jobs
from app.services.skills import extract_and_persist_job_skills

BOARDS = ("twilio mongodb stripe gitlab coinbase okta elastic rubrik newrelic groww databricks "
          "mixpanel fivetran netskope purestorage airbnb deliveroo zscaler datadog zenoti payoneer "
          "hackerrank falconx scaleai chargepoint contentstack dunnhumby zoominfo toast fourkites").split()


def sources(cache, cities, pages, boards_only=False):
    if cache:
        for file in ([] if boards_only else sorted(cache.glob("india-*.jsonl"))):
            with file.open(encoding="utf8") as stream:
                for line in stream:
                    yield None, json.loads(line)
        for file in sorted((cache / "boards").glob("*.json")):
            for row in json.loads(file.read_text(encoding="utf8")):
                yield file.stem, row
        return
    for city in (() if boards_only else (None, *cities)):
        for row in youth4work.fetch_pages(pages, city=city):
            yield None, row
        time.sleep(1.2)
    for board in BOARDS:
        try:
            for row in greenhouse.fetch_board(board):
                yield board, row
        except httpx.HTTPError as exc:
            print("Unavailable board", board, type(exc).__name__)
        time.sleep(1)


def collect(records, apply=False):
    jobs = {}
    errors = Counter()
    for board, row in records:
        try:
            item = greenhouse.normalize(board, row) if board else youth4work.normalize(row)
            if item and item.posted_at <= datetime.now(UTC):
                jobs[item.source, item.source_job_id] = item
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            errors[(board or "youth4work", type(exc).__name__)] += 1
    print("Unique by provider", Counter(j.source for j in jobs.values()), "Rejected", dict(errors))
    print("Top locations", Counter(j.location for j in jobs.values()).most_common(16))
    print("INR/year", Counter(j.location for j in jobs.values() if j.salary_min).most_common(20), flush=True)
    if not jobs:
        raise ValueError("No valid India listings")
    if not apply:
        return
    with SessionLocal() as session:
        records = upsert_provider_jobs(session, list(jobs.values()), commit=False)
        for i, job in enumerate(records, start=1):
            extract_and_persist_job_skills(session, job.id, commit=False)
            if i % 250 == 0:
                print("Processed", i, flush=True)
        session.commit()
        print("Synced", len(records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, help="Read downloaded JSONL and boards/*.json instead of fetching")
    parser.add_argument("--pages", type=int, default=50)
    parser.add_argument("--city", action="append", default=[])
    parser.add_argument("--boards-only", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    collect(sources(args.cache, args.city, args.pages, args.boards_only), args.apply)
