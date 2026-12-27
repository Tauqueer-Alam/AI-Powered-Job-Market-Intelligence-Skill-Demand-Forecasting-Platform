# TalentTrend AI verification

## Public release on 27 December 2026

| Check | Observed result |
| --- | --- |
| Automated checks | 130 backend tests and 39 frontend tests passed. The Python suite reported 546 warnings during repeated model fitting. Vite flagged the lazy-loaded PDF module at 501 kB before compression. |
| Database | Rehearsed the migration on a temporary Neon branch, then upgraded the main database to `8c72d41fac50`. Both checks preserved all 2,028 existing listings. |
| [Expanded collection](https://github.com/Tauqueer-Alam/AI-Powered-Job-Market-Intelligence-Skill-Demand-Forecasting-Platform/actions/runs/51989989522) | The daily workflow ran manually. The archive reached 2,272 records across 216 companies, 83 skills and 83 locations. Greenhouse contributed 939 records, Ashby 14, Lever 72 and Youth4work 1,247. The live index held 1,174 job vectors. |
| Date quality | Trends included 953 employer publication dates. All 1,319 archive and creation dates were excluded. No forecast or skill growth was released without comparable coverage. Forecast intervals and rolling errors were tested on fixtures only. |
| Pay | 248 comparable INR annual reports, 10.9% coverage and a median of ₹512,500. Verified all five comparison dimensions. |
| Search and career tools | Guest search returned three clickable job citations for Python jobs in Bengaluru. A synthetic PDF produced four editable skills and a guest roadmap. The comparison request omitted the applicant name. |

These are collection counts at verification time. Cross-provider matching is conservative, so some duplicates can remain. An unverified listing may be closed. The archive is a sample of employers and cannot establish nationwide hiring rates.

## Public release on 26 December 2026

| Check | Observed result |
| --- | --- |
| Automated checks | 127 backend tests and 34 frontend tests passed. Vite built the production bundle. The backend run emitted 30 warnings. |
| Skill demand | Checked Technical, All and Soft skills against 2,028 listings. Filtering for Engineer in Bengaluru from 1 to 25 December 2026 returned 56 listings and 54 distinct skills. The leading technical skill opened the same 38 listings counted by the ranking. Reset showed all 72 skills. |
| Job trends | Checked bar and line views, company comparisons, partial periods, gaps, keyboard navigation, tooltips and CSV export. The chart used the same monthly totals in both views. |
| Public deployment | The Vercel web app reached the Docker service on Render and the Neon schema at `3192c1d778b9`. Desktop and phone layouts showed real market counts, skills and pay. |
| [First daily collection](https://github.com/Tauqueer-Alam/AI-Powered-Job-Market-Intelligence-Skill-Demand-Forecasting-Platform/actions/runs/51951909656) | The manual run of the scheduled workflow checked 692 Greenhouse postings on 30 employer boards and 240 Youth4work postings. Render accepted all 932 records and stored 30 board observations. |
| Weekly job growth | Matched all 732 cached Greenhouse IDs to records first seen on 19 December and restored 30 board counts. The same 30 boards listed 692 openings on 26 December, a 5.46% decline. One board had zero listings on the second date. |
| Coverage | 2,028 archived India listings across 198 companies. 782 Greenhouse and 1,246 Youth4work records. 1,784 had skill evidence and 246 had comparable reported annual pay in INR. No Adzuna, JSearch or demo rows were present in the public archive. |
| Record checks | No repeated job IDs within a source, missing or future posting dates, missing HTTPS source links or inverted pay ranges. This checks stored values. Vacancies can close, and the same job may appear on multiple sites. |
| Live search | A guest request returned 401. One deliberate signed-in JSearch query returned ten results with ten application links. Persistence was disabled. The shared usage counter increased to one. |
| User flows | Checked registration, session renewal, password reveal and masking, bookmark addition and removal, recent-job filtering and logout. Removed the temporary test accounts. |
| Assistant | A guest received skill advice with counts from the archive. The same question while signed in returned a Gemini 3.1 Flash Lite answer with four citations. |

The totals above describe this release check. New collections change them. Greenhouse counts represent selected employer boards. Of the Youth4work records, 967 share 9 November 2026 as their supplied date. The dashboard flags this concentration. Forecasts require enough consecutive observations and a trained model.

## Earlier local verification

**19 December 2026**

| Check | Result |
| --- | --- |
| Backend | 107 tests passed. Prophet generated 30 upstream NumPy deprecation warnings. |
| Frontend | 15 Vitest and React Testing Library tests passed. The Vite production build passed. |
| API | 40 OpenAPI operations. All 27 GET operations exercised through FastAPI TestClient with isolated data. Tests cover account changes, saved-job ownership, chat persistence, skill gaps and training permissions. |
| PostgreSQL | Local readiness passed. The installed migration matched `e2a6f6403d19`. No expected tables or columns were missing. |
| Browser | Verified overview and weekly comparison at desktop width, forecast and navigation at phone width, date filtering, job search and details, sign-in redirect and guest assistant replies. |
| Live retrieval | MiniLM loaded from the local cache. FAISS returned interview, portfolio and learning guides. The status endpoint reported semantic retrieval and a matching guide. |
| Live generation | A synthetic interview question used Gemini Flash Lite after the configured Flash model timed out. The isolated database contained both messages and a citation to interviews.md. No user profile or live job records were sent during that check. |

## Findings and limits

- The local sample contained 256 UK listings, 165 companies, 113 distinct location strings and 43 skills. The last collection was 12 December 2026. The final 30-day view showed 175 listings. Python search returned 19.
- All 256 descriptions were excerpts. Existing multi-field extraction matched 112 jobs. This review preserved the records. New ingestion uses only the title for excerpts.
- All local salary groups lacked currency and period information. The app reports availability and separates estimates from reported values. The salary calculation was also tested with mixed units using isolated fixtures.
- The leading skill had six monthly observations. The default minimum is 24 consecutive months or 52 consecutive weeks. No stored forecasts were available. Model execution and forecast persistence were tested with synthetic data.
- Adzuna and JSearch used mock responses. Local Adzuna search was disabled because the project previously documented exposed credentials. Rotate the credentials before re-enabling it. No live provider quota or licensing status was verified.
- The live API checks used the local dashboard, analytics, job library, forecast, health and assistant routes through the Vite proxy. Account and other write tests used isolated databases. Browser authentication was checked through the sign-in redirect and component tests. No real account was created.

See [README.md](README.md) for commands and configuration.

<details>
<summary>Historical report from 11 December 2026</summary>

# TalentTrend AI Stage 10 Test Report

**Report date:** 2026-12-11

## Executive summary

Backend unit/integration tests and the frontend production build pass in the available local environment. Live PostgreSQL, real Adzuna collection, real Gemini calls, and a live browser-authenticated end-to-end flow were not verified because Docker Desktop/PostgreSQL is unavailable, provider credentials were not to be used, and PostgreSQL authentication credentials were mismatched or unavailable.

This report does not claim live database, provider, or LLM functionality.

## Backend test results

- Baseline backend suite: 57 tests passed.
- Security/provider/assistant integration groups: 27 and 24-test focused groups passed.
- Stage 10 security suite: 4 tests passed.
- Prophet/XGBoost unit tests: passed with synthetic series only.
- Prophet emitted upstream NumPy deprecation warnings; no test failures.
- Migration chain has one head: `e2a6f6403d19`.
- PostgreSQL DDL compiled offline for every migration.
- Live PostgreSQL migration/connection was not verified.

## Frontend results

- Vite production build passed.
- Landing, login, registration, and protected-route browser routing were checked.
- `/dashboard` redirected unauthenticated users to `/login` after refresh-cookie failure.
- Backend health endpoint returned `200 ok` in the live process.
- No component test runner (Vitest/Testing Library) was established; route/build checks are smoke verification, not component test coverage.

## Security results

- Passwords use Argon2id hashes.
- JWT access tokens use `HS256`; missing JWT signing key fails closed with `503 auth_not_configured`.
- A malformed JWT under a test signing key returns `401 invalid_token`.
- Protected assistant/profile routes derive ownership from authenticated subject/session.
- Missing Adzuna credentials return `503 adzuna_credentials_missing`; live collection remains disabled.
- Missing Gemini credentials return `503 gemini_not_configured`.
- API errors use structured JSON envelopes and request IDs.
- No provider/Gemini credential values were printed or used in live calls.
- SQLAlchemy parameterized queries and Pydantic validation reduce SQL-injection/input risks; a formal security scan was not run.

## Integration limitations

- Docker Desktop Linux engine unavailable, so live PostgreSQL could not start or accept migrations.
- Local PostgreSQL reported password authentication failure for user `talenttrend`; credentials must be aligned before live database testing.
- Live Adzuna credentials were not used because the key was previously exposed and commercial/academic terms require permission for storage/analysis.
- Live Gemini call was not made; a real credential/model/quota/response test remains open.
- Saved-job backend routes are not implemented.
- Account-settings backend routes are not implemented.
- No real historical data series exists for a production forecasting score.
- Full end-to-end browser registration/login/analytics requires a running, migrated PostgreSQL database and valid JWT secret.

## Empty and error states

- Empty analytics, missing salaries, missing skill evidence, and untrained forecasts are represented in structured responses.
- Demo data is labelled separately and excluded from analytics/forecasting.
- Missing or invalid provider credentials do not silently fall back to fake live data.
- Provider timeout, 429 rate limit, invalid JSON, and exhausted retry paths have focused mock-transport tests.

## Final unresolved items before production approval

1. Start Docker/PostgreSQL and align `.env`, Compose, and `DATABASE_URL` credentials.
2. Apply migrations and run live migration/ready checks.
3. Rotate the exposed Adzuna key and configure a supported live provider license, if used.
4. Generate a new JWT signing secret and configure it in deployment secrets.
5. Configure and verify Gemini credentials, model availability, quota, and a representative live call.
6. Add saved-job and account-settings backend APIs if required.
7. Establish component and Playwright end-to-end test tooling.
8. Run live PostgreSQL, registration/login, ingestion, NLP, analytics, assistant, and chat history flows.

## Stage 10 follow-up: JWT

Development/test environments generate a process-local random JWT key when configuration is missing, preventing local registration from failing with `auth_not_configured`. Production remains fail-closed. Live registration currently advances beyond JWT validation but is blocked by `/api/ready` reporting `database_unavailable` until PostgreSQL credentials/database access are configured.

## Adzuna live check

- Live read-only probe succeeded for `Python Developer` in `London`, UK.
- The provider returned 646 matching jobs, with 1 job in the first page.
- The response count and page result are documented without storing or redistributing job records.
- The first returned description was confirmed as a snippet, consistent with the Adzuna API contract.
- The probe did not persist any record.
- Live collection and persistence remain disabled by configuration.

</details>
