#!/usr/bin/env python
"""Quick test with mocked Anthropic calls for demo."""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Mock the Anthropic call BEFORE importing api.main
from extraction import prompt_baseline

def mock_call_anthropic(prompt: str, model: str = None, system: str = None, max_tokens: int = None):
    """Return mock extraction result."""
    text = json.dumps({
        'carrier': 'TelAlpha',
        'invoice_id': 'INV-001',
        'billing_period_start': '2026-07-01',
        'billing_period_end': '2026-07-31',
        'device_id': 'dev-1000',
        'sim_id': 'sim-2000',
        'employee_name': 'John Doe',
        'amount_charged': 50.0,
        'roaming_charge': 5.0,
    })
    return {'text': text, 'tokens_in': 100, 'tokens_out': 50}

# Monkey-patch before processing
prompt_baseline._call_anthropic = mock_call_anthropic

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

print("\n=== ROW EXTRACTIONS (first 5) ===\n")
for i, r in enumerate(result.get('row_extractions', [])[:5], 1):
    print(f"{i}. {r.get('device_id')} | Method: {r.get('extraction_path')} | Valid: {r.get('valid')}")

print("\nDone!")
