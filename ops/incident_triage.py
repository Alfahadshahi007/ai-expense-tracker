"""AI-Assisted SRE Incident Triage CLI correlating Prometheus metrics with error logs."""
import os
import sys
from prometheus_client import generate_latest, REGISTRY
from groq import Groq


def collect_metrics_snapshot() -> str:
    lines = generate_latest(REGISTRY).decode("utf-8").splitlines()
    relevant = [l for l in lines if "expense_tracker" in l and not l.startswith("#")]
    return "\n".join(relevant[:25]) or "No custom metrics recorded yet."


def triage_incident(error_log: str) -> str:
    metrics_snapshot = collect_metrics_snapshot()
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return f"[Offline Triage] Metrics:\n{metrics_snapshot}\nError:\n{error_log}"

    client = Groq(api_key=api_key)
    prompt = (
        "You are an SRE Incident Commander. Correlate the Prometheus metrics snapshot "
        "with the stack trace and output: 1) Root Cause, 2) Blast Radius, 3) Immediate Remediation.\n\n"
        f"METRICS:\n{metrics_snapshot}\n\nERROR LOG:\n{error_log}"
    )
    resp = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
    )
    return resp.choices[0].message.content


if __name__ == "__main__":
    sample_err = sys.argv[1] if len(sys.argv) > 1 else "OperationalError: no such column: row_hash"
    print(triage_incident(sample_err))
