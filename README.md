# Twiggy Genie

Order food from any AI assistant over MCP.

**Stack:** Python, PostgreSQL (Neon). FastAPI and the MCP Python SDK are added in later steps.

## Setup (Windows PowerShell)

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    copy .env.example .env      # then put your database URL in .env
    python seed.py
