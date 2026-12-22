"""Isolated, temporary SDK transport probe. Never mounted in the product app."""
import asyncio
import socket

import uvicorn
from fastapi import FastAPI
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.server.fastmcp import FastMCP


mcp = FastMCP("foundation-probe", stateless_http=True, streamable_http_path="/mcp")


@mcp.tool()
def ping(value: str) -> str:
    return f"pong:{value}"


app = FastAPI()
app.mount("/", mcp.streamable_http_app())


class ExactMcpPath:
    """Normalize the SDK's internal slash without an HTTP redirect."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/mcp":
            scope = dict(scope, path="/mcp/")
        await self.inner(scope, receive, send)


exact_app = ExactMcpPath(app)


async def main():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(exact_app, log_level="error", lifespan="off"))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    try:
        for _ in range(100):
            if server.started:
                break
            await asyncio.sleep(0.05)
        async with mcp.session_manager.run():
            async with streamablehttp_client(f"http://127.0.0.1:{port}/mcp") as (read, write, _):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    tools = await client.list_tools()
                    result = await client.call_tool("ping", {"value": "ok"})
                    assert any(tool.name == "ping" for tool in tools.tools)
                    assert "pong:ok" in str(result)
                    print("MCP discovery and call passed at /mcp")
    finally:
        server.should_exit = True
        await task


if __name__ == "__main__":
    asyncio.run(main())
