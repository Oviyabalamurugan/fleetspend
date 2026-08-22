from anomalies.rules import post_decommission_billing, duplicate_billing, roaming_spend_outlier, plan_vs_usage_mismatch


def make_registry_entry(device_id, sim_id, emp_id, status='active', decommissioned_on=None, usage_history=None, plan_allowance_mb=1024):
    return {
        'device_id': device_id,
        'sim_id': sim_id,
        'employee_id': emp_id,
        'employee_name': f'Emp {emp_id}',
        'status': status,
        'decommissioned_on': decommissioned_on,
        'usage_history': usage_history or [],
        'plan_allowance_mb': plan_allowance_mb,
    }


def test_post_decommission():
    registry = [make_registry_entry('dev-1','sim-1','emp-1', status='decommissioned', decommissioned_on='2026-06-01')]
    invoice_items = [{'device_id':'dev-1','sim_id':'sim-1','billing_period_start':'2026-07-01','billing_period_end':'2026-07-31','amount_charged':50,'carrier':'X','employee_id':'emp-1'}]
    res = post_decommission_billing(invoice_items, registry)
    assert len(res) == 1


def test_duplicate_billing():
    items = [
        {'device_id':'dev-2','sim_id':'sim-2','billing_period_start':'2026-07-01','billing_period_end':'2026-07-31','amount_charged':30,'carrier':'A','employee_id':'emp-2'},
        {'device_id':'dev-2','sim_id':'sim-2','billing_period_start':'2026-07-01','billing_period_end':'2026-07-31','amount_charged':25,'carrier':'B','employee_id':'emp-2'},
    ]
    res = duplicate_billing(items)
    assert len(res) == 1


def test_plan_vs_usage_mismatch():
    # two months under threshold
    usage_history = [{'data_used_mb': 10, 'overage_charges': 0}, {'data_used_mb': 5, 'overage_charges': 0}]
    registry = [make_registry_entry('dev-3','sim-3','emp-3', usage_history=usage_history, plan_allowance_mb=10240)]
    res = plan_vs_usage_mismatch(registry, underutil_threshold=0.10, consecutive_months=2)
    assert any(r['rule'].startswith('plan_underutil') for r in res)
