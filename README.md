# AI-First Personal Expense Tracker

A production-structured personal finance tracker built with **Streamlit**, **SQLite / PostgreSQL*(, **Groq (`openai/gpt-oss-120b`)**, **Pydantic**, **Langfuse**, and **GitHub Actions CI**
.
## Architecture & Engineering Highlights
- **Relational Persistence (`db.py`)**: Parameterized SQL CRUD queries, indexed `expense_date` and `category` columns, and SQL `GROUP BY` monthly rollups using local SQLite (`expenses.db`) by default with zero-config `DATABASE_URL` support for PostgreSQL.
- **Schema-Enforced AI Extraction (`llm_service.py`)**: Extracts natural-language expenses into strict Pydantic v2 models (`ExtractedExpenseBatch`) with ISO date resolution and a human-in-the-loop review table before database insertion.
- **Grounded Financial Insights**: Pre-computes verified monthly totals and budget pacing in SQL before passing structured metrics to the LLM to prevent arithmetic hallucinations.
- **Observability & Secrets Management**: Optional Langfuse tracking captures LLM latency, token usage, and validation outcomes when keys are configured; secrets resolve cleanly from `.env` or `st.secrets` without leaking credentials to Git.
- **Automated CI/CD (`.github/workflows/ci.yml`)**: Runs syntax checks and `pytest` unit tests covering SQL rollups and Pydantic validation on every push to `main`.

## Quick Start
1. Clone the repository and create a virtual environment:
   ```bash
   git clone https://github.com/Alfahadshahi007/ai-expense-tracker.git
   cd ai-expense-tracker
   python -m venv .venv
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Configure environment variables:
   ```bash
   cp .env.example .env
   # Add your GROQ_API_KEY in .env
   ```
4. Run unit tests and launch the app:
   ```bash
   pytest -v
   streamlit run app.py
   ```
