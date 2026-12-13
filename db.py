import os
import sqlite3
from datetime import date
from typing import Any, Dict, List, Optional

try:
    import psycopg
except ImportError:
    psycopg = None

DEFAULT_SQLITE_PATH = os.getenv("SQLITE_DB_PATH", "expenses.db")


class ExpenseDatabase:
    """Relational persistence supporting SQLite locally and PostgreSQL via DATABASE_URL."""

    def __init__(self, sqlite_path: str = DEFAULT_SQLITE_PATH, database_url: Optional[str] = None):
        self.sqlite_path = sqlite_path
        self.database_url = database_url if database_url is not None else os.getenv("DATABASE_URL", "").strip()
        self.is_postgres = self.database_url.startswith(("postgres://", "postgresql://"))
        self._init_schema()

    def _connect(self):
        if self.is_postgres:
            if psycopg is None:
                raise RuntimeError("psycopg is required when DATABASE_URL is set.")
            return psycopg.connect(self.database_url)
        conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _ph(self) -> str:
        return "%s" if self.is_postgres else "?"

    def _init_schema(self) -> None:
        id_col = "SERIAL PRIMARY KEY" if self.is_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
        ddl = f"""
        CREATE TABLE IF NOT EXISTS expenses (
            id {id_col},
            expense_date TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL CHECK (amount > 0),
            description TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'manual',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
        idx_date = "CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(expense_date);"
        idx_cat = "CREATE INDEX IF NOT EXISTS idx_expenses_category ON expenses(category);"
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(ddl)
            cur.execute(idx_date)
            cur.execute(idx_cat)
            conn.commit()

    def add_expenses(self, records: List[Dict[str, Any]]) -> int:
        if not records:
            return 0
        ph = self._ph()
        sql = f"""
        INSERT INTO expenses (expense_date, category, amount, description, source)
        VALUES ({ph}, {ph}, {ph}, {ph}, {ph})
        """
        rows = [
            (
                str(r["date"]),
                str(r["category"]),
                round(float(r["amount"]), 2),
                str(r["description"]).strip(),
                str(r.get("source", "manual")),
            )
            for r in records
        ]
        with self._connect() as conn:
            cur = conn.cursor()
            cur.executemany(sql, rows)
            conn.commit()
        return len(rows)

    def fetch_expenses(
        self,
        month_prefix: Optional[str] = None,
        categories: Optional[List[str]] = None,
        search_text: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        ph = self._ph()
        clauses: List[str] = []
        params: List[Any] = []

        if month_prefix:
            clauses.append(f"expense_date LIKE {ph}")
            params.append(f"{month_prefix}%")

        if categories:
            placeholders = ", ".join([ph] * len(categories))
            clauses.append(f"category IN ({placeholders})")
            params.extend(categories)

        if search_text and search_text.strip():
            clauses.append(f"LOWER(description) LIKE {ph}")
            params.append(f"%{search_text.strip().lower()}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
        SELECT id, expense_date AS date, category, amount, description, source
        FROM expenses
        {where_sql}
        ORDER BY expense_date DESC, id DESC
        """
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(sql, params)
            cols = [desc[0] for desc in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def get_monthly_summary(self, month_prefix: str, monthly_budget: float) -> Dict[str, Any]:
        ph = self._ph()
        sql = f"""
        SELECT category, ROUND(SUM(amount), 2) AS total, COUNT(*) AS tx_count
        FROM expenses
        WHERE expense_date LIKE {ph}
        GROUP BY category
        ORDER BY total DESC
        """
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(sql, [f"{month_prefix}%"])
            rows = cur.fetchall()

        by_category = {row[0]: float(row[1]) for row in rows}
        total_spent = round(sum(by_category.values()), 2)
        tx_count = sum(int(row[2]) for row in rows)
        remaining = round(monthly_budget - total_spent, 2)
        pct_used = round((total_spent / monthly_budget) * 100, 1) if monthly_budget > 0 else 0.0

        return {
            "month": month_prefix,
            "monthly_budget": round(monthly_budget, 2),
            "total_spent": total_spent,
            "remaining_budget": remaining,
            "budget_used_pct": pct_used,
            "transaction_count": tx_count,
            "category_totals": by_category,
        }

    def delete_expense(self, expense_id: int) -> None:
        ph = self._ph()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(f"DELETE FROM expenses WHERE id = {ph}", [expense_id])
            conn.commit()

    def clear_all(self) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM expenses")
            conn.commit()

    def load_sample_data(self) -> int:
        today = date.today()
        ym = today.strftime("%Y-%m")
        samples = [
            {"date": f"{ym}-01", "category": "Rent & Utilities", "amount": 14500.00, "description": "Apartment rent & electricity", "source": "sample"},
            {"date": f"{ym}-03", "category": "Food & Dining", "amount": 420.00, "description": "Lunch and filter coffee", "source": "sample"},
            {"date": f"{ym}-05", "category": "Groceries", "amount": 1850.00, "description": "Weekly supermarket groceries", "source": "sample"},
            {"date": f"{ym}-07", "category": "Transport", "amount": 650.00, "description": "Metro card recharge & cab", "source": "sample"},
            {"date": f"{ym}-09", "category": "Subscriptions", "amount": 799.00, "description": "Cloud & internet plan", "source": "sample"},
            {"date": f"{ym}-11", "category": "Healthcare", "amount": 1200.00, "description": "Pharmacy & checkup", "source": "sample"},
        ]
        return self.add_expenses(samples)
