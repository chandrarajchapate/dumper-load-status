"""Simulates dumper sensor telemetry (load-cell weight + camera/LiDAR fill
estimate). In production this thread would be replaced by an MQTT/AWS IoT
Core subscriber receiving readings from real dumpers — everything
downstream (AI classification, DB storage, alerting, API) stays the same."""

import random
import threading
import time

import database
from ai_model import classifier

RATED_CAPACITY_KG = 60000
DUMPER_IDS = ["DMP-101", "DMP-104", "DMP-108", "DMP-112", "DMP-117", "DMP-121"]


class DumperState:
    def __init__(self, dumper_id, speed):
        self.id = dumper_id
        self.phase = "loading"
        self.weight_kg = 0.0
        self.fill_percent = 0.0
        self.speed = speed
        self.connected = True
        self.last_status = None


def _step(d: DumperState):
    fill_step = 6.5 * d.speed

    if d.phase == "loading":
        d.fill_percent = min(112, d.fill_percent + fill_step * (0.6 + random.random() * 0.7))
        d.weight_kg = (d.fill_percent / 100) * RATED_CAPACITY_KG
        if d.fill_percent >= 85 + random.random() * 20:
            d.phase = "hauling"
    elif d.phase == "hauling":
        d.weight_kg += (random.random() - 0.5) * 200
        if random.random() < 0.05:
            d.phase = "dumping"
    elif d.phase == "dumping":
        d.fill_percent = max(0, d.fill_percent - fill_step * 1.8)
        d.weight_kg = (d.fill_percent / 100) * RATED_CAPACITY_KG
        if d.fill_percent <= 1:
            d.fill_percent = 0
            d.weight_kg = 0
            d.phase = "loading"


def run_simulator(stop_event: threading.Event, interval_seconds=2.0):
    """Runs forever in a background thread until stop_event is set."""
    states = {
        dumper_id: DumperState(dumper_id, speed=0.9 + (i % 3) * 0.18)
        for i, dumper_id in enumerate(DUMPER_IDS)
    }
    for dumper_id in DUMPER_IDS:
        database.upsert_dumper(dumper_id, RATED_CAPACITY_KG)

    while not stop_event.is_set():
        for d in states.values():
            # rare simulated connectivity drop / recovery, same as a real
            # fleet occasionally losing uplink to the cloud ingestion layer
            if d.connected and random.random() < 0.006:
                d.connected = False
                database.insert_alert(d.id, "warn", f"{d.id} lost cloud link — retrying uplink")
            elif not d.connected:
                if random.random() < 0.4:
                    d.connected = True
                    database.insert_alert(d.id, "info", f"{d.id} reconnected — telemetry resumed")
                else:
                    continue

            _step(d)
            status, confidence = classifier.classify(d.weight_kg, RATED_CAPACITY_KG, d.fill_percent)

            database.insert_reading(
                d.id, round(d.weight_kg, 1), round(d.fill_percent, 1), status, confidence, connected=1
            )

            if status != d.last_status:
                if status == "OVERLOADED":
                    database.insert_alert(
                        d.id, "critical", f"{d.id} OVERLOADED — {round(d.fill_percent)}% capacity"
                    )
                elif status == "OPTIMAL" and d.last_status == "UNDER_LOADED":
                    database.insert_alert(d.id, "success", f"{d.id} reached optimal load — ready to dispatch")
                d.last_status = status

        time.sleep(interval_seconds)


def start_background_simulator():
    stop_event = threading.Event()
    thread = threading.Thread(target=run_simulator, args=(stop_event,), daemon=True)
    thread.start()
    return thread, stop_event
