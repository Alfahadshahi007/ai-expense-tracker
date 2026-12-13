"""Structured JSON Security & SIEM Audit Logger (ECS-compatible)."""
import json
import os
from datetime import datetime, timezone

AUDIT_LOG_PATH = os.getenv("SECURITY_AUDIT_LOG", "logs/security_audit.jsonl")


def log_security_event(event_type: str, severity: str, message: str, metadata: dict | None = None) -> dict:
    os.makedirs(os.path.dirname(AUDIT_LOG_PATH) or ".", exist_ok=True)
    payload = {
        "@timestamp": datetime.now(timezone.utc).isoformat(),
        "event.category": "security",
        "event.action": event_type,
        "event.severity": severity,
        "service.name": "ai-expense-tracker",
        "message": message,
        "metadata": metadata or {},
    }
    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload) + "\n")
    return payload
