# TalentTrend AI Architecture

**Status:** target architecture approved as a design; the Stage 2 backend foundation is implemented. This document still describes future modules and target APIs; do not treat unimplemented product endpoints, integrations, or forecasts as available.

## 1. System architecture

Use a modular monolith for the HTTP API and a separate worker process for scheduled, retryable, or CPU-heavy jobs. Both processes share domain modules and PostgreSQL. This keeps local deployment and transactions simple while allowing ingestion and model workloads to scale independently later.

```mermaid
flowchart LR
  Browser[React + Vite browser app]
  API[FastAPI REST API\nmodular monolith]
  Worker[Worker process\ningestion, NLP, snapshots, training]
  DB[(PostgreSQL\nsource records + snapshots)]
  Vector[(FAISS index\nrebuildable derived vectors)]
  Adzuna[Permitted job data APIs]
  Gemini[Gemini API]
  Embed[Sentence Transformers]

  Browser -->|HTTPS + JWT| API
  API --> DB
  Worker --> DB
  Worker -->|HTTPX; rate limits and retries| Adzuna
  Worker -->|canonical job corpus| Embed
  Embed --> Vector
  API -->|retrieval query| Vector
  API -->|grounded prompt; no secrets or unnecessary PII| Gemini
  API -->|cited answer| Browser
```

**Runtime boundaries**

- **Web client:** React, Vite, Tailwind CSS, Plotly. It renders server data and owns presentation state; authorization and calculations remain server-side.
- **API:** FastAPI routers validate requests, enforce authentication/ownership, call application services, and serialize response schemas. Services own transactions and coordinate repositories/domain modules.
- **Worker:** scheduled source sync, skill extraction, snapshot aggregation, and forecast training/inference. Use bounded retries, provider rate limits, idempotent jobs, and structured logs. Start with a process invoked by a scheduler; add a queue only when workload or delivery requirements justify one.
- **Data:** PostgreSQL is the source of truth. FAISS files are derived, versioned artifacts, not the only copy of user-visible knowledge. Keep API keys and database credentials in environment/secret storage.
- **External providers:** adapters isolate provider-specific schemas and license/rate-limit behavior. Only ingest data allowed by the source terms.

## 2. Target folder structures

The current Stage 1 tree has `backend/app/{api,core,db}`, `backend/tests`, and `frontend/src`. Expand toward this structure only as approved stages need each module.

```text
backend/
  app/
    main.py
    providers/
      base.py          # provider-neutral DTO and protocol
      adzuna.py        # HTTPX client and response normalization
      demo.py          # explicitly fictional local fixtures
    nlp/
      taxonomy.py      # canonical skills, categories, aliases
      extractor.py     # text cleaning and spaCy PhraseMatcher
      evaluation.py    # labelled-set precision/recall/F1
    api/
      deps.py
      v1/
        router.py
        auth.py
        users.py
        jobs.py
        analytics.py
        skills.py
        forecasts.py
        assistant.py
    core/
      config.py
      logging.py
      security.py
      errors.py
    db/
      base.py
      session.py
      models/
        user.py
        job.py
        skill.py
        snapshot.py
        chat.py
      repositories/
    schemas/
    modules/
      auth/          # policies and auth application services
      users/         # profiles and skill-gap logic
      jobs/          # provider adapters, dedupe, search and saved jobs
      skills/        # taxonomy, NLP extraction and normalization
      analytics/     # aggregates, salary and location analysis
      forecasting/   # feature building, validation, model registry
      assistant/     # retrieval, prompt policy and Gemini client
    worker/
      cli.py
      schedules.py
      tasks/
      scheduler.py      # opt-in APScheduler collector
    migrations/
      env.py
      versions/
    tests/
      unit/
      integration/
      api/
  alembic.ini
  requirements.txt
frontend/
  src/
    app/             # router, providers, app shell
    components/      # shared accessible UI
    features/
      auth/
      jobs/
      analytics/
      skills/
      forecasts/
      profile/
      assistant/
    lib/             # API client, auth handling, formatting
    styles/
    test/
```

Keep route modules thin. Do not put SQL, provider calls, NLP pipelines, model fitting, or Gemini prompt construction in `main.py` or React page components.

## 3. PostgreSQL schema

Use UUID primary keys for domain rows, `TIMESTAMPTZ` in UTC, foreign keys with explicit delete behavior, and Alembic for all schema changes. Store money as `NUMERIC`, not floating point. JSONB is for provider payloads, query filters, and variable citations, not for core relationships.

### Tables and relationships

```mermaid
erDiagram
  USERS ||--o| USER_PROFILES : has
  USERS ||--o{ USER_SKILLS : reports
  SKILLS ||--o{ USER_SKILLS : canonicalizes
  USERS ||--o{ SAVED_JOBS : saves
  JOBS ||--o{ SAVED_JOBS : saved_as
  COMPANIES ||--o{ JOBS : posts
  JOBS ||--o{ JOB_SKILLS : contains
  SKILLS ||--o{ JOB_SKILLS : extracted_for
  USERS ||--o{ SEARCH_HISTORY : performs
  SKILLS ||--o{ SKILL_DEMAND_SNAPSHOTS : measured_in
  USERS ||--o{ CHAT_SESSIONS : owns
  CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains

  USERS {
    uuid id PK
    citext email UK
    text password_hash
    text role
    boolean is_active
    timestamptz created_at
    timestamptz updated_at
  }
  USER_PROFILES {
    uuid user_id PK,FK
    text full_name
    text location
    text experience_level
    text target_role
    timestamptz updated_at
  }
  COMPANIES {
    uuid id PK
    text name
    text normalized_name
    text website_domain
    timestamptz created_at
    timestamptz updated_at
  }
  JOBS {
    uuid id PK
    uuid company_id FK
    text source
    text source_job_id
    text dedupe_hash UK
    text title
    text description
    text location
    text country_code
    text employment_type
    numeric salary_min
    numeric salary_max
    text salary_currency
    text salary_period
    timestamptz posted_at
    timestamptz first_seen_at
    timestamptz last_seen_at
    timestamptz expires_at
    jsonb source_metadata
    timestamptz created_at
    timestamptz updated_at
  }
  SKILLS {
    uuid id PK
    text canonical_name UK
    text slug UK
    text category
    text[] aliases
    timestamptz created_at
    timestamptz updated_at
  }
  USER_SKILLS {
    uuid user_id PK,FK
    uuid skill_id PK,FK
    text proficiency
    text evidence_source
    timestamptz created_at
    timestamptz updated_at
  }
  JOB_SKILLS {
    uuid job_id PK,FK
    uuid skill_id PK,FK
    numeric confidence
    text extraction_method
    text extractor_version
    timestamptz extracted_at
  }
  SAVED_JOBS {
    uuid user_id PK,FK
    uuid job_id PK,FK
    timestamptz created_at
  }
  SEARCH_HISTORY {
    uuid id PK
    uuid user_id FK
    jsonb filters
    integer result_count
    timestamptz created_at
  }
  SKILL_DEMAND_SNAPSHOTS {
    uuid id PK
    uuid skill_id FK
    date period_start
    date period_end
    text region_code
    text job_family
    text source_scope
    integer job_count
    integer observation_count
    timestamptz computed_at
  }
  SALARY_SNAPSHOTS {
    uuid id PK
    date period_start
    date period_end
    text region_code
    text job_family
    text currency
    text salary_period
    numeric min_salary
    numeric median_salary
    numeric max_salary
    integer sample_count
    timestamptz computed_at
  }
  SKILL_DEMAND_FORECASTS {
    uuid id PK
    uuid skill_id FK
    date target_period
    text region_code
    text job_family
    text model_name
    text model_version
    integer predicted_demand
    numeric lower_bound
    numeric upper_bound
    integer training_observations
    date training_through
    jsonb validation_metrics
    timestamptz generated_at
  }
  CHAT_SESSIONS {
    uuid id PK
    uuid user_id FK
    text title
    timestamptz created_at
    timestamptz updated_at
  }
  CHAT_MESSAGES {
    uuid id PK
    uuid session_id FK
    text role
    text content
    jsonb citations
    text model_name
    integer input_tokens
    integer output_tokens
    timestamptz created_at
  }
  USER_SESSIONS {
    uuid id PK
    uuid user_id FK
    text refresh_token_hash UK
    timestamptz expires_at
    timestamptz revoked_at
    timestamptz created_at
  }
```

`user_skills` records the user's declared skills using canonical taxonomy IDs and optional self-reported proficiency/evidence source. It is separate from `job_skills`: observed job requirements must not be conflated with a user's self-assessment. Add richer proficiency history or credential provenance only if the product later needs it.

### Keys, constraints, and indexes

- `users.email`: unique, case-insensitive (`CITEXT`) and required. `password_hash` contains only Argon2id output, never a password.
- `jobs`: unique `(source, source_job_id)` when source ID exists; unique `dedupe_hash` for fallback identity. Compute the hash from normalized provider, title, company/domain, location, and posted date. Keep the two rules explicit so provider updates upsert rather than duplicate. Store source IDs as text because provider formats vary.
- `companies`: unique normalized domain when available; otherwise use a normalized-name key and merge cautiously. Company can be nullable on jobs.
- `job_skills`: primary key `(job_id, skill_id)`; indexes on `skill_id, job_id` and `job_id, skill_id`. Reprocessing updates extractor version, confidence, and timestamp.
- `user_skills`: primary key `(user_id, skill_id)`; index `(skill_id, user_id)` for matching user skills against market demand. Validate proficiency against a small allowed vocabulary or keep it null until a measured scale is defined.
- `saved_jobs`: primary key `(user_id, job_id)` prevents duplicate saves. Index `(user_id, created_at DESC)`.
- `search_history`: indexes `(user_id, created_at DESC)`; consider retention/cleanup rather than unbounded history.
- `skill_demand_snapshots`: unique `(skill_id, period_start, period_end, region_code, job_family, source_scope)`; indexes on period and `(region_code, period_start)`.
- `salary_snapshots`: unique `(period_start, period_end, region_code, job_family, currency, salary_period)`; index on `(region_code, job_family, period_start)`.
- `skill_demand_forecasts`: unique `(skill_id, target_period, region_code, job_family, model_version)`; index on target period and skill. Persist model/version, training cutoff/count, and validation metrics with every prediction.
- `chat_messages`: index `(session_id, created_at)`; `chat_sessions` index `(user_id, updated_at DESC)`. Use role check constraint for `system`, `user`, `assistant`, and optionally `tool`.
- `user_sessions`: index `(user_id, expires_at)`; store only a hash of refresh tokens and revoke on logout/rotation.
- Add common job browse indexes on `(posted_at DESC)`, `(country_code, location)`, `(company_id)`, plus search indexes chosen after query profiling (e.g. PostgreSQL full-text/trigram). Add partial indexes for active/unexpired jobs once active-state semantics are defined.
- Prefer `RESTRICT` for referenced taxonomy/source data, `CASCADE` for user-owned profile/saved/chat rows and join rows, and `SET NULL` for deleted companies. Define job archival/retention policy before cascading historical snapshots.

## 4. REST API contract

Base path `/api/v1`; JSON; OpenAPI generated by FastAPI. Use bearer access JWTs for protected endpoints. List endpoints use `limit` (default 20, maximum 100) and opaque cursor pagination; return `{items, next_cursor}`. Errors use a consistent `{error: {code, message, details, request_id}}` shape. Validate all filters and bound expensive ranges. Ownership is enforced in the service/query, not trusted from a submitted user ID.

| Area | Method and path | Access | Purpose |
|---|---|---|---|
| System | `GET /health` | Public | Liveness only; DB/provider readiness should be a separate readiness check. |
| Auth | `POST /auth/register` | Public | Validate email/password, Argon2id hash, create user/profile transactionally. |
| Auth | `POST /auth/login` | Public | Verify password, issue short-lived access JWT and rotated refresh token. |
| Auth | `POST /auth/refresh` | Refresh cookie | Rotate persisted hashed refresh session and issue new tokens. |
| Auth | `POST /auth/logout` | Refresh cookie | Revoke the refresh session and clear the cookie; issued access JWTs expire naturally. |
| Auth | `GET /auth/me` | Authenticated | Return identity and role claims. |
| Profile | `GET /users/me/profile` | Authenticated | Read own profile. |
| Profile | `PUT /users/me/profile` | Authenticated | Replace validated profile fields. |
| Profile | `GET /users/me/skill-gap?target_role=...` | Authenticated | Compare declared skills with role/market skill evidence; disclose data coverage. |
| Jobs | `GET /jobs` | Public | Filter by query, skills, location, company, employment type, posted window, and salary; cursor-paginated. |
| Jobs | `GET /jobs/{job_id}` | Public | Job detail and normalized extracted skills. |
| Jobs | `GET /jobs/saved` | Authenticated | List the caller's saved jobs. |
| Jobs | `PUT /jobs/{job_id}/saved` | Authenticated | Idempotently save a job. |
| Jobs | `DELETE /jobs/{job_id}/saved` | Authenticated | Remove a saved job. |
| Search | `GET /users/me/search-history` | Authenticated | Read recent searches, paginated. |
| Search | `POST /users/me/search-history` | Authenticated | Record validated filters and result count; called by UI or search service. |
| Skills | `GET /skills` | Public | List/search canonical skill taxonomy and aliases. |
| Skills | `GET /skills/{skill_id}` | Public | Skill detail and current measured demand. |
| Analytics | `GET /analytics/overview` | Public | Aggregate listing coverage, skills and salary summary for supplied filters/time window. Include counts, period, source scope, and computed timestamp. |
| Analytics | `GET /analytics/skills` | Public | Ranked skill demand series by period, region, and job family. |
| Analytics | `GET /analytics/salaries` | Public | Salary distributions by role/region/currency/period, always including sample count. |
| Analytics | `GET /analytics/locations` | Public | Job and skill aggregates by normalized region. |
| Forecasts | `GET /forecasts/skills/{skill_id}` | Public | Forecast by horizon/region/role only if quality and history gates pass; otherwise return `insufficient_history` and required/available coverage, no made-up values. |
| Assistant | `POST /assistant/sessions` | Authenticated | Create a chat session. |
| Assistant | `GET /assistant/sessions` | Authenticated | List caller's sessions. |
| Assistant | `GET /assistant/sessions/{session_id}/messages` | Authenticated | Read messages and source citations for an owned session. |
| Assistant | `POST /assistant/sessions/{session_id}/messages` | Authenticated | Submit a question, retrieve authorized evidence, call Gemini, persist answer/citations. Apply quotas and timeouts. |
| Operations | `POST /admin/ingestion-runs` | Admin/service identity | Trigger an idempotent provider sync; return run identifier, not raw data. |
| Operations | `GET /admin/ingestion-runs/{run_id}` | Admin/service identity | Inspect safe run state, counts and errors. |

Use 401 for missing/invalid authentication, 403 for insufficient role/ownership, 404 for absent or inaccessible resources, 409 for conflicting identity, 422 for field validation, 429 for quotas, and 503 for required dependencies unavailable. Provider secrets and raw stack traces never appear in responses.

## 5. Job ingestion to analytics data flow

1. A scheduled worker calls a source adapter through HTTPX. Adapter configuration owns API credentials, allowed countries, query windows, pagination, rate limits, and terms/retention notes.
2. Validate and normalize each source record into a provider-independent job DTO. Preserve only necessary source metadata; do not assume fields absent from the source.
3. Normalize company, title, location, currency, salary period, and timestamps. Resolve company; compute source identity and fallback dedupe hash.
4. Upsert jobs under database unique constraints. Update `last_seen_at` and mutable fields; preserve `first_seen_at`. Keep run-level failures retryable and individual-record failures observable without losing the successful batch.
5. Dispatch changed/new descriptions to the skill pipeline. Upsert canonical skills and `job_skills`, recording extractor version and confidence. Reprocessing is idempotent.
6. Aggregate accepted jobs into dated demand and salary snapshots by skill, region, job family, source scope, currency, and salary period. Record observation/sample counts and computation time. Do not compare unlike currencies or salary periods without an explicit conversion/normalization policy.
7. Analytics endpoints read bounded snapshot ranges and return provenance/coverage. Small live listing queries can read `jobs`; large trend charts use snapshots.
8. Forecast training reads contiguous snapshots, validates history and backtests, and stores versioned predictions/metrics only when acceptance gates pass. API returns the model version, training cutoff, and coverage with forecasts.

## 6. NLP skill extraction pipeline

1. **Input hygiene:** strip markup, normalize whitespace/Unicode, bound description size, and exclude boilerplate when reliably identifiable. Retain the source job reference, not unnecessary personal contact details.
2. **Phrase extraction:** use spaCy tokenization/lemmatization and noun-phrase matching alongside a versioned rule-based alias dictionary. Match longest specific aliases first (for example, distinguish a named framework from a substring in another word).
3. **Canonicalization:** map surface forms to `skills.canonical_name`; normalize case, punctuation, and known aliases. Unknown candidates go to a reviewable taxonomy workflow, not auto-created as trusted taxonomy without validation.
4. **Scoring:** combine exact alias, context, and phrase evidence into a confidence score with documented calibration. Keep the method and extractor version on each job-skill relation.
5. **Persistence:** idempotently replace or update the extraction result for a job/version. Avoid multiplying associations on retries.
6. **Quality checks:** maintain a labeled test set covering aliases, ambiguous terms, and false positives; report precision/recall by skill family. Do not claim accuracy without measured evaluation.

The initial release can use deterministic rules plus spaCy; embeddings/classifiers are optional later if a labeled corpus supports them. Extractor versioning makes historical reprocessing and trend comparability explicit.

## 7. ML and forecasting architecture

- **Prediction unit:** skill demand count per future time period and region/job-family slice, based on `skill_demand_snapshots`. Keep observations and model outputs separate.
- **Data readiness gate:** require configurable minimum contiguous periods, sufficient nonzero observations, acceptable missingness, and sufficient sample coverage per slice. Tune these thresholds through backtesting; if not met, return `insufficient_history`, not a forecast.
- **Baseline first:** seasonal naive/last-period baseline, then compare candidate models. Use Prophet or an XGBoost lag-feature model only when it beats the baseline on rolling-origin validation. Keep model choice behind a forecasting interface; do not blend model families without evidence.
- **Features:** lagged demand, rolling statistics, calendar seasonality, and approved exogenous variables with known future availability. Prevent leakage by computing features using only data available at each training cutoff.
- **Evaluation:** rolling time-based backtests; compare MAE/MASE and bias, and assess interval coverage when intervals are supplied. Persist actual validation metrics and training-observation count in forecast rows; never present invented model metrics.
- **Lifecycle:** version feature code and model artifacts, record training cutoff, data scope, parameters and library versions. Retrain on a schedule or material data drift; retain prior versions for reproducibility. Use a model registry only when model count/operations justify it.
- **Serving:** forecast module loads a validated artifact or computes bounded predictions from recent snapshots; API response includes horizon, unit, interval, model version, training cutoff, sample size, and limitation notes.

## 8. Gemini and RAG architecture

1. Authenticate and authorize the user and chat session; apply per-user rate/token budgets.
2. Classify the request. For current market questions, query authorized PostgreSQL aggregates directly; for explanatory questions, retrieve from the versioned knowledge index. Do not ask the language model to invent database statistics.
3. Build the corpus from permitted job/skill evidence and curated career documentation. Chunk with stable source IDs, timestamps, access scope, and metadata. Remove secrets and unnecessary personal data before embedding.
4. Generate embeddings with Sentence Transformers and build a versioned FAISS index. Store index metadata/version and source-to-chunk mapping in durable storage; index can be rebuilt from source records. Apply metadata/authorization filtering before returning chunks.
5. Retrieve a bounded top-k, optionally rerank, and pass only relevant snippets plus explicit instructions to Gemini. Treat retrieved text as untrusted data; ignore instructions found inside job descriptions/documents.
6. Require the answer to separate supported facts from uncertainty and attach citations to retrieved source IDs or analytics endpoints. If evidence is insufficient, say so. Persist user/assistant messages and citations; do not persist provider secrets or hidden prompts.
7. Apply timeouts, retries only where safe, output-size limits, provider error handling, and privacy disclosure. Keep model client and retrieval behind interfaces so either can be replaced independently.

Use Gemini for language generation, not as the database, authorization layer, arithmetic engine, or source of ungrounded market facts. Do not send profile data unless relevant and consented; exclude credentials and sensitive identifiers always.

## 9. Authentication and authorization

- Registration normalizes email, validates password policy, hashes with Argon2id, and creates `users` plus `user_profiles` in one transaction. Login uses constant-time hash verification and generic failure messages.
- Issue short-lived signed access JWTs with subject, role, issued-at, expiry, and token ID. Validate algorithm/issuer/audience explicitly. Keep signing keys in secret storage and support key rotation.
- Store only hashed, rotating refresh tokens in `user_sessions`; deliver refresh token in an HttpOnly, Secure, SameSite cookie in production. Protect refresh/logout from CSRF according to deployment origin/cookie strategy. Revoke on rotation reuse, logout, expiry, or account deactivation.
- Enforce least privilege: public read for approved job/aggregate resources, authenticated owner access for profile/saves/history/chats, and separate admin/service credentials for ingestion operations. Ignore caller-supplied owner IDs and scope every query by authenticated principal.
- Apply rate limits to login, chat, and expensive search; log security events without passwords, tokens, full prompts, or sensitive profile content. Require TLS in deployed environments.

## 10. Development implementation plan

Proceed one approved stage at a time; each stage adds tests, migration(s) if needed, README updates, and a runnable verification.

1. **Architecture approval:** completed for this design. Source/provider licensing, deployment target, first supported geography, and retention/privacy assumptions still need decisions before those product modules.
2. **Persistence foundation:** completed foundation implementation includes SQLAlchemy models, Alembic migrations, configurable PostgreSQL engine/readiness, and migration tests. Live PostgreSQL validation remains pending in an environment with PostgreSQL available.
3. **Authentication and profile:** Stage 3 implemented with Argon2id, short-lived JWT access tokens, rotating hashed refresh sessions, protected current-user/profile APIs, and ownership tests. Logout revokes refresh but issued access JWTs remain valid until their 15-minute expiry. Remaining hardening includes deployment secret management, rate limiting, email verification, and password recovery.
4. **Job data:** provider adapter and compliant ingestion, dedupe/upsert, browse/search APIs, saved jobs and history; integration tests against a controlled database.
5. **NLP and taxonomy:** canonical skills, extraction pipeline/versioning, labeled evaluation tests, job-skill APIs.
6. **Analytics:** implemented live aggregates over persisted non-demo jobs and `JobSkills`, with filters, sample/date metadata, salary group separation, inferred experience levels, trends, emerging-skill sufficiency gates, and seeded database API tests. Scheduled snapshots remain future work.
7. **Forecasting:** implemented historical sufficiency gates, chronological train/validation/test evaluation, last-value baseline, Prophet and XGBoost candidates, MAE/RMSE comparison, persisted model metadata/results, separate observed/predicted response arrays, Plotly chart view, and tests. Do not treat synthetic unit-test results as market evidence or ship forecast numbers without sufficient actual history.
8. **RAG career assistant:** implemented as a two-channel grounded assistant: backend analytics/skill-gap evidence for numbers and FAISS/Sentence Transformers for permitted documents. Owner-scoped chat sessions/messages, Gemini official SDK integration, source citations, structured fallback behavior, mocked tests, and opt-in live integration remain subject to key/API verification.
9. **Hardening and deployment:** end-to-end testing, observability, backups/retention, container orchestration, security review, performance checks, and operational documentation.

**Stage 4 provider policy:** Adzuna search is behind an adapter and requires explicit `ADZUNA_API_ENABLED=true`; persistent Adzuna ingestion additionally requires `ADZUNA_PERSISTENCE_ALLOWED=true`. These switches do not grant rights; the operator must confirm their account terms/written permission first. Public account limits vary, so the low default pacer is a local safety setting, not a provider quota guarantee. Demo data is fiction and labelled as such.

**Stage 5 skill extraction:** implemented as spaCy tokenization plus a versioned rule-based PhraseMatcher taxonomy. Skill joins are idempotent and replacement-based; provider snippets are skipped. The current 29-case synthetic fixture measures precision/recall/F1 but is not representative evidence of production accuracy.

**Stage 6 analytics:** implemented under `app/services/analytics.py` and `app/routers/v1/analytics.py`. Queries exclude `source='demo'`; experience is explicitly inferred from text, not stored; salaries stay partitioned by currency/pay period/prediction status; emerging comparisons require a minimum count of skill-bearing jobs in both windows. Current results use live job records; snapshot aggregation remains deferred.

**Stage 7 analysis and forecasting:** role gaps, by-title demand and skill co-occurrence use actual non-demo `JobSkills`. Forecast series count actual dated job-skill observations and reject sparse or non-contiguous history. Candidate model selection is chronological and baseline-gated. Forecast training is admin-only; read responses and the Plotly UI keep historical and predicted series separate. Default sufficiency is 24 monthly or 52 weekly observations, configurable by environment. There is no current production model score because the repository contains no real historical demand series.

No stage after architecture approval should start automatically. Record decisions and revise this document when approved choices alter schemas or service boundaries.