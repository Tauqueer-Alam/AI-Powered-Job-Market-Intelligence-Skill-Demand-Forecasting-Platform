"""Refresh only the public India feeds. Preview unless explicitly run with --publish."""
import time
import base64
from pathlib import Path
import argparse
from collections import Counter
from datetime import UTC, datetime
import os

import httpx
from app.models import Job
from app.providers import greenhouse, youth4work, employers
from app.services.skills import extract_job_evidence
from app.services.refresh import FeedItem, FeedBatch, Check
from scripts.collect_india import BOARDS


EXTRA_BOARDS = "inmobi samsara appian qualtrics celonis sumologic turing point72 gleanwork yext figma".split()


def fetch():
    jobs, boards, checks = {}, {}, []
    now = datetime.now(UTC)
    providers = {"greenhouse": [*BOARDS, *EXTRA_BOARDS], **employers.BOARDS, "youth4work": ["latest"]}
    for source, names in providers.items():
        for board in names:
            found, rejected = {}, 0
            reason = None
            try:
                if source == "greenhouse":
                    rows = greenhouse.fetch_board(board)
                elif source == "youth4work":
                    rows = youth4work.fetch_pages(12)
                else:
                    rows = employers.fetch(source, board)
                for row in rows:
                    try:
                        if source == "greenhouse":
                            job = greenhouse.normalize(board, row)
                        elif source == "youth4work":
                            job = youth4work.normalize(row)
                        else:
                            job = employers.normalize(source, board, row)
                        if job:
                            if not job.posted_at or job.posted_at > now:
                                rejected += 1
                            else:
                                found[job.source_job_id] = job
                    except (TypeError, KeyError, ValueError, AttributeError, OverflowError):
                        rejected += 1
                if rejected:
                    reason = f"{rejected} invalid or future-dated records"
                elif source == "youth4work" and not found:
                    reason = "Empty sample"
            except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                reason = type(exc).__name__
            status = ("partial" if found else "failed") if reason else (
                "sample" if source == "youth4work" else "complete")
            if source == "greenhouse" and status == "complete":
                boards[board] = len(found)
            checks.append(Check(source=source, board=board, status=status, listings=len(found), reason=reason))
            if reason:
                print("Feed check", source, board, status, reason)
            jobs.update({(source, key): item for key, item in found.items()})
    return list(jobs.values()), boards, checks


def prepare(item):
    row = Job(title=item.title, source=item.source, description=item.description,
              description_is_snippet=item.description_is_snippet, source_metadata=item.metadata)
    return FeedItem(job=item, skills={m.canonical_name: m.confidence for m in extract_job_evidence(row)})


def embed(items):
    from app.assistant.minilm import MiniLMEncoder, download_model

    directory = Path(os.environ.get("MINILM_DIRECTORY", ".cache/collector-minilm"))
    if "MINILM_DIRECTORY" not in os.environ:
        download_model(directory)
    encoder = MiniLMEncoder(directory)
    for i in range(0, len(items), 32):
        batch = items[i:i + 32]
        texts = [f"{r.job.title} {r.job.location}. {', '.join(r.skills)}. {(r.job.description or '')[:2000]}"
                 for r in batch]
        for row, vector in zip(batch, encoder.encode(texts), strict=True):
            row.embedding = base64.b64encode(vector.astype("<f4").tobytes()).decode("ascii")


def publish(items, observations, checks, started_at):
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
        # Finalize checks only after all batches have been acknowledged.
        batches = [FeedBatch(items=list(chunk)) for chunk in batched(items, 60)]
        batches.append(FeedBatch(items=[], boards=observations, checks=checks, started_at=started_at))
        for batch in batches:
            if not token or time.monotonic() >= renew_at:
                response = client.get(
                    os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=talenttrend-feed",
                    headers={"Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]},
                )
                response.raise_for_status()
                token = response.json()["value"]
                renew_at = time.monotonic() + 120
            send_batch(client, host, batch, token)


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
    started_at = datetime.now(UTC)
    jobs, observations, checks = fetch()
    totals = Counter(item.source for item in jobs)
    print("Checked", dict(totals), "complete boards", len(observations), flush=True)
    items = [prepare(job) for job in jobs]
    if args.publish:
        if items:
            embed(items)
        publish(items, observations, checks, started_at)
    if not all(totals[src] for src in ("greenhouse", "youth4work", "ashby", "lever")):
        raise SystemExit("A feed returned no valid records. Check the source.")
    if any(c.reason for c in checks):
        print("::warning::Some boards could not be checked completely. See feed checks above.")
