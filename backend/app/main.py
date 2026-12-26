from uuid import uuid4

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import Response
from contextlib import asynccontextmanager

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.routers.health import router as health_router
from app.routers.v1.auth import router as auth_router
from app.routers.v1.jobs import router as jobs_router
from app.routers.v1.library import router as library_router
from app.routers.v1.analytics import router as analytics_router
from app.routers.v1.forecasts import router as forecasts_router
from app.routers.v1.feed import router as feed_router
from app.routers.v1.skills import router as skills_router
from app.routers.v1.assistant import router as assistant_router
from app.worker.scheduler import start_job_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = start_job_scheduler()
    app.state.job_scheduler = scheduler
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)

configure_logging()
settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="TalentTrend AI backend API",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_request_id(request: Request, call_next) -> Response:
    request_id = str(uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


register_exception_handlers(app)
app.include_router(health_router, prefix="/api")
app.include_router(feed_router, prefix="/api/v1/feed")
app.include_router(auth_router, prefix="/api/v1/auth")
app.include_router(library_router, prefix="/api/v1/jobs")
app.include_router(jobs_router, prefix="/api/v1/jobs")
app.include_router(analytics_router, prefix="/api/v1/analytics")
app.include_router(skills_router, prefix="/api/v1/skills")
app.include_router(forecasts_router, prefix="/api/v1/forecasts")
app.include_router(assistant_router, prefix="/api/v1/assistant")
