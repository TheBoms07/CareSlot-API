from app.routes import users, doctors, availability, time_off, appointments
from fastapi import FastAPI
from app.database import engine


app = FastAPI(
    title="CareSlot API",
    description="Clinic Appointment Booking API",
    version="1.0.0"
)

app.include_router(users.router)
app.include_router(doctors.router)
app.include_router(availability.router)
app.include_router(time_off.router)
app.include_router(appointments.router)

@app.get("/")
def home():
    return {"message": "Welcome to CareSlot API"}

@app.get("/db-check")
def check_database():
    try:
        with engine.connect() as connection:
            return {"message": "CareSlot database connected successfully!"}
    except Exception as error:
        return {"message": "Database connection failed", "error": str(error)}