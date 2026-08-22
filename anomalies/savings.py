"""Savings estimation helpers.
For the prototype use simple heuristics per rule. Real deployment would use plan rates,
carrier pricing tables, and amortized plan costs.
"""
from typing import Dict, Any


def estimate_saving_for_anomaly(anom: Dict[str, Any]) -> float:
    # If anomaly already has estimated_saving, return it.
    if anom.get('estimated_saving') is not None:
        return float(anom['estimated_saving'])
    # heuristics by rule
    rule = anom.get('rule', '')
    if 'decommission' in rule:
        return float(anom.get('amount_charged', 0.0))
    if 'duplicate' in rule:
        return float(anom.get('amount_charged', 0.0))
    if 'roaming' in rule:
        # default estimate is evidence-derived if present, else a placeholder
        return float(anom.get('estimated_saving', 0.0) or 0.0)
    if 'downsize' in rule:
        return float(anom.get('estimated_saving', 0.0) or 5.0)
    if 'upsize' in rule:
        return float(anom.get('estimated_saving', 0.0) or 5.0)
    return 0.0


def aggregate_monthly_savings(anomalies: list) -> float:
    return round(sum(estimate_saving_for_anomaly(a) for a in anomalies), 2)
