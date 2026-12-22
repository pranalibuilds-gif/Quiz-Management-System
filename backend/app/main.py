import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routers.analytics import router as analytics_router
from app.api.routers.attempts import router as attempts_router
from app.api.routers.auth import router as auth_router
from app.api.routers.categories import router as categories_router
from app.api.routers.certificates import router as certificates_router
from app.api.routers.leaderboard import router as leaderboard_router
from app.api.routers.questions import router as questions_router
from app.api.routers.quizzes import router as quizzes_router
from app.api.routers.users import router as users_router
from app.api.v1.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, RateLimitExceeded
from app.core.middleware import SecurityHeadersMiddleware
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.session import create_database_engine, create_session_factory
from app.tasks.sweeper import run_attempt_sweeper


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        sweeper_task = None
        if app_settings.enable_sweeper:
            sweeper_task = asyncio.create_task(
                run_attempt_sweeper(app.state.session_factory, app_settings)
            )
        try:
            yield
        finally:
            try:
                if sweeper_task is not None:
                    sweeper_task.cancel()
                    try:
                        await sweeper_task
                    except asyncio.CancelledError:
                        pass
            finally:
                await app.state.db_engine.dispose()

    app = FastAPI(title="Quiz Management API", version="0.1.0", lifespan=lifespan)
    app.state.settings = app_settings
    app.state.db_engine = create_database_engine(app_settings.database_url)
    app.state.session_factory = create_session_factory(app.state.db_engine)
    app.state.auth_rate_limiter = SlidingWindowRateLimiter()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.include_router(health_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(certificates_router, prefix="/api")
    app.include_router(attempts_router, prefix="/api")
    app.include_router(analytics_router, prefix="/api")
    app.include_router(leaderboard_router, prefix="/api")
    app.include_router(categories_router, prefix="/api")
    app.include_router(quizzes_router, prefix="/api")
    app.include_router(questions_router, prefix="/api")
    app.include_router(users_router, prefix="/api")

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {}
        if exc.status_code == 401:
            headers["WWW-Authenticate"] = "Bearer"
        if isinstance(exc, RateLimitExceeded):
            headers["Retry-After"] = str(exc.retry_after)
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
            headers=headers or None,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation_error(
        _: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        details = [
            {"location": error["loc"], "message": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Request validation failed.",
                    "details": details,
                }
            },
        )

    return app


app = create_app()
