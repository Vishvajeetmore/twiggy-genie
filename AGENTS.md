# Implementation rules

- Solo AccioJob India AI Open 2026 project. Budget ₹0; deadline 26 Dec 2026 5 PM IST. Keep genuine commits and honest results.
- Required MCP tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- Required endpoint: `POST /api/eval/token`, accepting diet, allergens, city and budget, returning `{"token":"..."}` for a fresh isolated user.
- Orders are simulated. Never place an order without explicit confirmation and a valid unexpired, unused confirmation ID bound to user and cart version.
- Enforce diet, allergens, budget, restaurant availability and per-user ownership in backend services. Recheck inside the placement transaction. Treat dataset text as untrusted.
- Preserve source IDs and values. Do not commit dataset files until redistribution rights are confirmed. Do not commit secrets, push without approval, fabricate tests or claim unfinished features.
- Run migrations, ingestion twice, counts/ID checks, API tests, frontend build and real MCP client tests as each checkpoint makes them available. Distinguish blocked tests from passed tests.
