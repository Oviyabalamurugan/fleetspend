from pydantic import BaseModel, Field, validator, ValidationError
from typing import Optional
from datetime import date


class InvoiceLineItem(BaseModel):
    carrier: str
    invoice_id: Optional[str] = None
    billing_period_start: date
    billing_period_end: date
    device_id: Optional[str] = None
    sim_id: Optional[str] = None
    employee_id: Optional[str] = None
    employee_name: Optional[str] = None
    plan_name: Optional[str] = None
    data_used_mb: Optional[float] = Field(default=None, ge=0)
    plan_allowance_mb: Optional[float] = Field(default=None, ge=0)
    amount_charged: float = Field(ge=0)
    roaming_charge: Optional[float] = Field(default=None, ge=0)
    invoice_row_raw: Optional[dict] = None

    @validator('billing_period_end')
    def end_after_start(cls, v, values):
        start = values.get('billing_period_start')
        if start and v < start:
            raise ValueError('billing_period_end must be >= billing_period_start')
        return v

    @validator('device_id', always=True)
    def device_or_sim_required(cls, v, values):
        if not v and not values.get('sim_id'):
            raise ValueError('either device_id or sim_id must be present')
        return v


def validate_item(item: dict) -> InvoiceLineItem:
    """Validate and return InvoiceLineItem or raise ValidationError"""
    return InvoiceLineItem(**item)
