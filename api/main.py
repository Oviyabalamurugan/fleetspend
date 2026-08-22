"""FastAPI wiring for ingesting invoices, running extraction and anomaly detection.
This module exposes a process_invoice function so tests can call it even if FastAPI
isn't installed; when FastAPI is present a /ingest endpoint is created.
"""
from typing import List, Dict, Any, Optional
import json
import os

# local imports
from extraction.prompt_baseline import extract_from_row
from extraction.validate import validate_item_with_retry
from extraction.rag_pipeline import RAGPipeline
from anomalies.rules import post_decommission_billing, duplicate_billing, roaming_spend_outlier, plan_vs_usage_mismatch
from anomalies.savings import aggregate_monthly_savings
from guardrails.pii_redaction import redact_record
from guardrails.audit_log import AuditLog

AUDIT = AuditLog()


def process_invoice_rows(rows: List[Dict[str, Any]], registry: List[Dict[str, Any]], method: str = 'prompt', internal_audit: bool = False) -> Dict[str, Any]:
    """Process a list of raw invoice rows with chosen extraction method ('prompt' or 'rag').
    Returns structured anomalies and metadata including extraction method and cost.

    Enforces a configurable MAX_EXTRACTION_COST_AUD cap: if the estimated cumulative
    extraction cost would exceed the cap, subsequent rows are processed with a local
    deterministic fallback extractor to avoid further API spend.
    """
    validated = []
    total_extraction_cost_usd = 0.0

    # read cap and exchange rate from environment (defaults set in prompt_baseline)
    try:
        from extraction import prompt_baseline as pb
    except Exception:
        pb = None

    max_cost_aud = float(os.getenv('MAX_EXTRACTION_COST_AUD', '2.0'))
    ex_rate = float(os.getenv('EXCHANGE_RATE_USD_TO_AUD', '1.5'))

    if method == 'rag':
        # build and persist a collection for this batch
        rag = None
        try:
            rag = RAGPipeline()
            # index each row as a document
            docs = []
            for idx, r in enumerate(rows):
                docs.append({'id': str(idx), 'text': json.dumps(r), 'meta': {}})
            rag.create_collection('invoice_batch')
            rag.index_documents('invoice_batch', docs)
        except Exception:
            # if RAG setup fails, fallback to prompt
            rag = None
            method = 'prompt'

    row_extractions = []
    cumulative_cost_aud = 0.0

    for raw in rows:
        # estimate cost for this row before making any real API call
        use_llm = True
        est_cost_usd_basis = 0.0
        est_tokens = None
        if pb:
            try:
                est = pb.estimate_cost_for_raw(raw)
                est_cost_usd_basis = float(est.get('est_cost_usd', 0.0))
                est_tokens = (est.get('tokens_in'), est.get('tokens_out_cap'))
                # convert to AUD
                est_cost_aud = est_cost_usd_basis * ex_rate
                current_cost_aud = total_extraction_cost_usd * ex_rate
                if (current_cost_aud + est_cost_aud) > max_cost_aud:
                    use_llm = False
            except Exception:
                use_llm = True

        extraction_path = 'anthropic_llm' if use_llm else 'local_fallback_cap'

        if method == 'rag' and rag and use_llm:
            extracted = rag.extract_with_retrieval(raw, top_k=5, extractor=extract_from_row)
        elif method == 'prompt' and use_llm:
            extracted = extract_from_row(raw)
        else:
            # use local deterministic fallback to avoid API spend
            if pb:
                extracted = pb.local_fallback_extract(raw)
                extracted['_extraction_path'] = 'local_fallback_cap'
            else:
                # last resort: create a minimal mapping
                extracted = {'invoice_row_raw': raw, '_estimated_cost': 0.0, '_extraction_path': 'local_fallback_cap'}

        # attach extraction metadata to extracted dict, but do not overwrite if extractor already set these
        if '_extraction_path' not in extracted:
            extracted['_extraction_path'] = extraction_path
        if '_est_cost_usd_basis' not in extracted:
            extracted['_est_cost_usd_basis'] = est_cost_usd_basis

        actual_extraction_path = extracted.get('_extraction_path', extraction_path)

        # accumulate cost if present
        cost = float(extracted.get('_estimated_cost', 0.0) or 0.0)
        total_extraction_cost_usd += cost
        cumulative_cost_aud = total_extraction_cost_usd * ex_rate

        v = validate_item_with_retry(extracted)
        # audit the extraction along with cost/tokens
        try:
            tokens_in = extracted.get('_tokens_in')
            tokens_out = extracted.get('_tokens_out')
        except Exception:
            tokens_in = None
            tokens_out = None
        audit_entry = {'raw': raw, 'extracted': (extracted if v else None), 'valid': bool(v), 'extraction_cost_usd': cost, 'extraction_path': actual_extraction_path, 'est_cost_usd_basis': est_cost_usd_basis, 'tokens_in': tokens_in, 'tokens_out': tokens_out, 'cumulative_cost_aud': round(cumulative_cost_aud,6)}
        AUDIT.append('extraction', audit_entry)

        # record per-row metadata for response
        row_extractions.append({
            'device_id': extracted.get('device_id'),
            'sim_id': extracted.get('sim_id'),
            'extraction_path': actual_extraction_path,
            'est_cost_usd_basis': est_cost_usd_basis,
            'actual_cost_usd': cost,
            'tokens_in': tokens_in,
            'tokens_out': tokens_out,
            'valid': bool(v),
            'cumulative_cost_aud': round(cumulative_cost_aud,6),
        })

        if v:
            validated.append(v.dict())

    # run anomaly rules
    anomalies = []
    anomalies += post_decommission_billing(validated, registry)
    anomalies += duplicate_billing(validated)
    anomalies += roaming_spend_outlier(validated, registry)
    anomalies += plan_vs_usage_mismatch(registry)

    # audit each anomaly
    for a in anomalies:
        AUDIT.append('anomaly', a)

    total_savings = aggregate_monthly_savings(anomalies)
    # redact PII for external response
    redacted = [redact_record(a, internal=internal_audit) for a in anomalies]
    resp = {
        'anomalies': redacted,
        'monthly_savings_estimate': total_savings,
        'audit_length': len(AUDIT.to_list()),
        'extraction_method': method,
        'extraction_cost_estimate_usd': round(total_extraction_cost_usd, 6),
        'extraction_cost_estimate_aud': round(total_extraction_cost_usd * ex_rate, 6),
        'row_extractions': row_extractions,
        'max_extraction_cost_aud': max_cost_aud,
    }
    return resp


# process invoice file helper
def process_invoice_file(path: str, method: str = 'prompt', internal_audit: bool = False) -> Dict[str, Any]:
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with open(path, 'r', encoding='utf-8') as f:
        rows = json.load(f)
    # load registry
    try:
        with open('data/synthetic/registry.json', 'r', encoding='utf-8') as f:
            registry = json.load(f)
    except Exception:
        registry = []
    return process_invoice_rows(rows, registry, method=method, internal_audit=internal_audit)


# Try creating a FastAPI app if available
try:
    from fastapi import FastAPI, Body
    app = FastAPI(title='FleetSpend Copilot API')

    @app.post('/process')
    def process_endpoint(path: Optional[str] = None, invoice: Optional[List[Dict[str, Any]]] = Body(None), method: str = 'prompt', internal_audit: bool = False):
        # If invoice body provided, operate on it; else require path
        if invoice is not None:
            try:
                with open('data/synthetic/registry.json', 'r', encoding='utf-8') as f:
                    registry = json.load(f)
            except Exception:
                registry = []
            return process_invoice_rows(invoice, registry, method=method, internal_audit=internal_audit)
        if path:
            return process_invoice_file(path, method=method, internal_audit=internal_audit)
        return {'error': 'provide invoice body or path'}

    @app.get('/audit-log')
    def get_audit_log():
        return AUDIT.to_list()

except Exception:
    # FastAPI not available in the environment; expose process_invoice_rows and process_invoice_file for tests
    app = None
