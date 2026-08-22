# FleetSpend Copilot (prototype)

Overview
--------
FleetSpend Copilot is a prototype AI-assisted telecom cost-anomaly detection tool. It ingests heterogeneous multi-carrier invoice rows, extracts structured line items, cross-references a device/SIM/employee registry (source of truth), applies rule-based anomaly detection, estimates monthly savings, and exposes an API and dashboard.

Architecture
------------
- data/: synthetic invoice and registry generators
- extraction/: Pydantic schema, prompt-baseline extractor, lightweight RAG fallback, validation loop
- anomalies/: rule implementations and savings heuristics
- guardrails/: PII redaction and a hash-chained audit log
- api/: FastAPI wiring (with a process_invoice_rows function usable without the server)
- app/: Streamlit dashboard (fallback prints if streamlit not installed)

Scope decisions
---------------
- Fine-tuning/QLoRA: intentionally scoped out for this prototype. A fine-tuning arm would reuse a QLoRA/PEFT/TRL approach validated in prior benchmarks; omitted here for time and environment constraints.
- RAG/embeddings: the repository includes a lightweight pure-Python RAG fallback to allow local tests without heavy dependencies (sentence-transformers/faiss). When those libraries are available, the RAG pipeline can be replaced with a vector index.

How to run
----------
- Generate synthetic data: `make data` (requires Faker for richer data, but the generator falls back to a minimal generator otherwise)
- Run tests: `make test` or `pytest -q`
- Start API (if FastAPI & Uvicorn installed): `make api` (or run `uvicorn api.main:app --reload`)
- Start dashboard (if Streamlit installed): `make app` or `streamlit run app/dashboard.py`

Anomaly rules (implemented)
----------------------------
1. Post-decommission billing — flags devices/SIMs billed after registry decommission dates.
2. Duplicate billing — flags duplicate billing for same device/SIM and period (including multi-carrier duplicates).
3. Roaming spend outlier — compares current roaming to trailing 3-month self-average and peer average.
4. Plan-vs-usage mismatch — downsize (underutilization) and upsize (overage) opportunities based on consecutive-month patterns.

Guardrails
----------
- Validation: each extracted line item must pass Pydantic validation; on failure the system attempts a single coercive correction and a retry. Invalid rows are logged to the audit trail and skipped.
- PII redaction: employee_name and employee_id are tokenized/redacted before external outputs unless the caller sets `internal_audit=True`.
- Audit log: every extraction result and anomaly decision is appended to a hash-chained in-memory audit log to enable tamper-evidence.

Tests
-----
Basic unit tests are provided under tests/ covering extraction, anomaly rules, and guardrails.

Note
----
All data is synthetic. Do not use real company, employee, or invoice data in this prototype.
