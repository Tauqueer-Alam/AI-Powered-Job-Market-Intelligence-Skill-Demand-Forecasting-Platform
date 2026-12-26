"""Conservative cross-feed identity checks and listing availability."""
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit, parse_qsl, urlencode
import re

from sqlalchemy import case, func, select, update
from app.models import Job, Company
from app.models.entities import FeedCheck
from app.repositories.jobs import _insert, _normalized_company_name


def keys(url, company, title, location, posted):
    if url:
        u = urlsplit(url)
        params = sorted((k, v) for k, v in parse_qsl(u.query)
                        if not k.startswith("utm_") and k not in {"source", "ref", "gh_src"})
        if (u.path.strip("/") and len(u.path.strip("/").split("/")) > 1) or params:
            yield ("url", u.hostname, u.path.rstrip("/"), urlencode(params))
    if company and location and posted:
        day = posted.astimezone(UTC).date() if posted.tzinfo else posted.date()
        yield ("role", _normalized_company_name(company), " ".join(title.casefold().split()),
               location.casefold().strip(), day)


def unique_items(session, items):
    # Do not merge separate requisitions posted to the same employer board.
    companies = {_normalized_company_name(i.job.company_name or "") for i in items}
    hosts = {urlsplit(i.job.source_url).hostname for i in items}
    sources = {i.job.source for i in items}
    from sqlalchemy import or_
    seen = {}
    if items:
        rows = session.execute(select(Job.source, Job.source_url, Company.name, Job.title,
                                      Job.location, Job.posted_at).outerjoin(Company).where(
            Job.source != "demo",
            *([Job.source.not_in(sources)] if len(sources) == 1 else []),
            or_(Company.normalized_name.in_(companies),
                *(Job.source_url.startswith("https://" + host + "/", autoescape=True) for host in hosts if host))))
        for source, *fields in rows:
            for key in keys(*fields):
                seen.setdefault(key, source)
    for item in items:
        j = item.job
        identities = list(keys(j.source_url, j.company_name, j.title, j.location, j.posted_at))
        if any(seen.get(key, j.source) != j.source for key in identities):
            continue
        for key in identities:
            seen[key] = j.source
        yield item


def availability():
    now = datetime.now(UTC)
    return case(
        (Job.expires_at <= now, "expired"),
        (Job.removed_at.is_not(None), "removed"),
        (Job.missing_since.is_not(None), "unverified"),
        (Job.last_seen_at >= now - timedelta(hours=48), "active"),
        else_="unverified",
    )


def status(job):
    now = datetime.now(UTC)
    if job.expires_at and job.expires_at.replace(tzinfo=UTC) <= now:
        return "expired"
    if job.removed_at:
        return "removed"
    if job.missing_since or job.last_seen_at.replace(tzinfo=UTC) < now - timedelta(hours=48):
        return "unverified"
    return "active"


def work_details(job):
    context = " ".join(str(x or "") for x in (
        job.metadata.get("workplace"), job.metadata.get("original_city"), job.title, job.location))
    mode = next((name for name, pattern in [
        ("hybrid", r"\bhybrid\b"), ("remote", r"\bremote\b|\bwork from home\b"),
        ("on-site", r"\bon[- ]?site\b|\bwork from office\b"),
    ] if re.search(pattern, context, re.I)), None)
    kind = next((name for name, pattern in [
        ("internship", r"\bintern(ship)?\b"), ("full-time", r"\bfull[- ]?time\b"),
        ("part-time", r"\bpart[- ]?time\b"),
    ] if re.search(pattern, f"{job.title} {job.employment_type or ''}", re.I)), job.employment_type)
    return mode, kind


def record_checks(session, checks, now, started_at):
    if not checks:
        return
    day = started_at.date()
    dialect = session.get_bind().dialect.name
    stmt = _insert(FeedCheck, dialect).values([
        dict(day=day, checked_at=now, **c.model_dump()) for c in checks
    ])
    session.execute(stmt.on_conflict_do_update(
        index_elements=["day", "source", "board"],
        set_={key: getattr(stmt.excluded, key) for key in ("checked_at", "status", "listings", "reason")}))
    for source in {c.source for c in checks}:
        boards = [c.board for c in checks if c.source == source and c.status == "complete"]
        if not boards or source == "youth4work":
            continue
        missing = update(Job).where(
            Job.source == source, Job.source_metadata["board"].as_string().in_(boards),
            Job.last_seen_at < started_at, Job.removed_at.is_(None))
        # Only two successful full checks on different days can confirm removal.
        session.execute(missing.values(
            removed_at=case((Job.missing_since < day, now), else_=None),
            missing_since=func.coalesce(Job.missing_since, day),
        ))
