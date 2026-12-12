"""Database tables for Stetho.

machines      the appliance being watched (fridge, espresso machine...)
devices       the hardware attached to it (one puck + one plug per machine)
readings      one row per device per minute: summarized sensor features
cycles        one row per on/off run, made by the ML job from readings
alerts        fault alerts and non-fault notices (outage, puck moved, food safety)
repair_labels what a technician actually found, used to check and improve the ML
"""
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- machines
class Machine(SQLModel, table=True):
    __tablename__ = "machines"
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str                                   # "Back kitchen fridge"
    site: str                                   # business or building name
    machine_type: str = Field(index=True)       # fridge, freezer, espresso, dryer, oven...
    profile: str = "generic_v1"                 # which rule set + settings to use, e.g. "fridge_v1"
    brand: Optional[str] = None
    model_number: Optional[str] = None          # lets same-model machines learn from each other
    install_year: Optional[int] = None          # for age-based reminders
    learning_until: Optional[datetime] = None   # end of the 7-day "learn normal" period
    created_at: datetime = Field(default_factory=now_utc)


# ---------------------------------------------------------------- devices
class Device(SQLModel, table=True):
    __tablename__ = "devices"
    id: str = Field(primary_key=True)           # puck: ESP32 MAC address; plug: Shelly device ID
    kind: str                                   # "puck" or "plug"
    machine_id: Optional[int] = Field(default=None, foreign_key="machines.id", index=True)
    plug_address: Optional[str] = None          # puck only: the plug's IP or mDNS name
    firmware_version: Optional[str] = None
    last_seen: Optional[datetime] = None
    last_boot_reason: Optional[str] = None      # power_on, crash, update
    base_tilt_deg: Optional[float] = None       # mounting angle, to detect a moved puck
    api_key: Optional[str] = None               # secret the device sends with every upload
    created_at: datetime = Field(default_factory=now_utc)


# ---------------------------------------------------------------- readings
class Reading(SQLModel, table=True):
    """One minute of summarized data. The puck computes these features itself,
    so a minute is about 100 bytes instead of 80,000 raw samples."""
    __tablename__ = "readings"
    id: Optional[int] = Field(default=None, primary_key=True)
    device_id: str = Field(foreign_key="devices.id", index=True)
    machine_id: int = Field(foreign_key="machines.id", index=True)
    ts: datetime = Field(index=True)            # start of the minute, UTC
    power_w: Optional[float] = None             # None = plug unreachable (never 0)
    energy_wh: Optional[float] = None           # plug's energy counter, to fill Wi-Fi gaps
    voltage_v: Optional[float] = None
    vib_rms_g: Optional[float] = None
    vib_peak_g: Optional[float] = None
    vib_freq_hz: Optional[float] = None         # strongest vibration frequency
    sound_db: Optional[float] = None
    sound_freq_hz: Optional[float] = None       # strongest sound frequency
    temp_c: Optional[float] = None
    tilt_deg: Optional[float] = None
    buffered: bool = False                      # True if stored during a Wi-Fi outage, sent later


# ---------------------------------------------------------------- cycles
class CycleBase(SQLModel):
    machine_id: int = Field(foreign_key="machines.id", index=True)
    start_ts: datetime = Field(index=True)
    end_ts: datetime
    mode: Optional[int] = None                  # from k-means (e.g. espresso: shot vs steam)
    run_min: float
    off_min: Optional[float] = None
    avg_power_w: Optional[float] = None
    vib_rms_g: Optional[float] = None
    sound_db: Optional[float] = None
    temp_start_c: Optional[float] = None
    temp_drop_c: Optional[float] = None
    skip_reason: Optional[str] = None           # shock, power_outage, wifi_outage, puck_moved...
    max_abs_z: Optional[float] = None           # biggest z-score across features
    iforest_score: Optional[float] = None
    unusual: bool = False
    in_learning: bool = False


class Cycle(CycleBase, table=True):
    __tablename__ = "cycles"
    id: Optional[int] = Field(default=None, primary_key=True)


# ---------------------------------------------------------------- alerts
class Alert(SQLModel, table=True):
    __tablename__ = "alerts"
    id: Optional[int] = Field(default=None, primary_key=True)
    machine_id: Optional[int] = Field(default=None, foreign_key="machines.id", index=True)
    device_id: Optional[str] = Field(default=None, foreign_key="devices.id")
    created_at: datetime = Field(default_factory=now_utc, index=True)
    kind: str                                   # fault, notice, food_safety
    code: str                                   # dirty_coils, short_cycling, power_outage, puck_moved...
    severity: str = "info"                      # info, warning, urgent
    message: str                                # plain English, shown to the owner
    first_cycle_id: Optional[int] = Field(default=None, foreign_key="cycles.id")
    status: str = Field(default="open", index=True)   # open, acknowledged, resolved, false_alarm
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None


# ---------------------------------------------------------------- repair labels
class RepairLabel(SQLModel, table=True):
    """What was really wrong. Compare against alerts to measure accuracy, and use
    as training labels later."""
    __tablename__ = "repair_labels"
    id: Optional[int] = Field(default=None, primary_key=True)
    machine_id: int = Field(foreign_key="machines.id", index=True)
    alert_id: Optional[int] = Field(default=None, foreign_key="alerts.id")
    repair_date: datetime
    cause: str                                  # dirty_coils, bad_fan_motor, door_seal, none_found...
    action: Optional[str] = None                # "cleaned coils", "replaced start relay"
    cost_usd: Optional[float] = None
    downtime_hours: Optional[float] = None
    alert_was_correct: Optional[bool] = None    # did the alert's diagnosis match?
    found_by: Optional[str] = None              # owner, technician
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=now_utc)
