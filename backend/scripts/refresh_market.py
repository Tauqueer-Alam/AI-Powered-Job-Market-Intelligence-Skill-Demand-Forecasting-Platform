"""Refresh only the public India feeds. Preview unless explicitly run with --publish."""
import time
import argparse
from collections import Counter
from datetime import UTC, datetime
import os

import httpx
from app.models import Job
from app.providers import greenhouse, youth4work
from app.services.skills import extract_job_evidence
from app.services.refresh import FeedItem, FeedBatch
from scripts.collect_india import BOARDS


def fetch():
    jobs, boards = {}, {}
    rejected = Counter()
    now = datetime.now(UTC)
    for board in BOARDS:
        try:
            rows = greenhouse.fetch_board(board)
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            print("Skipped board", board, type(exc).__name__)
            continue
        found = {}
        for row in rows:
            try:
                job = greenhouse.normalize(board, row)
                if job and job.posted_at <= now:
                    found[job.source_job_id] = job
            except (KeyError, TypeError, ValueError, AttributeError):
                rejected[board] += 1
        if not rejected[board]:
            boards[board] = len(found)
        jobs.update({("greenhouse", key): item for key, item in found.items()})
    try:
        for row in youth4work.fetch_pages(12):
            try:
                job = youth4work.normalize(row)
                if job.posted_at <= now:
                    jobs[job.source, job.source_job_id] = job
            except (KeyError, TypeError, ValueError, AttributeError):
                rejected["youth4work"] += 1
    except (httpx.HTTPError, ValueError) as exc:
        print("Youth4work pagination interrupted", type(exc).__name__)
    print("Rejected invalid records", sum(rejected.values()))
    return list(jobs.values()), boards


def prepare(item):
    row = Job(title=item.title, source=item.source, description=item.description,
              description_is_snippet=item.description_is_snippet, source_metadata=item.metadata)
    return FeedItem(job=item, skills={m.canonical_name: m.confidence for m in extract_job_evidence(row)})


def publish(items, observations):
    from itertools import batched

    host = "https://talenttrend-api-tauqueer.onrender.com"
    with httpx.Client(timeout=105) as client:
        # Allow a sleeping web service to wake before requesting a short-lived identity.
        for retry in range(4):
            try:
                client.get(host + "/api/ready").raise_for_status()
                break
            except httpx.HTTPError:
                if retry == 3:
                    raise
                time.sleep(15)
        token = None
        for chunk in batched(items, 75):
            batch = FeedBatch(items=list(chunk))
            if not token or time.monotonic() >= renew_at:
                response = client.get(
                    os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=talenttrend-feed",
                    headers={"Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]},
                )
                response.raise_for_status()
                token = response.json()["value"]
                renew_at = time.monotonic() + 120
            send_batch(client, host, batch, token)
        # Publish observations only once all job batches were acknowledged.
        send_batch(client, host, FeedBatch(items=[], boards=observations), token)


def send_batch(client, host, batch, token):
    for retry in range(3):
        try:
            response = client.post(host + "/api/v1/feed/refresh", content=batch.model_dump_json(),
                                   headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
            if response.status_code < 500:
                response.raise_for_status()
                print("Accepted", response.json())
                return
            response.raise_for_status()
        except httpx.HTTPError as exc:
            if retry == 2 or (isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500):
                raise
            time.sleep(8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    jobs, observations = fetch()
    totals = Counter(item.source for item in jobs)
    print("Checked", dict(totals), "complete boards", len(observations), flush=True)
    if not jobs:
        raise SystemExit("No listings received. No changes made.")
    items = [prepare(job) for job in jobs]
    if args.publish:
        publish(items, observations)
    if not totals["greenhouse"] or not totals["youth4work"]:
        raise SystemExit("A feed returned no valid records. Check the source.")
