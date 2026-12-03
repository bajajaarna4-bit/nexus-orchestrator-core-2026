from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.api.routes.agent import router as agent_router
from app.api.routes.health import router as health_router
from app.api.routes.ingest import router as ingest_router
from app.api.routes.metrics import router as metrics_router
from app.api.routes.safety import router as safety_router
from app.api.routes.ws import router as ws_router
from app.api.routes.ws import router as ws_router
from app.api.routes.ws import router as ws_router
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.core.middleware import RequestContextMiddleware

logger = get_logger("selflearner.app")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan managing startup and shutdown operations."""
    settings = get_settings()
    setup_logging(log_level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)
    logger.info(
        f"Starting {settings.APP_NAME} v{settings.APP_VERSION} in {settings.APP_ENV} mode",
        extra={
            "app_name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
            "debug": settings.DEBUG,
        },
    )
    if settings.APP_ENV != "testing":
        try:
            from app.api.routes.metrics import (
                get_benchmark_suite,
                get_curriculum_engine,
                get_memory_manager,
                get_reflection_module,
                get_skill_library,
            )
            from app.api.routes.safety import get_approval_queue, get_audit_log
            from app.core.bootstrap_data import bootstrap_prototype_data

            await bootstrap_prototype_data(
                memory=get_memory_manager(),
                reflection=get_reflection_module(),
                skills_lib=get_skill_library(),
                curriculum=get_curriculum_engine(),
                benchmarks=get_benchmark_suite(),
                approvals=get_approval_queue(),
                audit_log=get_audit_log(),
            )
        except Exception as exc:
            logger.warning(f"Prototype bootstrap skipped/failed: {exc}")
    yield
    logger.info(f"Shutting down {settings.APP_NAME}")


def create_application() -> FastAPI:
    """Factory creating and configuring the FastAPI instance."""
    settings = get_settings()

    application = FastAPI(
        title=f"{settings.APP_NAME} API",
        version=settings.APP_VERSION,
        description=(
            "Autonomous self-learning AI agent system backend. "
            "Features agent core, memory, skills synthesis, ingestion, "
            "evaluation loops, and isolated code execution sandbox."
        ),
        lifespan=lifespan,
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
    )

    # CORS configuration
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Custom correlation ID and structured access logging middleware
    application.add_middleware(RequestContextMiddleware)

    # Top-level direct routes
    application.include_router(health_router)
    application.include_router(agent_router)
    application.include_router(ingest_router)
    application.include_router(metrics_router)
    application.include_router(safety_router)
    application.include_router(ws_router)

    # Versioned API routes /api/v1/...
    application.include_router(api_router)

    @application.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(f"Global unhandled error: {exc}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "Internal Server Error",
                "message": "An unexpected error occurred. Please consult system logs.",
            },
        )

    return application


app = create_application()
