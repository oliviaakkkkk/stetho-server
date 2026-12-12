"""Sends fake fridge data to the server, so you can test it before the puck works.

Run the server first, then in a second PowerShell window:
    python send_test_data.py                      (your computer)
    python send_test_data.py https://YOUR-APP.up.railway.app   (Railway)
"""
import math
import random
import sys
import time

import requests

SERVER = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"
if not SERVER.startswith(("http://", "https://")):
    SERVER = "https://" + SERVER          # allow "my-app.up.railway.app" without https://

machine = requests.post(f"{SERVER}/machines", json={
    "name": "Test fridge", "site": "Home", "machine_type": "fridge", "profile": "fridge_v1",
}).json()
device = requests.post(f"{SERVER}/devices", json={
    "id": f"TEST-PUCK-{random.randint(1000, 9999)}", "kind": "puck", "machine_id": machine["id"],
}).json()
print(f"Machine {machine['id']} and device {device['id']} created")

# One hour of per-minute readings: compressor on for 20 minutes, off for 25
now = time.time()
readings = []
for i in range(60):
    on = (i % 45) < 20
    readings.append({
        "ts": now - (60 - i) * 60,
        "power_w": round(random.gauss(120, 3), 1) if on else round(random.gauss(2, 0.3), 1),
        "vib_rms_g": round(random.gauss(0.020, 0.001), 4) if on else round(random.gauss(0.002, 0.0005), 4),
        "sound_db": round(random.gauss(44, 1), 1) if on else round(random.gauss(30, 1), 1),
        "temp_c": round(3.5 + 0.5 * math.sin(i / 7), 2),
        "tilt_deg": round(random.gauss(0, 0.5), 2),
    })

r = requests.post(f"{SERVER}/readings", json={"device_id": device["id"], "readings": readings},
                  headers={"X-API-Key": device["api_key"]})
print("Upload:", r.status_code, r.json())
print(f"See it at {SERVER}/machines/{machine['id']}")
