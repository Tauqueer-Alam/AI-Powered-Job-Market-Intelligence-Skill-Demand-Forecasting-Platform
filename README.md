# TalentTrend AI

TalentTrend AI is a React and FastAPI workspace for exploring stored job listings, skill mentions, comparable salary groups, forecasts and career guidance. PostgreSQL holds the application data. The optional Gemini integration uses local career guides and database evidence.

## Hosted app

[Open TalentTrend AI](https://talenttrend-ai-tauqueer.vercel.app/) · [Browse the API](https://talenttrend-api-tauqueer.onrender.com/docs)

Vercel builds `frontend/` with Vite. Leave `VITE_API_URL` unset so `frontend/vercel.json` can forward `/api` requests to Render on the same browser origin. When moving hosts, change the rewrite destination and the API's allowed origin together.

Render builds [the backend image](backend/Dockerfile) from the `main` branch. Use the Docker runtime, set the root directory to `backend`, the Dockerfile path to `./Dockerfile`, and the build context to `.`. Leave the Docker command empty. The image runs one Uvicorn worker as an unprivileged user and listens on Render's `PORT` (default `10000`). Use `/api/health` for the Render health check and `/api/ready` to verify Neon connectivity. The free instance can take a minute to wake after inactivity.

- Set `ENVIRONMENT=production`, a random `JWT_SECRET_KEY`, and `CORS_ORIGINS` as a JSON array containing the HTTPS frontend origin. Use the hosting service's secret settings for credentials.
- Set `DATABASE_URL` to a pooled Neon connection using the `postgresql+psycopg://` scheme and TLS. Before deploying schema changes, run `python -m alembic upgrade head` from `backend/` with a direct, non-pooled owner URL in `MIGRATION_DATABASE_URL`. Keep this variable out of the running web service.
- The hosted app uses semantic search over career guides. Guests get local answers. Sign in to save conversations and use Gemini when available. Generation is capped at 25 requests per user and 250 across the app per UTC day, with local answers available when the limit is reached.

### How public data stays current

The [daily refresh](.github/workflows/refresh-market.yml) is scheduled for 02:17 UTC (07:47 IST) on the default branch. It checks 41 Greenhouse, four [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) and two [Lever](https://github.com/lever/postings-api) employer boards for India, plus up to 12 pages of Youth4work. Run it manually from the Actions tab on main or preview the feeds locally with `python -m scripts.refresh_market` from `backend/` using Python 3.12. A short-lived GitHub identity authorizes batches on Render. The workflow has no Neon credentials. If moving this project, adjust the repository identity and workflow checks in `app/routers/v1/feed.py` and the service URL in `scripts/refresh_market.py`.

Each provider ID is unique within its source. During ingestion the collector checks cross-provider application URLs and exact employer, title, location and UTC date matches. This can miss reworded duplicates or merge similar same-day openings. Saved jobs retain their IDs. The public archive excludes demo, Adzuna and JSearch records. The 10,000-listing target depends on future collections.

The source health panel uses daily feed checks. An active listing was seen in the last 48 hours. One missing observation or a stale timestamp leaves availability unverified. Two complete board checks on separate days confirm removal. A supplied expiry timestamp takes precedence. Sampled or failed checks cannot establish removal.

With **All time** selected, **Job growth** shows the latest pair of comparable Greenhouse collections seven days apart. Only employer boards checked successfully on both dates contribute. A board with zero openings counts, and a failed check drops that board from both totals. The percentage uses the earlier total as its denominator. The card keeps the last valid comparison and its dates while a newer check waits for a matching week.

Signed-in users may explicitly request a live JSearch query through RapidAPI. Render holds `JSEARCH_API_KEY` privately with `JSEARCH_API_ENABLED=true`, `JSEARCH_PERSISTENCE_ALLOWED=false` and `JSEARCH_DAILY_BUDGET=5`. Each user gets up to two attempts within that shared daily budget. Limits reset at 00:00 UTC. Results stay separate from the archive and aggregate charts.

To test the image from the repository root, supply a test database URL and a separate signing key in your shell environment. On Docker Desktop, use `host.docker.internal` as the database host to reach PostgreSQL on the host machine.

```powershell
docker build -t talenttrend-api ./backend
docker run --rm -p 127.0.0.1:10000:10000 -e DATABASE_URL -e JWT_SECRET_KEY talenttrend-api
```

## Using the app

- The public overview at `/` shows the current collection. Job trends defaults to Greenhouse when available because it provides first-publication dates. Choose Publication dates for all eligible sources. Trends and dated filters exclude Lever creation dates and Youth4work archive dates. Unfiltered totals cover all sources.
- Job trends opens with bars for monthly totals and lines for weekly, daily and company comparisons. Choose **Bar** or **Line** to switch. Each view remembers your choice while the dashboard stays open. Hover, tap or use the arrow keys to inspect values.
- The graph shows up to six calendar months, twelve weeks or twenty-four days. Striped bars and dashed line segments with open markers identify partial periods. Missing observations appear as gaps in lines or dashes in the bar view. The CSV includes all observed periods for the selected range and source.
- **Top demanded skills** opens on Technical. Switch to All or Soft skills, or use Filters to narrow both skill cards by job title, location and posting dates. The top five are ranked by distinct listings, with alphabetical ties. Each percentage uses all matching listings as its denominator. One listing can mention several skills.
- **View all** opens the full ranking across categories and keeps your role, location and dates. Select a skill to see the matching job listings.
- Fastest growing sorts positive percentage-point changes in skill share for skills with at least three mentions in each window. Emerging requires zero then at least three mentions. Both require an unchanged panel of completed daily checks across equal windows and 20 skill-bearing listings per window. The default compares the last two 30-day windows through yesterday UTC.
- Salary comparisons group reported yearly INR pay by job title, company, location, experience or technical skill. Each range contributes its midpoint. The dashboard shows the median and coverage.
- Job explorer supports required skills, role, experience, status, posting dates, overlapping pay ranges, work arrangement and employment type. Natural queries apply detected filters before ranking exact and semantic matches.
- Try `/skill-gap` as a guest. PDF.js reads text-based PDFs locally. TXT also works. Review the matched skill names before submitting. The preview accepts a role and skill names at `POST /api/v1/skills/gap/preview`. The browser keeps the document local. The match measures the fraction of distinct skills mentioned for that role that the user listed. The roadmap prioritizes the most frequent missing skills.
- Use Ctrl K to search the job library. Select a skill or location to drill down. Job details identify excerpts and link to the original listing. Stored search works when external accounts are offline.
- Sign in for `/dashboard`, saved jobs, profile editing, prefilled skill comparisons, password changes and persistent conversations. Public analytics, forecasts and local assistant answers remain available without an account. Only an administrator can train forecasts.
- The latest validation results and limitations are in [TEST_REPORT.md](TEST_REPORT.md). [ARCHITECTURE.md](ARCHITECTURE.md) describes the original design.

## Local setup

Use Python 3.12, Node.js 20 or newer, npm and PostgreSQL. An existing local PostgreSQL server works. For a new installation, Docker Compose can provision the database. Copy `.env.example` to `.env` only if the file is missing. Match the PostgreSQL settings to `DATABASE_URL` and use a strong password. Use a random `JWT_SECRET_KEY` of at least 32 bytes. Development has a process-local fallback. Production requires an explicit key and HTTPS.

Run the backend from the project root in PowerShell.

```powershell
# For a new Docker database only
docker compose up -d db

Set-Location backend
# Create the environment once
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run the frontend from the project root in a second terminal.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open [the app](http://127.0.0.1:5173/) or the address printed by Vite. The development and preview servers proxy `/api` to `http://127.0.0.1:8000`. To use another backend, set `$env:API_PROXY` before starting Vite. Production needs a same-origin reverse proxy for `/api` and a history fallback to `index.html`, or an explicit `VITE_API_URL` and matching backend CORS and cookie settings. [API docs](http://127.0.0.1:8000/docs) list all operations.

## Verification

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Pop-Location
Push-Location frontend
npm.cmd test
npm.cmd run build
Pop-Location
```

## Assistant

The first request to `GET /api/v1/assistant/status` warms retrieval and reports semantic, keyword or unavailable mode. The first load may take tens of seconds. The server reads Markdown, text and JSON guides from `backend/career_knowledge`. Restart the API after changing documents. A content fingerprint selects the local FAISS index. Its metadata must match the embedding model and index version. Documents use relative source identifiers. Keep private material outside this directory because guests can retrieve guide text.

The Docker build downloads a pinned, checksum-verified ONNX export of [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). It encodes the guides into normalized 384-dimensional vectors and tests a query before deployment. The model, FAISS index and chunk metadata ship in the image. Rebuild after changing guides. Neon stores listings, signed-in conversations and normalized 384-dimensional job embeddings as float32 bytes in `job_embeddings`. The scheduled workflow encodes title, location, extracted skills and a description excerpt with the pinned MiniLM model. Render loads the vectors into a cached matrix and uses cosine similarity on SQL-filtered candidates. The assistant links up to three recently seen examples. Vectors cover scheduled imports, while older unindexed listings remain searchable by text. Queries are embedded locally at runtime.

Outside Docker, leave `RAG_ONNX_DIRECTORY` unset to use Sentence Transformers. With `RAG_LOCAL_ONLY=true` the app uses the cached model or falls back to keyword search. On a fresh installation, set `RAG_LOCAL_ONLY=false` to allow a model download. Guest requests to `POST /api/v1/assistant/public/messages` use local evidence without saving messages. Authenticated conversations use `/api/v1/assistant/sessions` and `/api/v1/assistant/sessions/{session_id}/messages`.

Set `GEMINI_API_KEY`, `GEMINI_MODEL` and `GEMINI_FALLBACK_MODEL` on the backend at runtime. The hosted assistant uses Gemini 3.1 Flash Lite for signed-in questions with matching evidence. It sends the question and relevant guide passages or verified data to Gemini. Forecast summaries stay local. On a timeout or transient server failure the service can try the configured fallback model. If generation is unavailable the UI labels answers from local evidence. The status endpoint reports configuration only. To verify generation, sign in, ask an interview question and check the reply's model name and citations.

## Job and account APIs

- `GET /api/v1/jobs/library` searches stored non-demo records. Filters include `q`, `skill`, `location`, `exact_location`, `start_date` and `end_date`.
- `GET /api/v1/jobs/saved` lists the current account's saved jobs. PUT and DELETE on `/api/v1/jobs/saved/{job_id}` save and remove a bookmark.
- `GET /api/v1/jobs` uses JSearch if enabled, then Adzuna, then explicitly enabled demo fixtures. Live searches require sign-in. Each provider has a separate persistence switch. Enable only providers you intend to use. JSearch uses `JSEARCH_API_KEY`, `JSEARCH_API_ENABLED` and `JSEARCH_PERSISTENCE_ALLOWED`.
- `PUT /api/v1/auth/me/password` checks the current password and revokes refresh sessions. Existing access tokens remain valid until expiry. The browser holds access tokens in memory and rotates an HttpOnly refresh cookie.
- `GET /api/health` checks the process and `GET /api/ready` checks database connectivity.

## API reference

- Liveness: `GET /api/health` (does not require the database)
- Readiness: `GET /api/ready` (runs `SELECT 1` against the configured database)
- Swagger UI: `GET /docs`; OpenAPI JSON: `GET /openapi.json`
- Database migrations: `backend/migrations/versions/`
- Authentication: `/api/v1/auth/register`, `/login`, `/refresh`, `/logout`, `/me`, `/me/profile`
- Job search: `GET /api/v1/jobs?title=...&keywords=...&location=...&country=gb&page=1&page_size=20`
- Stored job detail: `GET /api/v1/jobs/{job_id}`
- Extracted skills: `GET /api/v1/jobs/{job_id}/skills`
- Analytics: `/api/v1/analytics/{overview,skills,programming-languages,roles,locations,companies,salaries,experience,trends,emerging-skills}`
- Skill-gap report: `POST /api/v1/skills/gap` (authenticated)
- Demanded skill catalog: `GET /api/v1/skills` (actual non-demo job-skill records only)
- Role skill comparison and co-occurrences: `/api/v1/analytics/skill-roles`, `/api/v1/analytics/skill-combinations`
- Stored forecast series: `GET /api/v1/forecasts/skills/{skill_id}`
- Admin-only training/evaluation: `POST /api/v1/forecasts/skills/{skill_id}/train`
- Scheduled Adzuna collection is disabled unless explicitly enabled and storage is permitted.

## Skill extraction

The reusable extractor is under `backend/app/nlp/`. It uses spaCy's English tokenizer and a versioned `PhraseMatcher` over the curated taxonomy in `taxonomy.py`; no Hugging Face model is used because this rule-based baseline has not been shown to benefit from one. The cleaner removes markup, links, control characters, and formatting while preserving technical punctuation such as `C++`, `C#`, `.NET`, and `Node.js`. Aliases normalize to canonical taxonomy names and categories. Extraction stores canonical `Skills` and one `JobSkills` association per job/skill, with extractor version and method. Reprocessing replaces stale associations.

New ingestion and the reprocessing scripts use full descriptions when available and only the title when the description is missing or a snippet. The latter is marked `title_only`. Earlier records may contain multi-field matches from titles, excerpts and categories. These records are preserved. To preview the current extraction policy from `backend`, run `.\.venv\Scripts\python.exe -m scripts.reprocess_job_skills`. Adding `--apply` replaces stored job-skill associations in one transaction. Back up the database first. Skill mentions indicate text matches and do not establish mandatory requirements.

The manually labelled fixture is `backend/tests/fixtures/skill_extraction_cases.json`. Run the evaluation with:

```powershell
cd backend
py -m app.nlp.evaluation
```

Measured on the current **29-case, manually authored synthetic fixture**: 78 true positives, 0 false positives, 0 false negatives; precision 1.0000, recall 1.0000, F1 1.0000. These scores describe only this small curated fixture, which was authored around the implemented taxonomy; they are not a production accuracy claim. A representative, independently labelled job-description corpus with ambiguous negatives and domain diversity is required for a meaningful generalization estimate.

## Market analytics

Analytics use persisted, non-demo `Jobs`, `Companies`, and `JobSkills` rows only. Demo fixtures are explicitly excluded. The services use SQL filtering and grouped skill/company counts; Pandas/NumPy are used for distributions, salary quartiles, and weekly/monthly time buckets. No analytics migration or snapshot table is needed for these live aggregates.

| Endpoint | Data returned |
|---|---|
| `GET /api/v1/analytics/overview` | Filtered job count, distinct companies with matching listings, jobs with extracted skill data, and measured extraction coverage. |
| `GET /api/v1/analytics/skills` | Most demanded canonical skills from `JobSkills`; optional `category` and `limit`. |
| `GET /api/v1/analytics/programming-languages` | Skill demand restricted to the taxonomy's Programming Languages category. |
| `GET /api/v1/analytics/roles` | Listing counts by exact posted title. |
| `GET /api/v1/analytics/locations` | Listing counts by reported location plus missing-location count. |
| `GET /api/v1/analytics/companies` | Listing counts by company plus unattributed listing count. |
| `GET /api/v1/analytics/salaries` | Salary distributions separated by currency, pay period, and source predicted flag; missing salary count included. |
| `GET /api/v1/analytics/experience` | Inferred level counts with explicit labels and an Unspecified bucket. |
| `GET /api/v1/analytics/trends` | Daily, weekly or monthly counts by UTC posting date. Undated rows are counted separately. Pass `include_sources=true` for per-provider counts and peak posting dates within the same filters. |
| `GET /api/v1/analytics/emerging-skills` | Skill-count changes between equal adjacent date windows, with both job and skill-bearing sample sizes. Returns `insufficient_history` until the configured minimum skill-bearing job count exists in both windows. |

All endpoints accept `location`, `role`, `experience_level` (`entry`, `mid`, `senior`, `lead`, `executive`, `unspecified`), `start_date`, and `end_date`. Dates are inclusive and apply to `posted_at`; rows without a posting date remain visible in the undated count but cannot enter a date-bounded sample or trend.

Experience level is **inferred**, not a stored source field: explicit seniority words in the title or a non-snippet description are classified; years-of-experience thresholds are not guessed. Salary metrics never combine currencies or pay periods. Median/quartiles use a per-job midpoint when both salary bounds exist, otherwise the single reported bound. Values remain grouped by currency, pay period, and predicted/unknown status, and every response includes sample size, requested/observed date range, and applied filters.

Analytics endpoints are tested with seeded relational database records in SQLite, including an explicit demo row that is verified as excluded. This verifies SQLAlchemy query behavior and response structure locally; Read-only local checks also exercise PostgreSQL.

## Skill analysis and forecasting

`POST /api/v1/skills/gap` requires an authenticated user and a target role. `existing_skills` may be supplied in the request or taken from the user's saved profile skills. Required skills come from actual `JobSkills` links on non-demo jobs whose posted title matches the target-role query. The response includes role-job and skill-bearing sample sizes, matched and missing skills, per-skill job counts/share, and a sample-relative priority. Sparse role data is labelled `insufficient_role_data`.

`GET /api/v1/analytics/skill-roles` compares extracted skill demand by exact posted title; `/skill-combinations` counts pairs attached to the same actual job record. Neither relationship is a causal claim.

Weekly and monthly observations show the number of distinct listings mentioning the skill and their share of all dated postings in scope. An observed period without mentions has a zero share. A missing period stays blank. Training uses the most recent consecutive closed periods with unchanged daily board coverage, at least 20 postings per period and at least ten skill mentions overall. Defaults require 24 months or 52 weeks. The observed history remains available when training is blocked.

Admin training compares last-value, Prophet and XGBoost models with expanding-window backtests. A candidate must beat the baseline on both MAE and RMSE in both validation and test windows. The stored errors are in listings. The 80% empirical intervals use the 80th percentile of absolute errors for each lead with at least five observations. Their out-of-sample coverage is uncertain. Stale models and models with insufficient current coverage are hidden.

The forecast view separates historical observations from estimated counts. Stored estimates are scoped to the latest training run. Its selector is populated only from the actual demanded-skill catalog. An empty catalog, absent forecast, or insufficient history is shown as a limitation state; the chart does not invent example observations.

Local model tests use a deterministic generated series solely to test model execution and chronological selection. It is not job-market evidence and no metric from that fixture is represented as real-world model performance. Production forecasts will remain unavailable until the database contains enough contiguous actual job-skill observations.

## Adzuna configuration and original provider notes

Adzuna's official [search documentation](https://developer.adzuna.com/docs/search) documents `GET /v1/api/jobs/{country}/search/{page}`, `what`, `where`, `results_per_page`, and notes that descriptions may be snippets. Its [API overview](https://developer.adzuna.com/overview) requires `app_id` and `app_key` and documents the HTTPS API root. The official [API Terms of Service](https://developer.adzuna.com/docs/terms_of_service) permit personal job search, publishing listings, Jobsworth estimates, and personal/academic research. Other uses, including commercial analysis, resale, and lead generation, require written agreement. Commercial, government, or academic organizations have a 14-day coverage/quality/usability validation trial; using original or aggregated data for ongoing work beyond that purpose requires written consent. Published ads require an Adzuna label at least 116 x 23 pixels linking to Adzuna (or the relevant local domain). Exact request limits are shown in the account and may change; the public terms do not state a universal quota.

Accordingly, live Adzuna mode defaults off, Adzuna persistence defaults off, and scheduled collection defaults off. The public terms reviewed do not grant a blanket job-data retention right or state a universal retention period. The API can return live search results transiently when explicitly enabled. Set `ADZUNA_PERSISTENCE_ALLOWED=true` only after confirming that your intended storage and downstream use are covered by your account/license or written permission. The request pacer defaults to 5 requests/minute as a conservative local setting, not as a claimed Adzuna quota; adjust it to the account limit. It is process-local, so run at most one collector per account until a shared distributed limiter is configured. API responses include required attribution dimensions/link metadata, but any UI/client displaying listings must render the Adzuna mark and link as required.

The existing local `.env` uses Adzuna credentials that were exposed in prior workspace context. Do not use them; revoke/rotate them with Adzuna. The application accepts `ADZUNA_APP_ID` and legacy `ADZUNA_APPID`, but the live client is not called unless `ADZUNA_API_ENABLED=true`. No real Adzuna request was made while implementing or testing this stage.

When API mode is off and `DEMO_DATA_ENABLED=true`, `GET /api/v1/jobs` returns fictional fixtures marked with `data_mode: "demo"`, `[DEMO]` titles, and a visible notice. No demo salary or market statistics are supplied. For live searches, pass `title`, `keywords`, `location`, `country`, `page`, and `page_size` query parameters. Persisted job detail is available by UUID at `GET /api/v1/jobs/{job_id}`.

Scheduled collection requires all three settings: `JOB_COLLECTION_ENABLED=true`, `ADZUNA_API_ENABLED=true`, and `ADZUNA_PERSISTENCE_ALLOWED=true`. It runs through APScheduler at `JOB_COLLECTION_INTERVAL_HOURS` with the configured query/location. Keep a single collector instance per account; this stage uses process-local pacing and does not coordinate quotas between replicas.

