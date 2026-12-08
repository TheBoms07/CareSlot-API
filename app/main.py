from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.routes import (
    users,
    doctors,
    availability,
    time_off,
    appointments,
    subscriptions,
)
from app.database import engine
from app.subscription_scheduler import scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start the subscription scheduler when the API starts.
    if not scheduler.running:
        scheduler.start()
        print("Subscription scheduler started successfully")

    yield

    # Stop the scheduler when the API shuts down.
    if scheduler.running:
        scheduler.shutdown(wait=False)
        print("Subscription scheduler stopped successfully")


app = FastAPI(
    title="CareSlot API",
    description="Clinic Appointment Booking API",
    version="1.0.0",
    lifespan=lifespan,
)


app.include_router(users.router)
app.include_router(doctors.router)
app.include_router(availability.router)
app.include_router(time_off.router)
app.include_router(appointments.router)
app.include_router(subscriptions.router)


@app.get("/")
def home():
    return {"message": "Welcome to CareSlot API"}


@app.get("/db-check")
def check_database():
    try:
        with engine.connect():
            return {
                "message": "CareSlot database connected successfully!"
            }
    except Exception as error:
        return {
            "message": "Database connection failed",
            "error": str(error),
        }