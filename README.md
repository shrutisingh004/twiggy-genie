# Twiggy Genie

Order food from any MCP-capable AI assistant, or from Twiggy's own chat agent, Genie.

**Live:** https://twiggy-genie-o8aq.onrender.com
**MCP endpoint:** https://twiggy-genie-o8aq.onrender.com/mcp (Streamable HTTP, bearer token)
**API docs:** https://twiggy-genie-o8aq.onrender.com/docs

**Stack:** Python, FastAPI, PostgreSQL (Neon), MCP Python SDK, Gemini, Render.

## Get a test token

PowerShell:

    Invoke-RestMethod -Method Post https://twiggy-genie-o8aq.onrender.com/api/eval/token -ContentType "application/json" -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

In MCP Inspector (`npx @modelcontextprotocol/inspector`), add the MCP endpoint above with the
header `Authorization: Bearer <token>`.

Tools: search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order,
track_order, cancel_order.

## Run locally (Windows PowerShell)

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    copy .env.example .env      # add DATABASE_URL and LLM_API_KEY
    python seed.py
    uvicorn main:app            # open http://127.0.0.1:8000

## Tests and evals

    pytest
    python evals.py 30          # with the server running; writes EVALS.md

## Eval results

Paste the summary from EVALS.md here.

## Assumptions and limitations

- Delivery ETA is prep time plus straight-line distance at 20 km/h.
- A restaurant is closed when `is_open` is false; `open_hours` is not enforced.
- Order status is simulated from the time since the order was placed.
- Chat memory is held in the server's memory and resets on restart.
- Profile editing is available through `PUT /api/profile`, not yet in the web page.
- There is no rate limiting.