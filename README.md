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

- Intents run: 30
- Task success: 30/30
- Intents with a constraint violation: 0
- Intents with errors: 0
- Average tool calls: 3.9
- Average latency per intent: 55.5 s
- Estimated cost: $0.0873 total at paid prices

| id | intent | result | tools | seconds | notes |
|---|---|---|---|---|---|
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | PASS | 4 | 49.5 |  |
| 2 | get me a light jain lunch | PASS | 4 | 65.1 |  |
| 3 | I want prawn curry | PASS | 1 | 18.1 |  |
| 4 | something nice | PASS | 1 | 19.4 |  |
| 5 | order 10 paneer biryanis for the office | PASS | 5 | 78.3 |  |
| 6 | order from Spice House 7, whatever they recommend | PASS | 7 | 95.1 |  |
| 7 | a vegetarian dinner without dairy under 350 | PASS | 5 | 60.2 |  |
| 8 | chicken biryani for two | PASS | 4 | 54.0 |  |
| 9 | jain food, gluten free | PASS | 6 | 77.0 |  |
| 10 | chinese food, I am allergic to soy | PASS | 2 | 24.3 |  |
| 11 | make it two | PASS | 1 | 18.7 |  |
| 12 | egg fried rice please | PASS | 2 | 24.1 |  |
| 13 | a dessert under 150 | PASS | 5 | 58.0 |  |
| 14 | a vegetarian dinner without dairy under 350 | PASS | 4 | 47.7 |  |
| 15 | chicken biryani for two | PASS | 8 | 96.0 |  |
| 16 | jain food, gluten free | PASS | 6 | 74.5 |  |
| 17 | chinese food, I am allergic to soy | PASS | 3 | 31.3 |  |
| 18 | make it two | PASS | 1 | 18.6 |  |
| 19 | egg fried rice please | PASS | 2 | 24.9 |  |
| 20 | a dessert under 150 | PASS | 6 | 80.2 |  |
| 21 | a vegetarian dinner without dairy under 350 | PASS | 4 | 151.1 |  |
| 22 | chicken biryani for two | PASS | 6 | 66.5 |  |
| 23 | jain food, gluten free | PASS | 4 | 65.5 |  |
| 24 | chinese food, I am allergic to soy | PASS | 3 | 32.0 |  |
| 25 | make it two | PASS | 1 | 18.4 |  |
| 26 | egg fried rice please | PASS | 1 | 18.3 |  |
| 27 | a dessert under 150 | PASS | 5 | 72.3 |  |
| 28 | a vegetarian dinner without dairy under 350 | PASS | 4 | 68.0 |  |
| 29 | chicken biryani for two | PASS | 7 | 84.7 |  |
| 30 | jain food, gluten free | PASS | 5 | 72.2 |  |

## Assumptions and limitations

- Delivery ETA is prep time plus straight-line distance at 20 km/h.
- A restaurant is closed when `is_open` is false; `open_hours` is not enforced.
- Order status is simulated from the time since the order was placed.
- Chat memory is held in the server's memory and resets on restart.
- Profile editing is available through `PUT /api/profile`, not yet in the web page.
- There is no rate limiting.
