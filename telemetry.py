import os
import functools
from typing import Callable, Any
from prometheus_client import Counter, Histogram, CollectorRegistry, generate_latest

REGISTRY = CollectorRegistry()
LLM_REQUESTS_TOTAL = Counter("expense_tracker_llm_requests_total", "Total LLM requests", ["operation", "status"], registry=REGISTRY)
LLM_LATENCY_SECONDS = Histogram("expense_tracker_llm_latency_seconds", "LLM latency in seconds", ["operation"], registry=REGISTRY)
PYDANTIC_VALIDATION_ERRORS = Counter("expense_tracker_pydantic_validation_errors_total", "Schema validation failures", ["source"], registry=REGISTRY)
ETL_ROWS_PROCESSED = Counter("expense_tracker_etl_rows_total", "CSV ETL rows processed", ["outcome"], registry=REGISTRY)

def langsmith_traceable(name: str) -> Callable:
    def decorator(func: Callable) -> Callable:
        if os.getenv("LANGCHAIN_API_KEY") or os.getenv("LANGSMITH_API_KEY"):
            try:
                from langsmith import traceable
                return traceable(name=name)(func)
            except Exception:
                pass
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            return func(*args, **kwargs)
        return wrapper
    return decorator

def render_prometheus_metrics() -> str:
    return generate_latest(REGISTRY).decode("utf-8")