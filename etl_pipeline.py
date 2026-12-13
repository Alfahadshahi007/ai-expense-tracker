import io
from typing import Dict, Any
import pandas as pd
from db import ExpenseRepository
from llm_service import ExpenseItem, ALLOWED_CATEGORIES
from telemetry import ETL_ROWS_PROCESSED, PYDANTIC_VALIDATION_ERRORS

VALID_CATS = set(ALLOWED_CATEGORIES.__args__)

def run_csv_etl(csv_bytes: bytes, repo: ExpenseRepository) -> Dict[str, Any]:
    df = pd.read_csv(io.BytesIO(csv_bytes))
    df.columns = [c.strip().lower() for c in df.columns]
    if not {"date", "description", "amount"}.issubset(set(df.columns)):
        raise ValueError("CSV must contain columns: date, description, amount")
    valid, rejected = [], 0
    for _, row in df.iterrows():
        try:
            raw_cat = str(row.get("category", "Other")).strip()
            cat = raw_cat if raw_cat in VALID_CATS else "Other"
            item = ExpenseItem(expense_date=str(row["date"]).strip()[:10], category=cat, description=str(row["description"]).strip(), amount=abs(float(row["amount"])), payment_method=str(row.get("payment_method", "Bank Import")).strip() or "Bank Import")
            valid.append(item.model_dump())
        except Exception:
            rejected += 1
            PYDANTIC_VALIDATION_ERRORS.labels(source="csv_etl").inc()
            ETL_ROWS_PROCESSED.labels(outcome="rejected").inc()
    loaded = repo.insert_expenses(valid, deduplicate=True)
    dups = len(valid) - loaded
    ETL_ROWS_PROCESSED.labels(outcome="loaded").inc(loaded)
    ETL_ROWS_PROCESSED.labels(outcome="duplicate_skipped").inc(dups)
    return {"total_rows": len(df), "loaded": loaded, "duplicates_skipped": dups, "rejected": rejected}
