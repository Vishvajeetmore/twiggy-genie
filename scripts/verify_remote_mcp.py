"""Exercise all mandatory public MCP tools with disposable evaluation users.

The owner authorized simulated test orders for TG-T006A. Never print tokens or
confirmation IDs. Run only against a named deployment, not in routine tests.
"""
import argparse
import asyncio

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

MANDATORY = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
             "preview_order", "place_order", "track_order", "cancel_order"}


async def main(base_url: str):
    base = base_url.rstrip("/")
    city = "Hyderabad"
    async with httpx.AsyncClient(timeout=30) as http:
        async def token():
            response = await http.post(base + "/api/eval/token", json={
                "city": city, "diet": "veg", "allergens": [], "budget": 2000})
            response.raise_for_status()
            return response.json()["token"]

        owner_token, other_token = await token(), await token()

        async def call(client, name, args):
            result = await client.call_tool(name, args)
            if result.isError:
                raise AssertionError(f"{name} returned a tool error")
            return result.structuredContent

        async with httpx.AsyncClient(headers={"Authorization": "Bearer " + owner_token}, timeout=30) as owner_http:
            async with streamable_http_client(base + "/mcp", http_client=owner_http) as (read, write, _):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    discovered = {tool.name for tool in (await client.list_tools()).tools}
                    assert MANDATORY <= discovered, sorted(MANDATORY - discovered)
                    restaurants = (await call(client, "search_restaurants", {"city": city, "diet": "veg", "max_price": 500}))["result"]
                    restaurant = next((r for r in restaurants if r["is_open"]), None)
                    if restaurant is None:
                        print(f"Discovered {len(discovered)} tools; write journey blocked: no {city} restaurant currently open")
                        return
                    menu = await call(client, "get_menu", {"restaurant_id": restaurant["id"]})
                    dish = next((d for d in menu["dishes"] if d["price"] <= 500), None)
                    assert dish is not None
                    cart = await call(client, "add_to_cart", {"dish_id": dish["id"], "quantity": 1})
                    assert cart["total"] == dish["price"]
                    viewed = await call(client, "view_cart", {})
                    assert viewed["items"][0]["dish_id"] == dish["id"]
                    preview = await call(client, "preview_order", {})
                    assert preview["total"] == viewed["total"]
                    order = await call(client, "place_order", {"confirmation_id": preview["confirmation_id"]})
                    tracked = await call(client, "track_order", {"order_id": order["id"]})
                    assert tracked["id"] == order["id"]
                    async with httpx.AsyncClient(headers={"Authorization": "Bearer " + other_token}, timeout=30) as other_http:
                        async with streamable_http_client(base + "/mcp", http_client=other_http) as (other_read, other_write, _):
                            async with ClientSession(other_read, other_write) as other:
                                await other.initialize()
                                isolated = await other.call_tool("track_order", {"order_id": order["id"]})
                                assert isolated.isError, "Cross-user tracking unexpectedly succeeded"
                    cancelled = await call(client, "cancel_order", {"order_id": order["id"]})
                    assert cancelled["status"] == "CANCELLED"
                    print(f"PASS: {len(discovered)} tools discovered, all 8 mandatory tools invoked, simulated order cancelled, cross-user tracking denied")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    asyncio.run(main(parser.parse_args().base_url))
