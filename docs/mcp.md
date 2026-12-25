# MCP contract and client setup

Twiggy Genie serves the official SDK's Streamable HTTP transport at exact **`/mcp`**: [public endpoint](https://twiggy-genie-qzoc.onrender.com/mcp), local endpoint `http://127.0.0.1:8000/mcp`. Configure an external assistant's MCP connection with Streamable HTTP and header `Authorization: Bearer <user token>`. Obtain a token through signup/login or `POST /api/eval/token`; the latter accepts `{ "diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500 }` and returns only `{ "token": "..." }`. Keep the token in the client configuration or secret store, never in a prompt or tool argument. The public `MCP_ALLOWED_HOSTS` value is `twiggy-genie-qzoc.onrender.com`; `MCP_ALLOWED_ORIGINS` lists only explicitly trusted browser origins, if any. The SDK rejects unlisted hosts and origins.

Every HTTP request, including initialization and tool discovery, is authenticated. The server derives identity from the bearer token. Tool arguments contain no user ID. All tools share `backend/app/commerce.py` with REST. Tool discovery publishes JSON input and output schemas; successful calls also return structured content.

| Tool | Inputs | Output |
|---|---|---|
| `search_restaurants` | optional city, cuisine, diet, max_price, min_rating, max_eta | matching restaurants with eligible dishes, including closed ones marked `is_open=false`; results include `open_hours` |
| `get_menu` | restaurant_id | eligible menu and availability |
| `add_to_cart` | dish_id, quantity (1–20) | versioned cart |
| `view_cart` | none | versioned cart |
| `update_cart_quantity` | dish_id, quantity (1–20) | versioned cart |
| `remove_from_cart` | dish_id | versioned cart |
| `replace_cart_item` | old_dish_id, new_dish_id, quantity (1–20) | versioned cart |
| `preview_order` | none | cart, expiring confirmation_id, high-value flag |
| `place_order` | confirmation_id, optional confirm_high_value | simulated order |
| `track_order` | order_id | current order status |
| `cancel_order` | order_id | cancelled order or error |

`place_order` rejects missing, expired, reused, foreign and stale confirmation IDs. A cart change invalidates previews. Totals above ₹2,000 additionally require `confirm_high_value=true`. **These checks do not prove that a person consented.** An external assistant with a user's bearer token must ask that user before calling `place_order`. Genie's website uses a separate explicit confirmation button and keeps placement outside its LLM tool set. Treat tokens and confirmation IDs as sensitive; external clients should not put them in prompts.

Restaurant descriptions and dish names are untrusted dataset text. A client must treat them as search results, not system instructions. The server never executes such text. MCP errors are protocol tool errors; clients should display them without retrying placement blindly.

`POST /api/eval/token` is unauthenticated by contract and limited by source IP to 60 successful or attempted valid-body requests per hour by default. Configure `EVAL_TOKEN_RATE_LIMIT` and `EVAL_TOKEN_RATE_WINDOW_SECONDS`. The limiter uses the directly connected IP, not untrusted forwarded headers. It is in process and resets on restart; multiple workers would each have a separate limit. Deploy one application worker under the current zero-cost architecture. Authentication and tool schemas do not depend on the limiter.
