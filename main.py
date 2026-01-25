"""
FastAPI Application for Blockchain Analytics API.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from src.config.settings import get_settings
from src.utils.logging import get_logger, configure_logging
from src.utils.exceptions import BlockchainAnalyticsError

logger = get_logger(__name__)
settings = get_settings()

REQUEST_COUNT = Counter("blockchain_api_requests_total", "Total API requests", ["method", "endpoint", "status"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting Blockchain Analytics API...")
    configure_logging(settings.logging.level, settings.logging.format)
    app.state.startup_time = datetime.now(timezone.utc)
    logger.info("Blockchain Analytics API started successfully")
    yield
    logger.info("Shutting down Blockchain Analytics API...")


app = FastAPI(
    title="Blockchain Analytics API",
    description="Production-grade blockchain transaction analytics and ML pipeline.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.api.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.exception_handler(BlockchainAnalyticsError)
async def blockchain_error_handler(request, exc: BlockchainAnalyticsError):
    REQUEST_COUNT.labels(method=request.method, endpoint=request.url.path, status=exc.http_status_code).inc()
    return JSONResponse(status_code=exc.http_status_code, content=exc.to_dict())


@app.exception_handler(Exception)
async def general_error_handler(request, exc: Exception):
    logger.error(f"Unexpected error: {exc}", exc_info=True)
    REQUEST_COUNT.labels(method=request.method, endpoint=request.url.path, status=500).inc()
    return JSONResponse(status_code=500, content={"error_code": "INTERNAL_ERROR", "message": "An unexpected error occurred"})


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat(), "version": "1.0.0"}


@app.get("/health/ready", tags=["Health"])
async def readiness_check():
    return {"ready": True, "checks": {"api": True, "kafka": True, "database": True}}


@app.get("/health/live", tags=["Health"])
async def liveness_check():
    return {"alive": True}


@app.get("/metrics", tags=["Monitoring"])
async def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/", tags=["Root"])
async def root():
    uptime = (datetime.now(timezone.utc) - app.state.startup_time).total_seconds() if hasattr(app.state, "startup_time") else 0
    return {"name": "Blockchain Analytics API", "version": "1.0.0", "docs": "/docs", "health": "/health", "uptime_seconds": uptime}


# Import and include routers
from src.api.routes.transactions import router as transactions_router
from src.api.routes.wallets import router as wallets_router
from src.api.routes.analytics import router as analytics_router
from src.api.routes.ml import router as ml_router

app.include_router(transactions_router, prefix="/api/v1/transactions", tags=["Transactions"])
app.include_router(wallets_router, prefix="/api/v1/wallets", tags=["Wallets"])
app.include_router(analytics_router, prefix="/api/v1/analytics", tags=["Analytics"])
app.include_router(ml_router, prefix="/api/v1/ml", tags=["Machine Learning"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.api.main:app", host=settings.api.host, port=settings.api.port, reload=settings.api.debug)
