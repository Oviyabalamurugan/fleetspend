#!/usr/bin/env python
"""Quick test to verify invoice processing works without Streamlit."""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Load and process
from api.main import process_invoice_file

result = process_invoice_file('data/synthetic/invoices_2026-07-31.json', method='prompt', internal_audit=True)

print("\n=== PROCESSING RESULT ===\n")
print(f"Total anomalies found: {len(result.get('anomalies', []))}")
print(f"Estimated monthly savings: ${result.get('monthly_savings_estimate', 0):.2f}")
print(f"Extraction cost (AUD): ${result.get('extraction_cost_estimate_aud', 0):.6f}")
print(f"Extraction method: {result.get('extraction_method', 'unknown')}")

print("\n=== ANOMALIES ===\n")
for i, a in enumerate(result.get('anomalies', []), 1):
    print(f"{i}. Device: {a.get('device_id')} | Rule: {a.get('rule')} | Saving: ${a.get('estimated_saving', 0):.2f}")

print("\n=== ROW EXTRACTIONS (first 3) ===\n")
for i, r in enumerate(result.get('row_extractions', [])[:3], 1):
    print(f"{i}. {r.get('device_id')} | Method: {r.get('extraction_path')} | Valid: {r.get('valid')}")

print("\nDone!")
