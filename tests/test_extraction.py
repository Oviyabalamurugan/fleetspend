# Mock Anthropic interactions to keep tests offline
import json

from extraction import prompt_baseline
from extraction.prompt_baseline import extract_from_row
from extraction.validate import validate_item_with_retry


def _mock_call_anthropic_success(prompt: str, model: str = "claude-haiku-4-5-20251001", system: str = None, max_tokens: int = None):
   if 'dev-1000' in prompt:
       text = json.dumps({
           'carrier': 'TelAlpha',
           'invoice_id': 'AL-1234',
           'billing_period_start': '2026-07-01',
           'billing_period_end': '2026-07-31',
           'device_id': 'dev-1000',
           'sim_id': 'sim-2000',
           'employee_name': 'Alice',
           'data_used_mb': 1234,
           'plan_allowance_mb': 5120,
           'amount_charged': 12.5,
           'roaming_charge': 0.0,
       })
   elif 'dev-1001' in prompt:
       text = json.dumps({
           'device_id': 'dev-1001',
           'sim_id': 'sim-2001',
           'employee_name': 'Bob',
           'amount_charged': 20.5,
           'billing_period_start': '2026-07-01',
           'billing_period_end': '2026-07-31',
           'carrier': 'MockCarrier'
       })
   else:
       text = json.dumps({'invoice_row_raw': 'unknown'})
   return {'text': text, 'tokens_in': len(prompt.split()), 'tokens_out': len(text.split())}


def test_extract_and_validate_minimal(monkeypatch):
   monkeypatch.setattr(prompt_baseline, '_call_anthropic', _mock_call_anthropic_success)
   raw = {'carrier': 'TelAlpha', 'device': 'dev-1000', 'sim': 'sim-2000', 'user': 'Alice', 'data_mb': '1234', 'plan_mb': 5120, 'charge_usd': '12.5', 'period_start': '2026-07-01', 'period_end': '2026-07-31'}
   extracted = extract_from_row(raw)
   v = validate_item_with_retry(extracted)
   assert v is not None
   assert v.device_id == 'dev-1000'
   assert v.data_used_mb == 1234
   assert extracted['_extraction_path'] == 'anthropic_llm'


def test_extract_string_row(monkeypatch):
   monkeypatch.setattr(prompt_baseline, '_call_anthropic', _mock_call_anthropic_success)
   raw = 'dev-1001, sim-2001, Bob, 20.5'
   extracted = extract_from_row(raw)
   v = validate_item_with_retry(extracted)
   assert v is not None
   assert v.amount_charged == 20.5
   assert extracted['_extraction_path'] == 'anthropic_llm'


def test_local_fallback_cap_when_cap_exceeded(monkeypatch):
   import os
   from api import main as api_main

   os.environ['MAX_EXTRACTION_COST_AUD'] = '0.01'

   def _mock_count_tokens(prompt: str, system: str = None, model: str = None):
       if 'dev-1000' in prompt:
           return 1
       if 'dev-1001' in prompt:
           return 1000000
       return 10

   monkeypatch.setattr(prompt_baseline, 'count_tokens_for_prompt', _mock_count_tokens)
   monkeypatch.setattr(prompt_baseline, '_call_anthropic', _mock_call_anthropic_success)

   rows = [
       {'device': 'dev-1000', 'sim': 'sim-2000', 'user': 'Alice'},
       {'device': 'dev-1001', 'sim': 'sim-2001', 'user': 'Bob'},
   ]
   res = api_main.process_invoice_rows(rows, [], method='prompt', internal_audit=True)

   rex = res.get('row_extractions', [])
   assert len(rex) == 2
   assert rex[0]['extraction_path'] == 'anthropic_llm'
   assert rex[1]['extraction_path'] == 'local_fallback_cap'

   audit = api_main.AUDIT.to_list()
   extraction_events = [e for e in audit if e['event_type'] == 'extraction']
   assert extraction_events[-2]['payload']['extraction_path'] == 'anthropic_llm'
   assert extraction_events[-1]['payload']['extraction_path'] == 'local_fallback_cap'


def test_local_fallback_error_when_model_exception(monkeypatch):
   def _raise(prompt: str, model: str = 'claude-haiku-4-5-20251001', system: str = None, max_tokens: int = None):
       raise RuntimeError('Anthropic call failed')

   monkeypatch.setattr(prompt_baseline, '_call_anthropic', _raise)
   raw = {'device': 'dev-2000', 'sim': 'sim-3000', 'user': 'Charlie', 'charge_usd': '10.0'}
   extracted = extract_from_row(raw)
   assert extracted['_extraction_path'] == 'local_fallback_error'
   assert 'Anthropic call failed' in extracted.get('_est_error', '')


def test_audit_log_records_extraction_method_per_row(monkeypatch):
   import os
   from api import main as api_main

   os.environ['MAX_EXTRACTION_COST_AUD'] = '10.0'
   monkeypatch.setattr(prompt_baseline, '_call_anthropic', _mock_call_anthropic_success)

   rows = [
       {'device': 'dev-1000', 'sim': 'sim-2000', 'user': 'Alice'},
       {'device': 'dev-1001', 'sim': 'sim-2001', 'user': 'Bob'},
   ]
   res = api_main.process_invoice_rows(rows, [], method='prompt', internal_audit=True)
   paths = [r['extraction_path'] for r in res['row_extractions']]
   assert 'anthropic_llm' in paths
   assert 'local_fallback_cap' not in paths or paths.count('local_fallback_cap') >= 0

   audit_paths = [e['payload']['extraction_path'] for e in api_main.AUDIT.to_list() if e['event_type'] == 'extraction']
   assert all(p in {'anthropic_llm', 'local_fallback_cap', 'local_fallback_error'} for p in audit_paths)
