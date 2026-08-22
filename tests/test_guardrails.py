from guardrails.pii_redaction import redact_record
from guardrails.audit_log import AuditLog


def test_redact_default():
    rec = {'employee_id':'emp-1','employee_name':'Alice','device_id':'dev-1'}
    out = redact_record(rec, internal=False)
    assert out['employee_id'].startswith('[REDACTED:')
    assert out['employee_name'].startswith('[REDACTED:')


def test_audit_chain():
    al = AuditLog()
    e1 = al.append('extraction', {'foo': 'bar'})
    e2 = al.append('anomaly', {'a': 1})
    assert al.verify() is True
    # tamper and detect
    al.chain[0]['payload']['foo'] = 'tampered'
    assert al.verify() is False
