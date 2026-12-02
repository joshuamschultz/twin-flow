"""Talk to the twinflow MCP server over stdio, the way an agent does.

Usage: python mcp_demo.py WORKSPACE_FOLDER
Run it from the folder that holds `examples/`.
"""

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def call(session: ClientSession, tool: str, arguments: dict) -> dict:
    result = await session.call_tool(tool, arguments)
    return json.loads(result.content[0].text)


async def main(workspace: str) -> None:
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "twinflow.mcp.server", "--workspace-root", workspace, "--caller-id", "demo"],
    )
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = (await session.list_tools()).tools
        print(f"{len(tools)} tools. First five: {[tool.name for tool in tools[:5]]}")

        loaded = await call(session, "load_example", {"name": "cnc-shop"})
        scenario_id = loaded["id"]
        print("loaded scenario:", scenario_id)

        job = await call(
            session, "evaluate", {"scenario_id": scenario_id, "request_key": "demo-1", "reps": 5}
        )
        job_id = job["id"]
        while job["status"] in ("queued", "running"):
            await asyncio.sleep(1)
            job = await call(session, "get_job", {"job_id": job_id})
        print("job", job["status"])
        print("metrics:", job["result"]["metrics"])


asyncio.run(main(sys.argv[1]))
