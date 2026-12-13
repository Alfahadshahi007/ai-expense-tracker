import pytest
from pydantic import ValidationError

from db import ExpenseDatabase
from llm_service import ExpenseItem, ExtractedExpenseBatch


def test_sql_crud_and_monthly_rollup(tmp_path):
    db_file = tmp_path / "test_expenses.db"
    db = ExpenseDatabase(sqlite_path=str(db_file))

    inserted = db.add_expenses([
        {"date": "2026-12-01", "category": "Food & Dining", "amount": 250.0, "description": "Lunch", "source": "manual"},
        {"date": "2026-12-05", "category": "Food & Dining", "amount": 150.0, "description": "Coffee", "source": "ai"},
        {"date": "2026-12-08", "category": "Transport", "amount": 600.0, "description": "Metro pass", "source": "manual"},
        {"date": "2026-11-20", "category": "Shopping", "amount": 2000.0, "description": "Jacket", "source": "manual"},
    ])
    assert inserted == 4

    dec_rows = db.fetch_expenses(month_prefix="2026-12")
    assert len(dec_rows) == 3

    filtered = db.fetch_expenses(month_prefix="2026-12", categories=["Food & Dining"], search_text="coffee")
    assert len(filtered) == 1
    assert filtered[0]["amount"] == 150.0

    summary = db.get_monthly_summary("2026-12", monthly_budget=5000.0)
    assert summary["total_spent"] == 1000.0
    assert summary["remaining_budget"] == 4000.0
    assert summary["category_totals"]["Food & Dining"] == 400.0
    assert summary["category_totals"]["Transport"] == 600.0


def test_pydantic_expense_validation():
    batch = ExtractedExpenseBatch.model_validate({
        "expenses": [
            {"date": "2026-12-13", "category": "Groceries", "amount": 890.5, "description": "Supermarket run"}
        ]
    })
    assert len(batch.expenses) == 1
    assert batch.expenses[0].amount == 890.5

    with pytest.raises(ValidationError):
        ExpenseItem(date="2026-12-13", category="Groceries", amount=-50, description="Invalid negative")

    with pytest.raises(ValidationError):
        ExpenseItem(date="not-a-date", category="Groceries", amount=50, description="Bad date")