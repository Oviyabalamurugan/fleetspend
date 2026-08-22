"""Rule-based anomaly detection
Each rule returns a list of anomaly records:
{device_id, sim_id, employee_id, rule, evidence, estimated_saving}

The functions are designed to be given structured InvoiceLineItem-like dicts or
objects with attributes used below.
"""
from typing import List, Dict, Any
from datetime import date


def post_decommission_billing(invoice_items: List[Dict[str, Any]], registry: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    reg_map = {(r['device_id'], r['sim_id']): r for r in registry}
    anomalies = []
    for it in invoice_items:
        dev = it.get('device_id')
        sim = it.get('sim_id')
        key = (dev, sim)
        reg = reg_map.get(key)
        if reg and reg.get('status') == 'decommissioned' and reg.get('decommissioned_on'):
            dec_date = date.fromisoformat(reg['decommissioned_on'])
            bill_end = it.get('billing_period_end')
            if isinstance(bill_end, str):
                bill_end = date.fromisoformat(bill_end)
            if dec_date < bill_end:
                anomalies.append({
                    'device_id': dev,
                    'sim_id': sim,
                    'employee_id': reg.get('employee_id'),
                    'rule': 'post_decommission_billing',
                    'evidence': f"Decommissioned on {reg['decommissioned_on']} but billed for period ending {bill_end}",
                    'estimated_saving': float(it.get('amount_charged', 0.0)),
                })
    return anomalies


def duplicate_billing(invoice_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # find same device/sim billed more than once in same period or by different carriers
    seen = {}
    anomalies = []
    for it in invoice_items:
        key = (it.get('device_id'), it.get('sim_id'), it.get('billing_period_start'), it.get('billing_period_end'))
        if key in seen:
            other = seen[key]
            anomalies.append({
                'device_id': it.get('device_id'),
                'sim_id': it.get('sim_id'),
                'employee_id': it.get('employee_id'),
                'rule': 'duplicate_billing',
                'evidence': f"Billed multiple times for same period: carriers {other.get('carrier')} and {it.get('carrier')}",
                'estimated_saving': float(min(other.get('amount_charged', 0.0), it.get('amount_charged', 0.0))),
            })
        else:
            seen[key] = it
    # cross-carrier duplicates (same device billed by different carriers same billing dates)
    # Already covered by above. Return
    return anomalies


def roaming_spend_outlier(invoice_items: List[Dict[str, Any]], registry: List[Dict[str, Any]], multiplier_self: float = 3.0, multiplier_peers: float = 2.0) -> List[Dict[str, Any]]:
    # Build employee->roaming history from registry if available, else use invoice_items
    emp_hist = {}
    for r in registry:
        emp_hist[r['employee_id']] = [h.get('roaming_charge', 0.0) for h in r.get('usage_history', [])]
    anomalies = []
    # compute peer averages
    peer_avgs = {}
    # Flatten all employees' averages
    all_avgs = []
    for emp, hist in emp_hist.items():
        if hist:
            avg = sum(hist[-3:]) / max(1, len(hist[-3:]))
            peer_avgs[emp] = avg
            all_avgs.append(avg)
    overall_peer_avg = (sum(all_avgs) / len(all_avgs)) if all_avgs else 0.0

    for it in invoice_items:
        emp = it.get('employee_id')
        current_roam = float(it.get('roaming_charge', 0.0) or 0.0)
        own_avg = peer_avgs.get(emp, 0.0)
        # check self-comparison
        if own_avg > 0 and current_roam > multiplier_self * own_avg:
            anomalies.append({
                'device_id': it.get('device_id'),
                'sim_id': it.get('sim_id'),
                'employee_id': emp,
                'rule': 'roaming_spend_outlier_self',
                'evidence': f"Current roaming {current_roam} > {multiplier_self}x own 3-month avg {own_avg}",
                'estimated_saving': current_roam - own_avg,
            })
        # peer comparison
        if overall_peer_avg > 0 and current_roam > multiplier_peers * overall_peer_avg:
            anomalies.append({
                'device_id': it.get('device_id'),
                'sim_id': it.get('sim_id'),
                'employee_id': emp,
                'rule': 'roaming_spend_outlier_peers',
                'evidence': f"Current roaming {current_roam} > {multiplier_peers}x peer avg {overall_peer_avg}",
                'estimated_saving': current_roam - overall_peer_avg,
            })
    return anomalies


def plan_vs_usage_mismatch(registry: List[Dict[str, Any]], underutil_threshold: float = 0.10, consecutive_months: int = 2) -> List[Dict[str, Any]]:
    anomalies = []
    for r in registry:
        hist = r.get('usage_history', [])
        if len(hist) < consecutive_months:
            continue
        # check underutilization: last N months used < threshold * allowance
        allowance = r.get('plan_allowance_mb', 0) or 0
        if allowance <= 0:
            continue
        under_count = 0
        overage_count = 0
        for h in hist[-consecutive_months:]:
            used = h.get('data_used_mb', 0)
            overage = h.get('overage_charges', 0)
            if used < underutil_threshold * allowance:
                under_count += 1
            if overage and overage > 0:
                overage_count += 1
        if under_count >= consecutive_months:
            # downsize opportunity: estimated saving is fraction of plan cost - prototype uses heuristic
            est = allowance * 0.01  # $/MB heuristic placeholder
            anomalies.append({
                'device_id': r.get('device_id'),
                'sim_id': r.get('sim_id'),
                'employee_id': r.get('employee_id'),
                'rule': 'plan_underutilization_downsize',
                'evidence': f"Last {consecutive_months} months used < {underutil_threshold*100}% of allowance",
                'estimated_saving': round(est, 2),
            })
        if overage_count >= consecutive_months:
            # upsize opportunity: estimated saving is recent overage sum
            recent_overage = sum(h.get('overage_charges', 0) for h in hist[-consecutive_months:])
            anomalies.append({
                'device_id': r.get('device_id'),
                'sim_id': r.get('sim_id'),
                'employee_id': r.get('employee_id'),
                'rule': 'plan_overage_upsize',
                'evidence': f"Overage charges for last {consecutive_months} months: {recent_overage}",
                'estimated_saving': round(recent_overage, 2),
            })
    return anomalies
