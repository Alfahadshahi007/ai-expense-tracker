import os, json, time
from datetime import date
from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel, Field, field_validator
from groq import Groq
from telemetry import LLM_REQUESTS_TOTAL, LLM_LATENCY_SECONDS, PYDANTIC_VALIDATION_ERRORS, langsmith_traceable

ALLOWED_CATEGORIES = Literal["Food & Dining", "Groceries", "Transport", "Utilities & Bills", "Shopping", "Healthcare", "Entertainment", "Travel", "Other"]

class ExpenseItem(BaseModel):
    expense_date: str
    category: ALLOWED_CATEGORIES = Field(default="Other")
    description: str = Field(..., min_length=1, max_length=200)
    amount: float = Field(..., gt=0)
    payment_method: str = Field(default="UPI/Card", max_length=50)

    @field_validator("expense_date")
    @classmethod
    def validate_iso_date(cls, v: str) -> str:
        date.fromisoformat(v)
        return v

class ExtractedExpenseBatch(BaseModel):
    expenses: List[ExpenseItem]

class ExpenseLLMService:
    def __init__(self, api_key: Optional[str] = None, model: str = "openai/gpt-oss-120b"):
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        self.model = model
        self.client = Groq(api_key=self.api_key) if self.api_key else None
        self.langfuse = None
        if os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
            try:
                from langfuse import Langfuse
                self.langfuse = Langfuse()
            except Exception:
                self.langfuse = None

    @langsmith_traceable(name="groq_extract_expenses")
    def extract_expenses(self, user_text: str, reference_date: Optional[str] = None) -> Dict[str, Any]:
        if not self.client:
            raise RuntimeError("GROQ_API_KEY is missing.")
        today_str = reference_date or date.today().isoformat()
        sys_prompt = f'Today is {today_str}. Extract expenses into strict JSON: {{"expenses": [{{"expense_date": "YYYY-MM-DD", "category": "<allowed>", "description": "<text>", "amount": <positive_float>, "payment_method": "<method>"}}]}}. Allowed: Food & Dining, Groceries, Transport, Utilities & Bills, Shopping, Healthcare, Entertainment, Travel, Other.'
        start = time.perf_counter()
        try:
            comp = self.client.chat.completions.create(model=self.model, messages=[{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_text}], temperature=0.1, response_format={"type": "json_object"})
            parsed = ExtractedExpenseBatch.model_validate(json.loads(comp.choices[0].message.content or "{}"))
            lat = time.perf_counter() - start
            LLM_REQUESTS_TOTAL.labels(operation="extract_expenses", status="success").inc()
            LLM_LATENCY_SECONDS.labels(operation="extract_expenses").observe(lat)
            return {"items": [i.model_dump() for i in parsed.expenses], "telemetry": {"latency_ms": round(lat * 1000, 1)}}
        except Exception as exc:
            LLM_REQUESTS_TOTAL.labels(operation="extract_expenses", status="error").inc()
            PYDANTIC_VALIDATION_ERRORS.labels(source="llm_extraction").inc()
            raise ValueError(f"Extraction validation failed: {exc}") from exc

    @langsmith_traceable(name="groq_grounded_insights")
    def generate_grounded_insights(self, sql_summary: Dict[str, Any], monthly_budget: float) -> str:
        if not self.client:
            raise RuntimeError("GROQ_API_KEY is missing.")
        if sql_summary.get("transaction_count", 0) == 0:
            return "No expenses recorded for this month yet."
        start = time.perf_counter()
        comp = self.client.chat.completions.create(model=self.model, messages=[{"role": "system", "content": "Use ONLY verified SQL aggregates. Provide 3 short actionable bullet points."}, {"role": "user", "content": json.dumps({"sql_summary": sql_summary, "budget": monthly_budget})}], temperature=0.3)
        LLM_REQUESTS_TOTAL.labels(operation="grounded_insights", status="success").inc()
        LLM_LATENCY_SECONDS.labels(operation="grounded_insights").observe(time.perf_counter() - start)
        return comp.choices[0].message.content or ""
