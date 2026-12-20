"""ZYNOVATE FOODWISE AI - FastAPI Application Entrypoint."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.database.connection import check_database_connection
from app.routes import (
    analytics,
    auth,
    batches,
    categories,
    donations,
    inventory,
    notifications,
    partners,
    predictions,
    pricing,
    products,
    sales,
    surplus,
    users,
)
from app.services.scheduler_service import shutdown_scheduler, start_scheduler
from app.websocket.manager import ws_manager

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown hooks for background scheduler and diagnostics."""
    logger.info("Starting %s v%s (env=%s)", settings.APP_NAME, settings.APP_VERSION, settings.ENVIRONMENT)
    if check_database_connection():
        logger.info("PostgreSQL database connection verified.")
    else:
        logger.warning("PostgreSQL database is currently unreachable on startup.")
    start_scheduler()
    try:
        yield
    finally:
        shutdown_scheduler()
        logger.info("Application shutdown complete.")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Real-Time Dynamic Food Pricing & Surplus Clearance Engine backend API. "
        "Provides PostgreSQL-backed inventory, batch safety, transactional sales, "
        "ML demand forecasting integration, dynamic pricing optimization integration, "
        "surplus assessment, food donation workflows, notifications, WebSockets, and analytics."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# Configure CORS for separate React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


# Standardized secure error handlers
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": "HTTP_ERROR",
            "detail": exc.detail,
            "status_code": exc.status_code,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    sanitized_errors = []
    for err in exc.errors():
        sanitized_errors.append(
            {
                "loc": list(err.get("loc", [])),
                "msg": err.get("msg", "Invalid input"),
                "type": err.get("type", "value_error"),
            }
        )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "error": "VALIDATION_ERROR",
            "detail": sanitized_errors,
            "status_code": status.HTTP_422_UNPROCESSABLE_CONTENT,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "INTERNAL_SERVER_ERROR",
            "detail": "An unexpected internal error occurred.",
            "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


# Register versioned REST API routers under /api/v1
api_prefix = settings.API_V1_PREFIX
for router in (
    auth.router,
    users.router,
    categories.router,
    products.router,
    inventory.router,
    batches.router,
    sales.router,
    predictions.router,
    pricing.router,
    surplus.router,
    partners.router,
    donations.router,
    notifications.router,
    analytics.router,
):
    app.include_router(router, prefix=api_prefix)


@app.get("/", tags=["Health"], summary="API root metadata")
def root() -> dict:
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "api_prefix": api_prefix,
    }


@app.get("/health", tags=["Health"], summary="Live service and PostgreSQL health check")
def health_check() -> JSONResponse:
    db_ok = check_database_connection()
    payload = {
        "status": "healthy" if db_ok else "degraded",
        "database": "connected" if db_ok else "unavailable",
        "websocket_connections": ws_manager.active_connections_count,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )


@app.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    channel: str = Query(default="all", description="all|inventory|sales|pricing|batches|donations|notifications"),
) -> None:
    """Real-time event stream for store dashboards and partner portals."""
    allowed_channels = {"all", "inventory", "sales", "pricing", "batches", "donations", "notifications"}
    selected = channel if channel in allowed_channels else "all"
    await ws_manager.connect(websocket, channel=selected)
    try:
        while True:
            # Keep connection alive; ignore client pings or respond cleanly
            data = await websocket.receive_text()
            if data.strip().lower() == "ping":
                await websocket.send_json({"event": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception:
        await ws_manager.disconnect(websocket)
