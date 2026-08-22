"""Validation wrapper: Pydantic validation + one correction attempt on failure.
If an item fails validation, attempt to coerce obvious fields and retry once. If still
invalid, return None and log the error.
"""
from typing import Optional, Dict, Any
from .schema import InvoiceLineItem
from pydantic import ValidationError
import datetime
import traceback


def coerce_item(item: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(item)
    # coerce numeric strings
    for k in ['data_used_mb', 'plan_allowance_mb', 'amount_charged', 'roaming_charge']:
        if k in out and isinstance(out[k], str):
            try:
                out[k] = float(out[k])
            except Exception:
                pass
    # coerce dates
    for k in ['billing_period_start', 'billing_period_end']:
        if k in out and isinstance(out[k], str):
            try:
                out[k] = datetime.date.fromisoformat(out[k])
            except Exception:
                # try parsing YYYY/MM/DD
                try:
                    out[k] = datetime.date.fromisoformat(out[k].replace('/', '-'))
                except Exception:
                    pass
    return out


def validate_item_with_retry(item: Dict[str, Any]) -> Optional[InvoiceLineItem]:
    try:
        return InvoiceLineItem(**item)
    except ValidationError as e:
        # attempt a single correction
        try:
            coerced = coerce_item(item)
            return InvoiceLineItem(**coerced)
        except ValidationError:
            # log error to stderr and return None
            print("Validation failed for item. Error:\n", e)
            # print(traceback.format_exc())
            return None
