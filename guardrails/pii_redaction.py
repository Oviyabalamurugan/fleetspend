"""PII redaction utilities. Redact employee-identifying fields unless internal flag is set.
Tokenization uses a stable hash so internal references can map without leaking identities.
"""
import hashlib
from typing import Dict, Any


def _tokenize(value: str) -> str:
    h = hashlib.sha256(value.encode('utf-8')).hexdigest()
    return f"[REDACTED:{h[:8]}]"


def redact_record(record: Dict[str, Any], internal: bool = False) -> Dict[str, Any]:
    out = dict(record)
    if internal:
        return out
    for k in ['employee_name', 'employee_id']:
        if k in out and out[k] is not None:
            out[k] = _tokenize(str(out[k]))
    return out
