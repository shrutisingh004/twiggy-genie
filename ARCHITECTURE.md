# Architecture

    Browser ──> /api/chat ──> agent.py ──> Gemini
                                 │ MCP client
    Claude / Cursor / Inspector ─┴──> /mcp (mcp_server.py) ──┐
    REST clients ─────────────────────> /api/... (main.py) ──┴──> services.py ──> Postgres

One FastAPI service hosts the web page, the REST API and the MCP server.

| File | Job |
|---|---|
| main.py | Routes, profile validation |
| auth.py | Password hashing and bearer tokens |
| services.py | Search, cart, orders and all safety rules |
| mcp_server.py | The MCP tools, typed schemas, token check |
| agent.py | Genie's tool loop and the confirmation step |
| schema.sql, seed.py | Tables and dataset loading |

## Key decisions

- **One rule layer.** REST, MCP and Genie all go through services.py, so no path skips a check.
- **Confirmation id in code.** place_order needs an id that belongs to the user, is unused, is
  under 5 minutes old and matches the current cart. A prompt alone could be talked around.
- **Genie cannot place orders through the model.** place_order is not offered to it. Code places
  the order when the user replies "yes" to a preview, and asks twice above Rs 2000.
- **External assistants.** Over MCP the server cannot prove a human said yes. It requires the
  preview id, and an explicit flag above Rs 2000.
- **Allergens and diet** are checked when adding to the cart, at preview and at order time.
- **Prompt injection.** Restaurant descriptions are never returned by search, menu or tools.
- **Ask or act.** The prompt asks for one question only when a request is too vague to choose a dish.
- **Security.** Salted scrypt password hashes; only token hashes are stored; every query for
  private data is filtered by the user id taken from the token.