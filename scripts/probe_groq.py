"""One genuine tool-calling check when GROQ_API_KEY is configured."""
import asyncio
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

from backend.app.genie import provider_stream


async def main():
    messages = [{"role": "user", "content": "Call the get_test_value tool with value 7."}]
    tools = [{"type": "function", "function": {"name": "get_test_value", "description": "Return a test value",
                                                "parameters": {"type": "object", "properties": {"value": {"type": "integer"}}, "required": ["value"]}}}]
    names = []
    async for chunk in provider_stream(messages, tools):
        for call in (chunk.get("choices") or [{}])[0].get("delta", {}).get("tool_calls") or []:
            name = (call.get("function") or {}).get("name")
            if name:
                names.append(name)
    if "get_test_value" not in "".join(names):
        raise RuntimeError("Model did not request the test tool")
    print("Genuine Groq tool-call request observed")


if __name__ == "__main__":
    asyncio.run(main())
