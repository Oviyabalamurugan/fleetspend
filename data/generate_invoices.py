"""Synthetic invoice generator for multiple carrier formats.
This can use Faker if available; the script falls back to a deterministic simple generator so it can run without external deps.
Generated output goes to data/synthetic/ and is gitignored by README note.
"""
import os
import json
import random
from datetime import date, timedelta

try:
    from faker import Faker
    _HAS_FAKER = True
except Exception:
    _HAS_FAKER = False

CARRIERS = [
    {"name": "TelAlpha", "format": "alpha"},
    {"name": "MobileBeta", "format": "beta"},
    {"name": "GammaComms", "format": "gamma"},
]

OUT_DIR = os.path.join(os.path.dirname(__file__), "synthetic")


def make_row(carrier, device_id, sim_id, employee_id, employee_name, bill_start, bill_end):
    # Produce different column layouts per carrier
    base = {
        "device_id": device_id,
        "sim_id": sim_id,
        "employee_id": employee_id,
        "employee_name": employee_name,
        "billing_period_start": bill_start.isoformat(),
        "billing_period_end": bill_end.isoformat(),
        "data_used_mb": random.randint(0, 20000),
        "plan_allowance_mb": random.choice([1024, 5120, 10240, 51200]),
        "amount_charged": round(random.uniform(1, 200), 2),
        "roaming_charge": round(random.choice([0, 0, 0, 5, 10, 50, 120]), 2),
    }
    fmt = carrier["format"]
    if fmt == "alpha":
        return {
            "carrier": carrier["name"],
            "invoice_id": f"AL-{random.randint(1000,9999)}",
            "device": base["device_id"],
            "sim": base["sim_id"],
            "user": base["employee_name"],
            "data_mb": base["data_used_mb"],
            "plan_mb": base["plan_allowance_mb"],
            "charge_usd": base["amount_charged"],
            "roam_usd": base["roaming_charge"],
            "period_start": base["billing_period_start"],
            "period_end": base["billing_period_end"],
        }
    if fmt == "beta":
        return {
            "provider": carrier["name"],
            "bill_ref": f"B-{random.randint(20000,29999)}",
            "device_id": base["device_id"],
            "sim_id": base["sim_id"],
            "employee": base["employee_id"],
            "employee_name": base["employee_name"],
            "usage_mb": base["data_used_mb"],
            "plan_allowance_mb": base["plan_allowance_mb"],
            "total": base["amount_charged"],
            "roaming": base["roaming_charge"],
            "start": base["billing_period_start"],
            "end": base["billing_period_end"],
        }
    # gamma
    return {
        "carrier": carrier["name"],
        "id": f"G-{random.randint(3000,3999)}",
        "device_sim": f"{base['device_id']}|{base['sim_id']}",
        "emp_id": base["employee_id"],
        "emp_name": base["employee_name"],
        "mb_used": base["data_used_mb"],
        "mb_plan": base["plan_allowance_mb"],
        "cost": base["amount_charged"],
        "roaming_cost": base["roaming_charge"],
        "period": f"{base['billing_period_start']} to {base['billing_period_end']}",
    }


def generate(n=200, months_back=3):
    os.makedirs(OUT_DIR, exist_ok=True)
    fake = Faker() if _HAS_FAKER else None
    today = date.today()
    bill_end = today.replace(day=1) - timedelta(days=1)
    bill_start = (bill_end.replace(day=1))

    # try to load registry so we can craft invoices that match registry anomalies
    registry_path = os.path.join(os.path.dirname(__file__), 'synthetic', 'registry.json')
    registry = []
    try:
        with open(registry_path, 'r', encoding='utf-8') as f:
            registry = json.load(f)
    except Exception:
        registry = []

    rows = []

    # If registry available, create invoices that exercise anomalies
    if registry:
        # include at least one invoice row per registry entry for the first 30 items
        for r in registry[:min(len(registry), 50)]:
            carrier = random.choice(CARRIERS)
            device_id = r.get('device_id')
            sim_id = r.get('sim_id')
            employee_id = r.get('employee_id')
            employee_name = r.get('employee_name')
            # create a normal row
            row = make_row(carrier, device_id, sim_id, employee_id, employee_name, bill_start, bill_end)
            rows.append(row)
        # create duplicates for some entries (duplicate billing)
        for r in registry[5:10]:
            carrier1 = CARRIERS[0]
            carrier2 = CARRIERS[1]
            rows.append(make_row(carrier1, r['device_id'], r['sim_id'], r['employee_id'], r['employee_name'], bill_start, bill_end))
            rows.append(make_row(carrier2, r['device_id'], r['sim_id'], r['employee_id'], r['employee_name'], bill_start, bill_end))
        # create post-decommission invoices: for decommissioned registry entries, ensure invoice exists
        for r in registry:
            if r.get('status') == 'decommissioned':
                carrier = random.choice(CARRIERS)
                rows.append(make_row(carrier, r['device_id'], r['sim_id'], r['employee_id'], r['employee_name'], bill_start, bill_end))
    # fill to desired n
    i = 0
    while len(rows) < n:
        carrier = random.choice(CARRIERS)
        device_id = f"dev-{1000 + (i % 300)}"
        sim_id = f"sim-{2000 + (i % 300)}"
        employee_id = f"emp-{3000 + (i % 250)}"
        employee_name = fake.name() if fake else f"Employee {i%250}"
        row = make_row(carrier, device_id, sim_id, employee_id, employee_name, bill_start, bill_end)
        rows.append(row)
        i += 1

    out_path = os.path.join(OUT_DIR, f"invoices_{bill_end.isoformat()}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2)
    print("Wrote", out_path)


if __name__ == '__main__':
    generate()
