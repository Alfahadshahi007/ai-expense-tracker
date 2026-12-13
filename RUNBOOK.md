# Operational Runbook & Incident Postmortems

## 1. Alert Response Playbooks

### HighLLMErrorRate (`expense_tracker_llm_errors_total` spike)
- **Diagnosis:** Run `python ops/incident_triage.py "<error_log>"` to correlate Prometheus metrics with stack traces, and verify `GROQ_API_KEY` length (`56` chars).
- **Remediation:** Rotate key in AWS Secrets Manager / Kubernetes `expense-tracker-secrets` and run `kubectl rollout restart deployment/ai-expense-tracker`.

### SQLIteSchemaDrift (`OperationalError: no such column`)
- **Remediation:** Verify `db.py` `PRAGMA table_info(expenses)` auto-migration runs on startup and validate with `python -m pytest -v`.

## 2. Incident Postmortem: INC-2026-001 (SQLite Schema Drift)
- **Root Cause:** `CREATE TABLE IF NOT EXISTS` skipped schema updates on legacy SQLite volumes after adding `payment_method` and `row_hash`.
- **Resolution:** Implemented idempotent startup `PRAGMA table_info` inspection with automatic `ALTER TABLE` migrations in `db.py`, verified by `pytest`.
