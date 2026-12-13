import json
import os
import time
from datetime import date
from typing import Any, Dict, List, Literal, Optional

from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, Field, field_validator

load_dotenv()

ALLOWED_CATEGORIES = [
    "Food & Dining",
    "Groceries",
    "Transport",
    "Rent & Utilities",
    "Shopping",
    "Entertainment",
    "Healthcare",
    "Subscriptions",
    "Other",
]

CategoryType = Literal[
    "Food & Dining",
    "Groceries",
    "Transport",
    "Rent & Utilities",
    "Shopping",
    "Entertainment",
    "Healthcare",
    "Subscriptions",
    "Other",
]


class ExpenseItem(BaseModel):
    date: str = Field(..., description="ISO date YYYY-MM-DD")
    category: CategoryType
    amount: float = Field(..., gt=0, description="Positive expense amount")
    description: str = Field(..., min_length=1, max_length=140)

    @field_validator("date")
    @classmethod
    def validate_iso_date(cls, v: str) -> str:
        date.fromisoformat(v)
        return v


class ExtractedExpenseBatch(BaseModel):
    expenses: List[ExpenseItem]


def get_secret(key: str, default: str = "") -> str:
    """Resolve secrets from environment variables first, then Streamlit secrets."""
    val = os.getenv(key, "").strip()
    if val:
        return val
    try:
        import streamlit as st
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return default


def _get_langfuse_client():
    pub = get_secret("LANGFUSE_PUBLIC_KEY")
    sec = get_secret("LANGFUSE_SECRET_KEY")
    host = get_secret("LANGFUSE_HOST", "https://cloud.langfuse.com")
    if not (pub and sec):
        return None
    try:
        from langfuse import Langfuse
        return Langfuse(public_key=pub, secret_key=sec, host=host)
    except Exception:
        return None


class ExpenseAIService:
    def __init__(self, api_key: Optional[str] = None, model: str = "openai/gpt-oss-120b"):
        self.api_key = api_key if api_key is not None else get_secret("GROQ_API_KEY")
        self.model = model
        self.client = Groq(api_key=self.api_key) if self.api_key else None
        self.langfuse = _get_langfuse_client()

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    @property
    def monitoring_enabled(self) -> bool:
        return self.langfuse is not None

    def _trace_llm_call(
        self,
        name: str,
        prompt: str,
        output: str,
        latency_ms: float,
        usage: Optional[Dict[str, int]] = None,
        status: str = "success",
    ) -> None:
        if not self.langfuse:
            return
        try:
            trace = self.langfuse.trace(name=name, metadata={"model": self.model, "status": status})
            trace.generation(
                name=f"{name}_generation",
                model=self.model,
                input=prompt,
                output=output,
                usage=usage or {},
                metadata={"latency_ms": round(latency_ms, 2)},
            )
            self.langfuse.flush()
        except Exception:
            pass

    def extract_expenses_from_text(self, raw_text: str, reference_date: Optional[str] = None) -> List[Dict[str, Any]]:
        if not self.client:
            raise ValueError("GROQ_API_KEY is not configured. Add it to .env or Streamlit Secrets.")

        ref_day = reference_date or date.today().isoformat()
        system_prompt = (
            "You extract personal expenses from natural language into strict JSON. "
            f"Today's date is {ref_day}. Resolve relative dates like 'yesterday' or 'last Friday' to YYYY-MM-DD. "
            f"Map every item to one of these exact categories: {', '.join(ALLOWED_CATEGORIES)}. "
            'Return ONLY valid JSON matching: {"expenses": [{"date": "YYYY-MM-DD", "category": "...", "amount": 12.5, "description": "..."}]}'
        )

        t0 = time.perf_counter()
        completion = self.client.chat.completions.create(
            model=self.model,
            temperature=0.0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": raw_text},
            ],
        )
        latency_ms = (time.perf_counter() - t0) * 1000
        content = completion.choices[0].message.content or '{"expenses": []}'
        usage = {
            "input": getattr(completion.usage, "prompt_tokens", 0),
            "output": getattr(completion.usage, "completion_tokens", 0),
        }

        try:
            parsed = ExtractedExpenseBatch.model_validate_json(content)
            self._trace_llm_call("extract_expenses", raw_text, content, latency_ms, usage, status="success")
            return [item.model_dump() for item in parsed.expenses]
        except Exception as exc:
            self._trace_llm_call("extract_expenses", raw_text, f"{content} | ERR: {exc}", latency_ms, usage, status="validation_error")
            raise

    def generate_grounded_insights(self, summary_payload: Dict[str, Any]) -> str:
        if not self.client:
            raise ValueError("GROQ_API_KEY is not configured. Add it to .env or Streamlit Secrets.")

        serialized = json.dumps(summary_payload, indent=2)
        system_prompt = (
            "You are a concise personal finance analyst. Use ONLY the verified SQL metrics provided in JSON. "
            "Never invent or recalculate numbers. Provide 3 short, actionable bullet points covering budget pacing, "
            "top spending category, and one concrete saving tip."
        )

        t0 = time.perf_counter()
        completion = self.client.chat.completions.create(
            model=self.model,
            temperature=0.2,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Verified monthly SQL summary:\n{serialized}"},
            ],
        )
        latency_ms = (time.perf_counter() - t0) * 1000
        reply = completion.choices[0].message.content or "No insights generated."
        usage = {
            "input": getattr(completion.usage, "prompt_tokens", 0),
            "output": getattr(completion.usage, "completion_tokens", 0),
        }
        self._trace_llm_call("grounded_insights", serialized, reply, latency_ms, usage, status="success")
        return reply
