# Twiggy Genie

Order food from any AI assistant over MCP.

**Stack:** Python, PostgreSQL (Neon). FastAPI and the MCP Python SDK are added in later steps.

## Setup (Windows PowerShell)

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    copy .env.example .env      # then put your database URL in .env
    python seed.py

## Run the server

    uvicorn main:app --reload

API docs: http://127.0.0.1:8000/docs

## Get a test token

    Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/eval/token -ContentType "application/json" -Body '{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}'

## Tests

    pytest

## Assumptions

- Delivery speed is 20 km/h over straight-line distance.
- A restaurant is closed when `is_open` is false (`open_hours` is not enforced).
