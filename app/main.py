
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database import engine, check_database_connection

from app.routes import (
    users,
    doctors,
    availability,
    time_off,
    appointments,
    subscriptions,
)

from app.subscription_scheduler import scheduler


logger = logging.getLogger("careslot")


@asynccontextmanager
async def lifespan(app: FastAPI):

    if (
        settings.enable_background_scheduler
        and not scheduler.running
    ):
        scheduler.start()

        logger.info(
            "CareSlot subscription scheduler started."
        )

    yield

    if scheduler.running:
        scheduler.shutdown(wait=False)

        logger.info(
            "CareSlot subscription scheduler stopped."
        )


app = FastAPI(
    title="CareSlot API",
    description="Clinic Appointment Booking API",
    version="1.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------
# CORS CONFIGURATION
# ---------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    ],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "X-Request-ID",
    ],
    expose_headers=[
        "X-Request-ID",
    ],
    max_age=600,
)


# ---------------------------------------------------------
# API ROUTERS
# ---------------------------------------------------------

app.include_router(users.router)
app.include_router(doctors.router)
app.include_router(availability.router)
app.include_router(time_off.router)
app.include_router(appointments.router)
app.include_router(subscriptions.router)


# ---------------------------------------------------------
# GENERAL ENDPOINTS
# ---------------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to CareSlot API",
        "status": "running",
        "version": "1.0.0",
    }


@app.get("/health/live")
def health_live():
    return {
        "status": "alive",
        "service": "CareSlot API",
    }


@app.get("/health/ready")
def health_ready():
    try:
        check_database_connection()

        return {
            "status": "ready",
            "database": "connected",
        }

    except SQLAlchemyError:
        logger.exception(
            "CareSlot database readiness check failed."
        )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is currently unavailable.",
        )


# Keep the old health endpoint for compatibility.
@app.get("/db-check")
def check_database():
    return health_ready()
