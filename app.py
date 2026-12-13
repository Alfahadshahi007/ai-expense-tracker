import os
from datetime import date
import streamlit as st
from dotenv import load_dotenv
from db import ExpenseRepository
from llm_service import ExpenseLLMService
from etl_pipeline import run_csv_etl
from telemetry import render_prometheus_metrics

load_dotenv()

def secret(key: str) -> str:
    val = os.getenv(key, "")
    if val:
        return val
    try:
        return str(st.secrets.get(key, ""))
    except Exception:
        return ""

st.set_page_config(page_title="AI-First Personal Expense Tracker", page_icon="💳", layout="wide")
repo = ExpenseRepository(secret("DATABASE_URL") or "sqlite:///expenses.db")
llm = ExpenseLLMService(api_key=secret("GROQ_API_KEY"))

st.title("💳 AI-First Personal Expense Tracker")
st.caption("Modular SQL + Pydantic v2 Guardrails + CSV ETL + Prometheus/LangSmith Observability")

with st.sidebar:
    st.header("Budget & Telemetry")
    budget = st.number_input("Monthly Budget (₹)", min_value=500.0, value=25000.0, step=500.0)
    month = st.text_input("Active Month (YYYY-MM)", value=date.today().strftime("%Y-%m"))
    st.divider()
    st.markdown(f"**Database:** `{repo.backend.upper()}`")
    st.markdown(f"**Groq LLM:** `{'Connected' if llm.client else 'Missing Key'}`")
    ls = bool(secret("LANGCHAIN_API_KEY") or secret("LANGSMITH_API_KEY"))
    st.markdown(f"**LangSmith / Langfuse:** `{'Active' if (ls or llm.langfuse) else 'Standby'}`")
    with st.expander("Prometheus /metrics"):
        st.code(render_prometheus_metrics(), language="text")

summary = repo.get_monthly_summary(month)
c1, c2, c3 = st.columns(3)
c1.metric("Total Spent", f"₹{summary['total_spent']:,.2f}")
c2.metric("Remaining Budget", f"₹{budget - summary['total_spent']:,.2f}")
c3.metric("Transactions", summary["transaction_count"])

t1, t2, t3 = st.tabs(["✨ AI Natural-Language Entry", "📥 CSV Bank ETL Pipeline", "📊 SQL Ledger & Insights"])
with t1:
    txt = st.text_area("Describe expenses naturally", placeholder="e.g., Spent 320 on lunch today and 1450 on groceries", height=100)
    if st.button("Extract with AI", type="primary") and txt.strip():
        try:
            res = llm.extract_expenses(txt)
            st.session_state["pending"] = res["items"]
            st.success(f"Extracted {len(res['items'])} item(s) in {res['telemetry']['latency_ms']} ms.")
        except Exception as e:
            st.error(str(e))
    if st.session_state.get("pending"):
        edited = st.data_editor(st.session_state["pending"], num_rows="dynamic", use_container_width=True)
        if st.button("Commit Verified Expenses"):
            n = repo.insert_expenses(edited)
            st.session_state["pending"] = []
            st.success(f"Saved {n} transaction(s).")
            st.rerun()

with t2:
    st.subheader("Idempotent Bank Statement CSV Importer")
    up = st.file_uploader("Upload CSV (date, description, amount, category, payment_method)", type=["csv"])
    if up and st.button("Run ETL Pipeline", type="primary"):
        try:
            st.success(str(run_csv_etl(up.getvalue(), repo)))
            st.rerun()
        except Exception as e:
            st.error(str(e))

with t3:
    l, r = st.columns([2, 1])
    with l:
        st.dataframe(repo.fetch_expenses(month_prefix=month), use_container_width=True, hide_index=True)
    with r:
        st.subheader("SQL-Grounded AI Advisor")
        if st.button("Analyze Current Month Spending"):
            try:
                st.markdown(llm.generate_grounded_insights(summary, budget))
            except Exception as e:
                st.error(str(e))
