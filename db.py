import os, sqlite3, hashlib
from typing import List, Dict, Any, Optional
import pandas as pd

class ExpenseRepository:
    def __init__(self, db_url: Optional[str] = None):
        self.db_url = db_url or os.getenv("DATABASE_URL", "sqlite:///expenses.db")
        if self.db_url.startswith(("postgres://", "postgresql://")):
            self.backend = "postgres"
        elif self.db_url.startswith(("mysql://", "mysql+pymysql://")):
            self.backend = "mysql"
        else:
            self.backend = "sqlite"
            self.sqlite_path = self.db_url.replace("sqlite:///", "")
        self._init_schema()

    def _connect(self):
        if self.backend == "postgres":
            import psycopg2
            return psycopg2.connect(self.db_url)
        if self.backend == "mysql":
            import pymysql
            from urllib.parse import urlparse
            p = urlparse(self.db_url.replace("mysql+pymysql://", "mysql://"))
            return pymysql.connect(host=p.hostname or "localhost", port=p.port or 3306, user=p.username or "root", password=p.password or "", database=p.path.lstrip("/") or "expenses")
        conn = sqlite3.connect(self.sqlite_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ph(self) -> str:
        return "%s" if self.backend in ("postgres", "mysql") else "?"

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            cur = conn.cursor()
            if self.backend == "postgres":
                cur.execute("CREATE TABLE IF NOT EXISTS expenses (id SERIAL PRIMARY KEY, expense_date DATE NOT NULL, category VARCHAR(64) NOT NULL, description TEXT NOT NULL, amount NUMERIC(12,2) NOT NULL CHECK (amount > 0), payment_method VARCHAR(64) DEFAULT 'Other', row_hash VARCHAR(64) UNIQUE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
            elif self.backend == "mysql":
                cur.execute("CREATE TABLE IF NOT EXISTS expenses (id INT AUTO_INCREMENT PRIMARY KEY, expense_date DATE NOT NULL, category VARCHAR(64) NOT NULL, description VARCHAR(512) NOT NULL, amount DECIMAL(12,2) NOT NULL, payment_method VARCHAR(64) DEFAULT 'Other', row_hash VARCHAR(64) UNIQUE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
            else:
                cur.execute("CREATE TABLE IF NOT EXISTS expenses (id INTEGER PRIMARY KEY AUTOINCREMENT, expense_date TEXT NOT NULL, category TEXT NOT NULL, description TEXT NOT NULL, amount REAL NOT NULL CHECK (amount > 0), payment_method TEXT DEFAULT 'Other', row_hash TEXT UNIQUE, created_at TEXT DEFAULT CURRENT_TIMESTAMP);")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses (expense_date);")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_expenses_category ON expenses (category);")
                existing_cols = {r[1] for r in cur.execute("PRAGMA table_info(expenses)").fetchall()}
                if "payment_method" not in existing_cols:
                    cur.execute("ALTER TABLE expenses ADD COLUMN payment_method TEXT DEFAULT 'Other';")
                if "row_hash" not in existing_cols:
                    cur.execute("ALTER TABLE expenses ADD COLUMN row_hash TEXT;")
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def compute_row_hash(item: Dict[str, Any]) -> str:
        raw = f"{item['expense_date']}|{item['category'].strip().lower()}|{item['description'].strip().lower()}|{float(item['amount']):.2f}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def insert_expenses(self, items: List[Dict[str, Any]], deduplicate: bool = False) -> int:
        if not items:
            return 0
        ph = self._ph()
        if deduplicate and self.backend == "sqlite":
            sql = f"INSERT OR IGNORE INTO expenses (expense_date, category, description, amount, payment_method, row_hash) VALUES ({ph},{ph},{ph},{ph},{ph},{ph})"
        elif deduplicate and self.backend == "postgres":
            sql = f"INSERT INTO expenses (expense_date, category, description, amount, payment_method, row_hash) VALUES ({ph},{ph},{ph},{ph},{ph},{ph}) ON CONFLICT (row_hash) DO NOTHING"
        elif deduplicate and self.backend == "mysql":
            sql = f"INSERT IGNORE INTO expenses (expense_date, category, description, amount, payment_method, row_hash) VALUES ({ph},{ph},{ph},{ph},{ph},{ph})"
        else:
            sql = f"INSERT INTO expenses (expense_date, category, description, amount, payment_method, row_hash) VALUES ({ph},{ph},{ph},{ph},{ph},{ph})"
        conn = self._connect()
        inserted = 0
        try:
            cur = conn.cursor()
            for it in items:
                rhash = self.compute_row_hash(it) if deduplicate else None
                cur.execute(sql, (str(it["expense_date"]), str(it["category"]), str(it["description"]), float(it["amount"]), str(it.get("payment_method", "Other")), rhash))
                inserted += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            conn.commit()
            return inserted
        finally:
            conn.close()

    def fetch_expenses(self, month_prefix: Optional[str] = None) -> pd.DataFrame:
        ph = self._ph()
        cast_expr = f"CAST(expense_date AS CHAR) LIKE {ph}" if self.backend == "mysql" else f"CAST(expense_date AS TEXT) LIKE {ph}"
        where_sql = f"WHERE {cast_expr}" if month_prefix else ""
        params = (f"{month_prefix}%",) if month_prefix else ()
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(f"SELECT id, expense_date, category, description, amount, payment_method FROM expenses {where_sql} ORDER BY expense_date DESC, id DESC", params)
            cols = ["id", "expense_date", "category", "description", "amount", "payment_method"]
            return pd.DataFrame([dict(zip(cols, r)) for r in cur.fetchall()], columns=cols)
        finally:
            conn.close()

    def get_monthly_summary(self, month_prefix: str) -> Dict[str, Any]:
        ph = self._ph()
        cast_expr = f"CAST(expense_date AS CHAR) LIKE {ph}" if self.backend == "mysql" else f"CAST(expense_date AS TEXT) LIKE {ph}"
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(f"SELECT COALESCE(SUM(amount), 0), COUNT(*) FROM expenses WHERE {cast_expr}", (f"{month_prefix}%",))
            total_amt, tx_count = cur.fetchone()
            cur.execute(f"SELECT category, SUM(amount) AS total, COUNT(*) FROM expenses WHERE {cast_expr} GROUP BY category ORDER BY total DESC", (f"{month_prefix}%",))
            breakdown = [{"category": r[0], "total": round(float(r[1]), 2), "count": int(r[2])} for r in cur.fetchall()]
            return {"month": month_prefix, "total_spent": round(float(total_amt or 0.0), 2), "transaction_count": int(tx_count or 0), "by_category": breakdown}
        finally:
            conn.close()
