"""Anthropic-based extractor.

This module calls the Anthropic API to extract structured JSON matching the
InvoiceLineItem schema. It reads ANTHROPIC_API_KEY from the environment via python-dotenv.
The function returns a dict compatible with InvoiceLineItem fields and also includes
_audit metadata keys: _tokens_in, _tokens_out, _estimated_cost.

Note: Tests should mock the Anthropic client to avoid network calls and charges.
"""
import os
import json
import time
import re
from datetime import datetime
from typing import Any, Dict

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY')
ANTHROPIC_MODEL = os.getenv('ANTHROPIC_MODEL', 'claude-haiku-4-5-20251001')

# Retry/backoff config
MAX_RETRIES = 3
BASE_BACKOFF = 0.5

# Currency/exchange/cap defaults
EXCHANGE_RATE_USD_TO_AUD = float(os.getenv('EXCHANGE_RATE_USD_TO_AUD', '1.5'))
MAX_EXTRACTION_COST_AUD = float(os.getenv('MAX_EXTRACTION_COST_AUD', '2.0'))

# Pricing per token (USD) for Claude Haiku 4.5.
# NOTE: Re-check against Anthropic's current pricing page if the model changes.
INPUT_PRICE_PER_TOKEN_USD = float(os.getenv('INPUT_PRICE_PER_TOKEN_USD', '0.000001'))   # $1 per million input tokens
OUTPUT_PRICE_PER_TOKEN_USD = float(os.getenv('OUTPUT_PRICE_PER_TOKEN_USD', '0.000005'))  # $5 per million output tokens
# Max output tokens to request from LLM (upper bound used in cost calc)
MAX_OUTPUT_TOKENS = int(os.getenv('MAX_OUTPUT_TOKENS', '800'))


def _estimate_cost(tokens_in: int, tokens_out: int) -> float:
    """Estimate cost in USD for given token counts using per-token pricing."""
    return round(tokens_in * INPUT_PRICE_PER_TOKEN_USD + tokens_out * OUTPUT_PRICE_PER_TOKEN_USD, 8)


def _count_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text.split()))


def count_tokens_for_prompt(prompt: str, system: str = None, model: str = None) -> int:
    """Use Anthropic client count_tokens if available to get accurate input token count.
    Tests should mock this function to avoid real API calls.
    """
    if model is None:
        model = ANTHROPIC_MODEL
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

        methods = []
        if hasattr(client, 'messages') and hasattr(client.messages, 'count_tokens'):
            methods.append(lambda: client.messages.count_tokens(model=model, system=system or '', messages=[{'role': 'user', 'content': prompt}]))
            methods.append(lambda: client.messages.count_tokens(model=model, messages=[{'role': 'user', 'content': prompt}]))
            methods.append(lambda: client.messages.count_tokens(model=model, prompt=prompt))

        if hasattr(client, 'count_tokens'):
            methods.append(lambda: client.count_tokens(model=model, messages=[{'role': 'user', 'content': prompt}]))

        for m in methods:
            try:
                out = m()
                if isinstance(out, dict):
                    if 'input_tokens' in out:
                        return int(out['input_tokens'])
                    if 'tokens' in out:
                        return int(out['tokens'])
                return int(out)
            except Exception:
                continue
    except Exception:
        pass
    return _count_tokens(prompt)


def estimate_cost_for_raw(raw: Any, schema_instructions: str = None) -> Dict[str, Any]:
    """Estimate tokens and USD cost for extracting this raw row using accurate input token counts.
    Returns dict: {tokens_in, tokens_out_cap, est_cost_usd, prompt}
    """
    base_instruction = (
        "Extract the following invoice line item and return JSON matching this schema:\n"
        "{\n  \"carrier\": str,\n  \"invoice_id\": str|null,\n  \"billing_period_start\": \"YYYY-MM-DD\",\n  \"billing_period_end\": \"YYYY-MM-DD\",\n  \"device_id\": str|null,\n  \"sim_id\": str|null,\n  \"employee_id\": str|null,\n  \"employee_name\": str|null,\n  \"plan_name\": str|null,\n  \"data_used_mb\": number|null,\n  \"plan_allowance_mb\": number|null,\n  \"amount_charged\": number,\n  \"roaming_charge\": number|null\n}\n"
        "Respond with ONLY valid JSON that conforms to the schema. Do not include explanatory text."
    )
    if schema_instructions:
        prompt = schema_instructions + "\n\nRow:\n" + json.dumps(raw)
    else:
        prompt = base_instruction + "\nRow:\n" + json.dumps(raw)

    system = "You are an extraction engine. Return only valid JSON matching the invoice schema."
    tokens_in = count_tokens_for_prompt(prompt, system=system, model=ANTHROPIC_MODEL)
    tokens_out_cap = MAX_OUTPUT_TOKENS
    est_cost = tokens_in * INPUT_PRICE_PER_TOKEN_USD + tokens_out_cap * OUTPUT_PRICE_PER_TOKEN_USD
    return {'tokens_in': tokens_in, 'tokens_out_cap': tokens_out_cap, 'est_cost_usd': round(est_cost, 8), 'prompt': prompt, 'system': system}


def local_fallback_extract(raw: Any, schema_instructions: str = None) -> Dict[str, Any]:
    """Deterministic local extractor used when cost cap would be exceeded or Anthropic unavailable."""
    # map common names to canonical fields
    out = {}
    if isinstance(raw, dict):
        mapping = {
            'carrier': ['carrier', 'provider'],
            'invoice_id': ['invoice_id', 'id', 'bill_ref', 'invoice_ref'],
            'billing_period_start': ['period_start', 'start'],
            'billing_period_end': ['period_end', 'end'],
            'device_id': ['device', 'device_id'],
            'sim_id': ['sim', 'sim_id'],
            'employee_id': ['employee', 'employee_id', 'emp_id'],
            'employee_name': ['employee_name', 'user', 'emp_name'],
            'data_used_mb': ['data_mb', 'usage_mb', 'mb_used'],
            'plan_allowance_mb': ['plan_mb', 'plan_allowance_mb', 'mb_plan'],
            'amount_charged': ['charge_usd', 'total', 'cost'],
            'roaming_charge': ['roam_usd', 'roaming', 'roaming_cost'],
        }
        for canon, names in mapping.items():
            for n in names:
                if n in raw:
                    out[canon] = raw[n]
                    break
        if 'device_id' not in out and 'device_sim' in raw:
            parts = raw['device_sim'].split('|')
            out['device_id'] = parts[0]
            out['sim_id'] = parts[1] if len(parts) > 1 else None
        if 'billing_period_start' not in out and 'period' in raw:
            pr = raw['period']
            m = re.match(r"(\d{4}-\d{2}-\d{2}).*?(\d{4}-\d{2}-\d{2})", pr)
            if m:
                out['billing_period_start'] = m.group(1)
                out['billing_period_end'] = m.group(2)
        out['invoice_row_raw'] = raw
        for k in ['data_used_mb', 'plan_allowance_mb', 'amount_charged', 'roaming_charge']:
            if k in out and isinstance(out[k], str):
                try:
                    out[k] = float(out[k])
                except Exception:
                    pass
        for k in ['billing_period_start', 'billing_period_end']:
            if k in out and isinstance(out[k], str):
                try:
                    out[k] = datetime.fromisoformat(out[k]).date()
                except Exception:
                    pass
        if 'carrier' not in out and 'provider' in raw:
            out['carrier'] = raw['provider']
        out['_estimated_cost'] = 0.0
        out['_tokens_in'] = 0
        out['_tokens_out'] = 0
        out['_extraction_path'] = 'local_fallback_error'
        return out
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(',')]
        out = {
            'device_id': parts[0] if len(parts) > 0 else None,
            'sim_id': parts[1] if len(parts) > 1 else None,
            'employee_name': parts[2] if len(parts) > 2 else None,
            'amount_charged': float(parts[3]) if len(parts) > 3 and parts[3].replace('.', '', 1).isdigit() else 0.0,
            'invoice_row_raw': raw,
            '_estimated_cost': 0.0,
            '_tokens_in': 0,
            '_tokens_out': 0,
            '_extraction_path': 'local_fallback_error',
        }
        return out
    return {'invoice_row_raw': raw, '_estimated_cost': 0.0, '_tokens_in': 0, '_tokens_out': 0, '_extraction_path': 'local_fallback_error'}


def _call_anthropic(prompt: str, model: str = ANTHROPIC_MODEL, system: str = None, max_tokens: int = None) -> Dict[str, Any]:
    """Call the Anthropic API with retries, returning the raw completion text and token counts."""
    try:
        import anthropic
    except Exception as e:
        raise RuntimeError("Anthropic SDK is required for real extraction. Install 'anthropic' or mock _call_anthropic in tests.")

    if not ANTHROPIC_API_KEY:
        raise RuntimeError('ANTHROPIC_API_KEY is not set in environment')

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    max_tokens = max_tokens or MAX_OUTPUT_TOKENS
    system_message = system or "You are an extraction engine. Return only valid JSON matching the invoice schema."

    attempt = 0
    last_exc = None
    while attempt < MAX_RETRIES:
        try:
            if hasattr(client, 'messages') and hasattr(client.messages, 'create'):
                resp = client.messages.create(
                    model=model,
                    system=system_message,
                    max_tokens=max_tokens,
                    messages=[{'role': 'user', 'content': prompt}],
                )
                if hasattr(resp, 'content'):
                    parts = []
                    for item in resp.content:
                        if hasattr(item, 'text'):
                            parts.append(item.text)
                        elif isinstance(item, dict):
                            parts.append(item.get('text', ''))
                    text = ''.join(parts).strip()
                else:
                    text = str(resp).strip()
            else:
                resp = client.completions.create(model=model, prompt=prompt, max_tokens_to_sample=max_tokens)
                if hasattr(resp, 'completion'):
                    text = resp.completion
                else:
                    text = resp.get('completion') or resp.get('text') or ''

            tokens_in = count_tokens_for_prompt(prompt, system=system_message, model=model)
            tokens_out = _count_tokens(text)
            return {'text': text, 'tokens_in': tokens_in, 'tokens_out': tokens_out}
        except Exception as e:
            last_exc = e
            attempt += 1
            time.sleep(BASE_BACKOFF * (2 ** (attempt - 1)))
    raise last_exc


def extract_from_row(raw: Any, schema_instructions: str = None) -> Dict[str, Any]:
    """Extract a structured record for a single raw invoice row using Anthropic."""
    base_instruction = (
        "Extract the following invoice line item and return JSON matching this schema:\n"
        "{\n  \"carrier\": str,\n  \"invoice_id\": str|null,\n  \"billing_period_start\": \"YYYY-MM-DD\",\n  \"billing_period_end\": \"YYYY-MM-DD\",\n  \"device_id\": str|null,\n  \"sim_id\": str|null,\n  \"employee_id\": str|null,\n  \"employee_name\": str|null,\n  \"plan_name\": str|null,\n  \"data_used_mb\": number|null,\n  \"plan_allowance_mb\": number|null,\n  \"amount_charged\": number,\n  \"roaming_charge\": number|null\n}\n"
        "Respond with ONLY valid JSON that conforms to the schema. Do not include explanatory text."
    )
    if schema_instructions:
        prompt = schema_instructions + "\n\nRow:\n" + json.dumps(raw)
    else:
        prompt = base_instruction + "\nRow:\n" + json.dumps(raw)

    try:
        resp = _call_anthropic(prompt)
        text = resp.get('text', '').strip()
        tokens_in = resp.get('tokens_in', 0)
        tokens_out = resp.get('tokens_out', 0)
        est_cost = _estimate_cost(tokens_in, tokens_out)

        try:
            parsed = json.loads(text)
        except Exception:
            m = re.search(r"\{.*\}", text, re.DOTALL)
            if m:
                try:
                    parsed = json.loads(m.group(0))
                except Exception:
                    parsed = {'invoice_row_raw': raw}
            else:
                parsed = {'invoice_row_raw': raw}

        parsed['_tokens_in'] = tokens_in
        parsed['_tokens_out'] = tokens_out
        parsed['_estimated_cost'] = est_cost
        parsed['_extraction_path'] = 'anthropic_llm'
        parsed['invoice_row_raw'] = raw
        return parsed
    except Exception as e:
        parsed = local_fallback_extract(raw, schema_instructions=schema_instructions)
        parsed['_extraction_path'] = 'local_fallback_error'
        parsed['_est_error'] = str(e)
        return parsed
