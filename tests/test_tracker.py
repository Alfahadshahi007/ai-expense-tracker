import pytest
from pydantic import ValidationError
from db import ExpenseRepository
from llm_service import ExpenseItem
from etl_pipeline import run_csv_etl
from telemetry import render_prometheus_metrics

def test_sqlite_crud_and_monthly_rollup(tmp_path):
    repo = ExpenseRepository(f"sqlite:///{tmp_path / 'test.db'}")
    repo.insert_expenses([
        {"expense_date": "2026-12-01", "category": "Food & Dining", "description": "Lunch", "amount": 250.0, "payment_method": "UPI"},
        {"expense_date": "2026-12-05", "category": "Transport", "description": "Metro", "amount": 100.0, "payment_method": "Card"},
    ])
    s = repo.get_monthly_summary("2026-12")
    assert s["total_spent"] == 350.0 and s["transaction_count"] == 2

def test_pydantic_schema_validation():
    with pytest.raises(ValidationError):
        ExpenseItem(expense_date="2026-12-01", category="Food & Dining", description="Bad", amount=-50.0)

def test_csv_etl_idempotency_and_metrics(tmp_path):
    repo = ExpenseRepository(f"sqlite:///{tmp_path / 'etl.db'}")
    csv_data = b"date,description,amount,category\n2026-12-10,Coffee,180.0,Food & Dining\nbad-date,Invalid,50.0,Other\n"
    r1 = run_csv_etl(csv_data, repo)
    assert r1["loaded"] == 1 and r1["rejected"] == 1
    r2 = run_csv_etl(csv_data, repo)
    assert r2["loaded"] == 0 and r2["duplicates_skipped"] == 1
    assert "expense_tracker_etl_rows_total" in render_prometheus_metrics()
