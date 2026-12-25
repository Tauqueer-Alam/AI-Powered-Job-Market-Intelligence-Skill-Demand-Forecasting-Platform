"""Use the same evidence policy as normal ingestion. Preview by default."""
from argparse import ArgumentParser
from sqlalchemy import select
from app.database.session import SessionLocal
from app.models import Job
from app.services.skills import extract_and_persist_job_skills, extract_job_evidence


def run(*, apply: bool = False) -> dict:
    with SessionLocal() as session:
        jobs = session.scalars(select(Job).order_by(Job.first_seen_at)).all()
        matched = sum(bool(extract_job_evidence(job)) for job in jobs)
        if apply:
            for job in jobs:
                extract_and_persist_job_skills(session, job.id, commit=False)
            session.commit()
        return {"total_jobs": len(jobs), "jobs_with_extracted_skills": matched, "applied": apply}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Replace existing associations")
    print(run(**vars(parser.parse_args())))


if __name__ == "__main__":
    main()
