from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()
readings = []  # temporary; swap for a database later

class Reading(BaseModel):
    device_id: str
    timestamp: float
    power_w: float | None = None   # None = plug unreachable, never 0
    vib_rms_g: float
    sound_db: float
    temp_c: float

@app.get("/")
def home():
    return {"status": "Stetho server running"}

@app.post("/readings")
def add_reading(r: Reading):
    readings.append(r)
    return {"ok": True, "count": len(readings)}

@app.get("/readings")
def list_readings():
    return readings[-100:]