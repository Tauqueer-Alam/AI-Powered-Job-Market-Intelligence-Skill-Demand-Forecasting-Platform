"""Filter first, then rank matching vacancies in the collector's MiniLM space."""
from threading import Lock
import re
import logging

import numpy as np
from sqlalchemy import select, func, or_

from app.assistant.minilm import REVISION
from app.models import Job, JobSkill, Skill, Company
from app.models.entities import JobEmbedding
from app.nlp.taxonomy import resolve_skill
from app.services.markets import CITY_PATTERN, canonical_city

_lock = Lock()
_cache = None


def parse_search(text):
    """Extract explicit constraints without replacing the user's manual filters."""
    city = CITY_PATTERN.search(text)
    level = None
    for label, pattern in (("entry", r"entry[- ]level|fresher[s]?|junior|graduate"),
                           ("mid", r"mid[- ]level"), ("senior", r"senior|sr")):
        if re.search(r"\b(" + pattern + r")\b", text, re.I):
            level = label
            text = re.sub(r"\b(" + pattern + r")\b", "", text, flags=re.I)
            break
    text = CITY_PATTERN.sub(" ", text)
    text = re.sub(r"\b(in|at|and|near|find|for|show|me|a|an|with|the|as|please|jobs?|openings?|positions?|roles?|vacancies|looking)\b",
                  " ", text, flags=re.I)
    terms = text.strip(" .,?!").split()
    skills = []
    remainder = []
    while terms:
        for size in range(min(4, len(terms)), 0, -1):
            skill = resolve_skill(" ".join(terms[:size]))
            if skill:
                skills.append(skill.canonical_name)
                del terms[:size]
                break
        else:
            remainder.append(terms.pop(0))
    return " ".join(remainder), canonical_city(city.group()) if city else None, level, skills


def infer_conditions(text):
    """Recognize explicit work arrangements separately from the role."""
    mode = kind = None
    for value, pattern in (("hybrid", r"\bhybrid\b"), ("remote", r"\bremote\b|\bwork from home\b"),
                           ("on-site", r"\bon[ -]?site\b")):
        if re.search(pattern, text, re.I):
            mode, text = value, re.sub(pattern, " ", text, flags=re.I)
            break
    for value, pattern in (("full-time", r"\bfull[ -]?time\b"), ("part-time", r"\bpart[ -]?time\b"),
                           ("internship", r"\binternships?\b")):
        if re.search(pattern, text, re.I):
            kind, text = value, re.sub(pattern, " ", text, flags=re.I)
            break
    return text, mode, kind


def require_skills(query, names):
    for name in set(names):
        skill = resolve_skill(name)
        exact = skill.canonical_name if skill else name.strip()
        query = query.where(Job.skills.any(JobSkill.skill.has(func.lower(Skill.canonical_name) == exact.lower())))
    return query


def closest(session, rag, question, candidates, limit=40):
    global _cache
    if not candidates:
        return []
    with _lock:
        version = session.execute(select(func.max(JobEmbedding.indexed_at), func.count())
                                  .where(JobEmbedding.model == REVISION)).one()
        if not version[1]:
            return []
        key = (session.get_bind(), tuple(version))
        if not _cache or _cache[0] != key:
            rows = session.execute(select(JobEmbedding.job_id, JobEmbedding.vector)
                                   .where(JobEmbedding.model == REVISION)).all()
            _cache = (key, [row[0] for row in rows], np.stack([np.frombuffer(row[1], "<f4") for row in rows]))
        _, ids, matrix = _cache
        try:
            vector = rag._encode([question[:600]])[0]
            scores = matrix @ vector
        except Exception as exc:
            logging.getLogger(__name__).warning("Job retrieval falling back to SQL (%s)", type(exc).__name__)
            return []
    return [ids[i] for i in np.argsort(-scores) if scores[i] >= 0.30 and ids[i] in candidates][:limit]


def search_jobs(session, query, text, *, semantic):
    ids = []
    if semantic:
        from app.routers.v1.assistant import get_assistant_service
        candidates = set(session.scalars(query.with_only_columns(Job.id)))
        ids = closest(session, get_assistant_service().rag, text, candidates)
    terms = [text]
    if text.lower() in ("developer", "engineer", "developers", "engineers"):
        terms = ["developer", "engineer"]
    literal = or_(*(Job.title.icontains(term, autoescape=True) for term in terms),
                  Job.company.has(Company.name.icontains(text, autoescape=True)),
                  Job.skills.any(JobSkill.skill.has(Skill.canonical_name.icontains(text, autoescape=True))))
    if ids:
        from sqlalchemy import case
        return query.where(or_(literal, Job.id.in_(ids))).order_by(
            case((literal, 0), else_=1), case({j: i for i, j in enumerate(ids)}, value=Job.id, else_=len(ids)))
    return query.where(literal)


def relevant_jobs(session, rag, question, role=None, place=None, vacancies=False):
    from app.services.analytics import AnalyticsFilters, matching_job_ids
    from app.services.lifecycle import availability
    text, mode, kind = infer_conditions(question)
    term, city, level, skills = parse_search(text)
    filters = AnalyticsFilters(role=role, location=place or city, experience_level=level)
    query = select(Job.id).where(Job.id.in_(matching_job_ids(session, filters)),
                                 Job.description.is_not(None), availability() == "active")
    if vacancies:
        query = require_skills(query, skills[:12])
        if mode:
            query = query.where(Job.work_mode == mode)
        if kind:
            query = query.where(Job.employment_type == kind)
    candidates = set(session.scalars(query))
    ids = closest(session, rag, question, candidates, 3)
    if not ids:
        return len(candidates), []
    result = session.execute(select(Job.id, Job.title, Company.name, Job.location, Job.description)
                             .outerjoin(Company).where(Job.id.in_(ids)))
    lookup = {row.id: row for row in result}
    return len(candidates), [dict(source_type="job_listing", source_id=str(i),
                 title=f"{lookup[i].title} · {lookup[i].name or 'Employer'}",
                 data=dict(location=lookup[i].location, excerpt=lookup[i].description[:800]))
            for i in ids if i in lookup]
