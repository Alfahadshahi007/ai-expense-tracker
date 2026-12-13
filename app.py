from datetime import date
import pandas as pd
import streamlit as st

from db import ExpenseDatabase
from llm_service import ALLOWED_CATEGORIES, ExpenseAIService

st.set_page_config(page_title="AI-First Personal Expense Tracker", page_icon="💳", layout="wide")

db = ExpenseDatabase()
ai = ExpenseAIService()

st.title("💳 AI-First Personal Expense Tracker")
st.caption("SQL-backed persistence • Pydantic-validated AI extraction • Grounded financial insights")

# --- Sidebar: Budget, Observability Status & Sample Data ---
with st.sidebar:
    st.header("⚙️ Controls & Telemetry")
    monthly_budget = st.number_input("Monthly Budget (₹)", min_value=500.0, value=30000.0, step=500.0)
    selected_month = st.text_input("Active Month (YYYY-MM)", value=date.today().strftime("%Y-%m"))

    st.divider()
    st.subheader("System Status")
    st.write(f"**Database:** {'PostgreSQL' if db.is_postgres else 'SQLite (expenses.db)'}")
    st.write(f"**Groq LLM:** {'Connected' if ai.is_configured else 'Not Set (.env)'}")
    st.write(f"**Langfuse Tracing:** {'Active' if ai.monitoring_enabled else 'Standby (Optional)'}")

    st.divider()
    col_s1, col_s2 = st.columns(2)
    with col_s1:
        if st.button("Load Sample", use_container_width=True):
            added = db.load_sample_data()
            st.success(f"Loaded {added} rows")
            st.rerun()
    with col_s2:
        if st.button("Clear DB", use_container_width=True):
            db.clear_all()
            st.warning("Database cleared")
            st.rerun()

# --- Top KPI Metrics (Computed via SQL GROUP BY) ---
summary = db.get_monthly_summary(selected_month, monthly_budget)
k1, k2, k3, k4 = st.columns(4)
k1.metric("Monthly Budget", f"₹{summary['monthly_budget']:,.2f}")
k2.metric("Total Spent", f"₹{summary['total_spent']:,.2f}")
k3.metric("Remaining", f"₹{summary['remaining_budget']:,.2f}")
k4.metric("Transactions", str(summary["transaction_count"]))

st.divider()

# --- Dual Expense Capture: AI Quick-Add + Manual Form ---
left_col, right_col = st.columns([1.2, 1])

with left_col:
    st.subheader("✨ AI Batch Expense Extractor")
    raw_prompt = st.text_area(
        "Describe one or more expenses naturally",
        placeholder="e.g., Spent 450 on lunch at Paragon yesterday, 1200 for groceries, and 300 on Uber today",
        height=100,
    )
    if st.button("Extract with AI", type="primary"):
        if not raw_prompt.strip():
            st.warning("Enter an expense description first.")
        else:
            try:
                with st.spinner("Extracting & validating via Pydantic..."):
                    st.session_state["pending_ai_rows"] = ai.extract_expenses_from_text(raw_prompt)
            except Exception as exc:
                st.error(f"Extraction failed: {exc}")

    if st.session_state.get("pending_ai_rows"):
        st.info("Review or edit extracted rows before saving to SQL:")
        edited_df = st.data_editor(
            pd.DataFrame(st.session_state["pending_ai_rows"]),
            num_rows="dynamic",
            use_container_width=True,
            key="ai_review_editor",
        )
        if st.button("✅ Confirm & Save to Database"):
            records = edited_df.to_dict(orient="records")
            for r in records:
                r["source"] = "ai"
            saved = db.add_expenses(records)
            del st.session_state["pending_ai_rows"]
            st.success(f"Saved {saved} expenses to SQL.")
            st.rerun()

with right_col:
    st.subheader("📝 Manual Expense Entry")
    with st.form("manual_expense_form", clear_on_submit=True):
        m_date = st.date_input("Date", value=date.today())
        m_cat = st.selectbox("Category", ALLOWED_CATEGORIES)
        m_amt = st.number_input("Amount (₹)", min_value=1.0, step=50.0)
        m_desc = st.text_input("Description", placeholder="e.g., Electricity bill")
        submitted = st.form_submit_button("Add Expense")
        if submitted:
            if not m_desc.strip():
                st.warning("Please enter a description.")
            else:
                db.add_expenses([
                    {
                        "date": m_date.isoformat(),
                        "category": m_cat,
                        "amount": m_amt,
                        "description": m_desc,
                        "source": "manual",
                    }
                ])
                st.success("Expense added.")
                st.rerun()

st.divider()

# --- Grounded AI Financial Coach ---
st.subheader("📊 Grounded AI Spending Insights")
if st.button("Analyze Current Month Spending"):
    if summary["transaction_count"] == 0:
        st.info("Add or load sample expenses for this month first.")
    else:
        try:
            with st.spinner("Generating grounded analysis from SQL rollup..."):
                insights = ai.generate_grounded_insights(summary)
                st.markdown(insights)
        except Exception as exc:
            st.error(f"Insight generation failed: {exc}")

st.divider()

# --- SQL Filtering, Chart & CSV Export ---
st.subheader("🔎 Expense Ledger & SQL Filters")
f1, f2 = st.columns([1.5, 1])
with f1:
    filter_cats = st.multiselect("Filter by Category", ALLOWED_CATEGORIES)
with f2:
    filter_text = st.text_input("Search Description", placeholder="Type keyword...")

rows = db.fetch_expenses(month_prefix=selected_month, categories=filter_cats or None, search_text=filter_text)

if rows:
    df = pd.DataFrame(rows)
    chart_col, table_col = st.columns([1, 1.4])
    with chart_col:
        st.markdown("**Spend by Category**")
        cat_series = df.groupby("category")["amount"].sum().sort_values(ascending=False)
        st.bar_chart(cat_series)
    with table_col:
        st.markdown("**Matching SQL Records**")
        st.dataframe(df, use_container_width=True, hide_index=True)

    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button("⬇️ Export Filtered CSV", data=csv_bytes, file_name=f"expenses_{selected_month}.csv", mime="text/csv")
else:
    st.info("No expenses match the current month and filter criteria.")
