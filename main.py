"""Stetho server. Run locally with:  fastapi dev main.py
Then open http://127.0.0.1:8000/docs to try every endpoint."""
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from database import create_tables, get_session
from models import Alert, Cycle, CycleBase, Device, Machine, Reading, RepairLabel

LEARNING_DAYS = 7


def utc(dt):
    """SQLite gives back times without a time zone; treat them as UTC."""
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def public(device: Device) -> dict:
    return device.model_dump(exclude={"api_key"})


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    yield


app = FastAPI(title="Stetho server", lifespan=lifespan)
DB = Depends(get_session)


@app.get("/")
def home():
    return {"status": "Stetho server running"}


# ---------------------------------------------------------------- machines
class MachineIn(BaseModel):
    name: str
    site: str
    machine_type: str
    profile: str = "generic_v1"
    brand: Optional[str] = None
    model_number: Optional[str] = None
    install_year: Optional[int] = None


@app.post("/machines", response_model=Machine)
def add_machine(m: MachineIn, db: Session = DB):
    machine = Machine(**m.model_dump(),
                      learning_until=datetime.now(timezone.utc) + timedelta(days=LEARNING_DAYS))
    db.add(machine)
    db.commit()
    db.refresh(machine)
    return machine


@app.get("/machines", response_model=list[Machine])
def list_machines(db: Session = DB):
    return db.exec(select(Machine)).all()


@app.get("/machines/{machine_id}")
def machine_detail(machine_id: int, db: Session = DB):
    """Health and history for one machine: what the owner's app shows."""
    machine = db.get(Machine, machine_id)
    if not machine:
        raise HTTPException(404, "machine not found")
    devices = db.exec(select(Device).where(Device.machine_id == machine_id)).all()
    open_alerts = db.exec(select(Alert).where(Alert.machine_id == machine_id, Alert.status != "resolved",
                                              Alert.status != "false_alarm")
                          .order_by(Alert.created_at.desc())).all()
    last = db.exec(select(Reading).where(Reading.machine_id == machine_id)
                   .order_by(Reading.ts.desc()).limit(1)).first()
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    recent_cycles = db.exec(select(Cycle).where(Cycle.machine_id == machine_id,
                                                Cycle.start_ts >= week_ago)).all()
    repairs = db.exec(select(RepairLabel).where(RepairLabel.machine_id == machine_id)
                      .order_by(RepairLabel.repair_date.desc())).all()
    now = datetime.now(timezone.utc)
    if any(a.kind == "fault" for a in open_alerts):
        status = "needs attention"
    elif machine.learning_until and now < utc(machine.learning_until):
        status = "learning normal"
    elif last is None or now - utc(last.ts) > timedelta(minutes=10):
        status = "no recent data"
    else:
        status = "healthy"
    return {
        "machine": machine,
        "status": status,
        "devices": [public(d) for d in devices],
        "last_reading": last,
        "cycles_last_7_days": len(recent_cycles),
        "unusual_cycles_last_7_days": sum(c.unusual for c in recent_cycles),
        "open_alerts": open_alerts,
        "repair_history": repairs,
    }


# ---------------------------------------------------------------- devices
class DeviceIn(BaseModel):
    id: str
    kind: str                      # "puck" or "plug"
    machine_id: int
    plug_address: Optional[str] = None
    firmware_version: Optional[str] = None


@app.post("/devices")
def add_device(d: DeviceIn, db: Session = DB):
    """Registers a device and returns its API key. Copy the key into the puck's
    firmware: it is only shown here (register again to get a new one)."""
    if not db.get(Machine, d.machine_id):
        raise HTTPException(404, "machine not found")
    device = db.get(Device, d.id) or Device(id=d.id, kind=d.kind)
    for k, v in d.model_dump().items():
        setattr(device, k, v)
    device.api_key = secrets.token_urlsafe(24)
    db.add(device)
    db.commit()
    db.refresh(device)
    return device.model_dump()


@app.get("/devices")
def list_devices(db: Session = DB):
    return [public(d) for d in db.exec(select(Device)).all()]


# ---------------------------------------------------------------- readings
class ReadingIn(BaseModel):
    ts: float                      # Unix time in seconds (UTC)
    power_w: Optional[float] = None
    energy_wh: Optional[float] = None
    voltage_v: Optional[float] = None
    vib_rms_g: Optional[float] = None
    vib_peak_g: Optional[float] = None
    vib_freq_hz: Optional[float] = None
    sound_db: Optional[float] = None
    sound_freq_hz: Optional[float] = None
    temp_c: Optional[float] = None
    tilt_deg: Optional[float] = None
    buffered: bool = False


class ReadingBatch(BaseModel):
    device_id: str
    boot_reason: Optional[str] = None   # sent with the first upload after a restart
    readings: list[ReadingIn]           # one or many (a Wi-Fi backlog arrives as many)


@app.post("/readings")
def add_readings(batch: ReadingBatch, x_api_key: str = Header(...), db: Session = DB):
    """The puck must send its key in an 'X-API-Key' header."""
    device = db.get(Device, batch.device_id)
    if not device or not device.api_key or not secrets.compare_digest(device.api_key, x_api_key):
        raise HTTPException(401, "unknown device or wrong API key")
    if device.machine_id is None:
        raise HTTPException(409, "device not assigned to a machine")
    for r in batch.readings:
        data = r.model_dump()
        data["ts"] = datetime.fromtimestamp(r.ts, timezone.utc)
        db.add(Reading(device_id=device.id, machine_id=device.machine_id, **data))
    device.last_seen = datetime.now(timezone.utc)
    if batch.boot_reason:
        device.last_boot_reason = batch.boot_reason
    db.add(device)
    db.commit()
    return {"ok": True, "saved": len(batch.readings)}


@app.get("/machines/{machine_id}/readings", response_model=list[Reading])
def machine_readings(machine_id: int, hours: float = 24, db: Session = DB):
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    q = (select(Reading).where(Reading.machine_id == machine_id, Reading.ts >= since)
         .order_by(Reading.ts))
    return db.exec(q).all()


# ---------------------------------------------------------------- cycles
@app.post("/cycles", response_model=Cycle)
def add_cycle(c: CycleBase, db: Session = DB):
    """Called by the ML job after it splits readings into cycles."""
    c = Cycle.model_validate(c)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


@app.get("/machines/{machine_id}/cycles", response_model=list[Cycle])
def machine_cycles(machine_id: int, limit: int = 200, db: Session = DB):
    q = (select(Cycle).where(Cycle.machine_id == machine_id)
         .order_by(Cycle.start_ts.desc()).limit(limit))
    return db.exec(q).all()


# ---------------------------------------------------------------- alerts
class AlertIn(BaseModel):
    machine_id: Optional[int] = None
    device_id: Optional[str] = None
    kind: str                      # fault, notice, food_safety
    code: str
    severity: str = "info"
    message: str
    first_cycle_id: Optional[int] = None


@app.post("/alerts", response_model=Alert)
def add_alert(a: AlertIn, db: Session = DB):
    alert = Alert(**a.model_dump())
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


@app.get("/alerts", response_model=list[Alert])
def list_alerts(status: Optional[str] = "open", machine_id: Optional[int] = None, db: Session = DB):
    q = select(Alert).order_by(Alert.created_at.desc())
    if status:
        q = q.where(Alert.status == status)
    if machine_id:
        q = q.where(Alert.machine_id == machine_id)
    return db.exec(q).all()


class AlertUpdate(BaseModel):
    status: str                    # acknowledged, resolved, false_alarm


@app.patch("/alerts/{alert_id}", response_model=Alert)
def update_alert(alert_id: int, u: AlertUpdate, db: Session = DB):
    alert = db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(404, "alert not found")
    alert.status = u.status
    now = datetime.now(timezone.utc)
    if u.status == "acknowledged":
        alert.acknowledged_at = now
    elif u.status in ("resolved", "false_alarm"):
        alert.resolved_at = now
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


# ---------------------------------------------------------------- repair labels
class RepairIn(BaseModel):
    machine_id: int
    alert_id: Optional[int] = None
    repair_date: datetime
    cause: str
    action: Optional[str] = None
    cost_usd: Optional[float] = None
    downtime_hours: Optional[float] = None
    alert_was_correct: Optional[bool] = None
    found_by: Optional[str] = None
    notes: Optional[str] = None


@app.post("/labels", response_model=RepairLabel)
@app.post("/repairs", response_model=RepairLabel)
def add_repair(r: RepairIn, db: Session = DB):
    label = RepairLabel(**r.model_dump())
    db.add(label)
    if r.alert_id:                 # logging a repair closes its alert
        alert = db.get(Alert, r.alert_id)
        if alert:
            alert.status = "resolved"
            alert.resolved_at = datetime.now(timezone.utc)
            db.add(alert)
    db.commit()
    db.refresh(label)
    return label


@app.get("/repairs", response_model=list[RepairLabel])
def list_repairs(machine_id: Optional[int] = None, db: Session = DB):
    q = select(RepairLabel).order_by(RepairLabel.repair_date.desc())
    if machine_id:
        q = q.where(RepairLabel.machine_id == machine_id)
    return db.exec(q).all()
