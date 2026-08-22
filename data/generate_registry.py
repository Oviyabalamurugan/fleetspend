"""Generate a synthetic device/SIM/employee registry (source of truth).
Includes statuses and historical usage to exercise anomaly rules.
"""
import os
import json
import random
from datetime import date, timedelta

OUT_DIR = os.path.join(os.path.dirname(__file__), "synthetic")


def generate_registry(devices=300):
    os.makedirs(OUT_DIR, exist_ok=True)
    today = date.today()
    registry = []

    # reserve indices for intentional anomalies
    anomalies_per_kind = 5
    idx = 0

    # 1) Post-decommission devices
    for j in range(anomalies_per_kind):
        device_id = f"dev-{1000 + idx}"
        sim_id = f"sim-{2000 + idx}"
        employee_id = f"emp-{3000 + (idx % 200)}"
        employee_name = f"Employee {(idx % 200)}"
        decommissioned_on = (today - timedelta(days=60 + j)).isoformat()
        usage_history = []
        for m in range(6):
            usage_history.append({
                "month_start": (today - timedelta(days=30*(m+1))).isoformat(),
                "data_used_mb": random.randint(0, 2000),
                "roaming_charge": round(random.choice([0,0,5,10]),2),
                "overage_charges": 0,
            })
        registry.append({
            "device_id": device_id,
            "sim_id": sim_id,
            "employee_id": employee_id,
            "employee_name": employee_name,
            "status": "decommissioned",
            "decommissioned_on": decommissioned_on,
            "plan_allowance_mb": 10240,
            "usage_history": usage_history[::-1],
        })
        idx += 1

    # 2) Duplicate billing devices (just active in registry)
    for j in range(anomalies_per_kind):
        device_id = f"dev-{1000 + idx}"
        sim_id = f"sim-{2000 + idx}"
        employee_id = f"emp-{3000 + (idx % 200)}"
        employee_name = f"Employee {(idx % 200)}"
        usage_history = []
        for m in range(6):
            usage_history.append({
                "month_start": (today - timedelta(days=30*(m+1))).isoformat(),
                "data_used_mb": random.randint(100, 5000),
                "roaming_charge": 0,
                "overage_charges": 0,
            })
        registry.append({
            "device_id": device_id,
            "sim_id": sim_id,
            "employee_id": employee_id,
            "employee_name": employee_name,
            "status": "active",
            "decommissioned_on": None,
            "plan_allowance_mb": 5120,
            "usage_history": usage_history[::-1],
        })
        idx += 1

    # 3) Roaming outliers (set trailing avg low then high roaming recent)
    for j in range(anomalies_per_kind):
        device_id = f"dev-{1000 + idx}"
        sim_id = f"sim-{2000 + idx}"
        employee_id = f"emp-{3000 + (idx % 200)}"
        employee_name = f"Employee {(idx % 200)}"
        usage_history = []
        # older months low roaming
        for m in range(4):
            usage_history.append({
                "month_start": (today - timedelta(days=30*(m+1))).isoformat(),
                "data_used_mb": random.randint(500, 2000),
                "roaming_charge": 0,
                "overage_charges": 0,
            })
        # recent months high roaming
        for m in range(2):
            usage_history.append({
                "month_start": (today - timedelta(days=30*(4+m+1))).isoformat(),
                "data_used_mb": random.randint(500, 2000),
                "roaming_charge": 120.0 + j*10,
                "overage_charges": 0,
            })
        registry.append({
            "device_id": device_id,
            "sim_id": sim_id,
            "employee_id": employee_id,
            "employee_name": employee_name,
            "status": "active",
            "decommissioned_on": None,
            "plan_allowance_mb": 10240,
            "usage_history": usage_history[::-1],
        })
        idx += 1

    # 4) Plan underutilization (very low usage)
    for j in range(anomalies_per_kind):
        device_id = f"dev-{1000 + idx}"
        sim_id = f"sim-{2000 + idx}"
        employee_id = f"emp-{3000 + (idx % 200)}"
        employee_name = f"Employee {(idx % 200)}"
        usage_history = []
        for m in range(6):
            usage_history.append({
                "month_start": (today - timedelta(days=30*(m+1))).isoformat(),
                "data_used_mb": 50,  # very low
                "roaming_charge": 0,
                "overage_charges": 0,
            })
        registry.append({
            "device_id": device_id,
            "sim_id": sim_id,
            "employee_id": employee_id,
            "employee_name": employee_name,
            "status": "active",
            "decommissioned_on": None,
            "plan_allowance_mb": 51200,
            "usage_history": usage_history[::-1],
        })
        idx += 1

    # 5) Plan overage (recent months with overage charges)
    for j in range(anomalies_per_kind):
        device_id = f"dev-{1000 + idx}"
        sim_id = f"sim-{2000 + idx}"
        employee_id = f"emp-{3000 + (idx % 200)}"
        employee_name = f"Employee {(idx % 200)}"
        usage_history = []
        for m in range(4):
            usage_history.append({
                "month_start": (today - timedelta(days=30*(m+1))).isoformat(),
                "data_used_mb": random.randint(8000, 12000),
                "roaming_charge": 0,
                "overage_charges": 20.0,
            })
        for m in range(2):
            usage_history.append({
                "month_start": (today - timedelta(days=30*(4+m+1))).isoformat(),
                "data_used_mb": random.randint(8000, 12000),
                "roaming_charge": 0,
                "overage_charges": 30.0,
            })
        registry.append({
            "device_id": device_id,
            "sim_id": sim_id,
            "employee_id": employee_id,
            "employee_name": employee_name,
            "status": "active",
            "decommissioned_on": None,
            "plan_allowance_mb": 10240,
            "usage_history": usage_history[::-1],
        })
        idx += 1

    # fill up remaining devices randomly
    while idx < devices:
        device_id = f"dev-{1000 + idx}"
        sim_id = f"sim-{2000 + idx}"
        employee_id = f"emp-{3000 + (idx % 200)}"
        employee_name = f"Employee {(idx % 200)}"
        status = "active"
        decommissioned_on = None
        usage_history = []
        for m in range(6):
            usage_history.append({
                "month_start": (today - timedelta(days=30*(m+1))).isoformat(),
                "data_used_mb": random.randint(0, 20000),
                "roaming_charge": round(random.choice([0,0,0,5,10,50,120]),2),
                "overage_charges": round(random.choice([0,0,0,0,5,15,40]),2),
            })
        registry.append({
            "device_id": device_id,
            "sim_id": sim_id,
            "employee_id": employee_id,
            "employee_name": employee_name,
            "status": status,
            "decommissioned_on": decommissioned_on,
            "plan_allowance_mb": random.choice([1024, 5120, 10240, 51200]),
            "usage_history": usage_history[::-1],
        })
        idx += 1

    out_path = os.path.join(OUT_DIR, "registry.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2)
    print("Wrote", out_path)


if __name__ == '__main__':
    generate_registry()
