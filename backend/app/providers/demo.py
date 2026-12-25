from app.providers.base import ProviderJob, ProviderSearchPage

DEMO_JOBS = (
    ProviderJob(
        source="demo",
        source_job_id="demo-data-engineer-001",
        title="[DEMO] Data Engineer",
        description="DEMO DATA ONLY. This is a fictional example, not a real vacancy.",
        company_name="TalentTrend Demo Studio",
        location="Demo City",
        country_code="gb",
        employment_type="permanent",
        metadata={"demo": True, "notice": "fictional example; not a real vacancy"},
    ),
    ProviderJob(
        source="demo",
        source_job_id="demo-product-analyst-002",
        title="[DEMO] Product Analyst",
        description="DEMO DATA ONLY. This is a fictional example, not a real vacancy.",
        company_name="TalentTrend Demo Studio",
        location="Demo City",
        country_code="gb",
        employment_type="contract",
        metadata={"demo": True, "notice": "fictional example; not a real vacancy"},
    ),
    ProviderJob(
        source="demo",
        source_job_id="demo-frontend-developer-003",
        title="[DEMO] Frontend Developer",
        description="DEMO DATA ONLY. This is a fictional example, not a real vacancy.",
        company_name="Sample Market Lab",
        location="Demo Region",
        country_code="gb",
        employment_type="permanent",
        metadata={"demo": True, "notice": "fictional example; not a real vacancy"},
    ),
)


class DemoJobProvider:
    source_name = "demo"

    def search(
        self,
        *,
        country: str,
        title: str | None,
        keywords: str | None,
        location: str | None,
        page: int,
        page_size: int,
    ) -> ProviderSearchPage:
        terms = " ".join(part.casefold() for part in (title, keywords) if part)
        results = [
            job
            for job in DEMO_JOBS
            if job.country_code == country.casefold()
            and (not terms or terms in job.title.casefold() or all(term in job.title.casefold() for term in terms.split()))
            and (not location or location.casefold() in (job.location or "").casefold())
        ]
        start = (page - 1) * page_size
        return ProviderSearchPage(
            source=self.source_name,
            page=page,
            page_size=page_size,
            total_results=len(results),
            jobs=results[start : start + page_size],
        )
