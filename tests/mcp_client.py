"""MCP 왕복 시험: python tests/mcp_client.py http://127.0.0.1:8000/mcp"""
import asyncio, json, sys
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

async def main(url):
    async with streamablehttp_client(url) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            print("tools:", [t.name for t in tools.tools])
            res = await s.call_tool("analyze_pay", {"hourly_wage": 10320, "paid_amount": 433440,
                  "work_log": "11/2 22:00~06:00\n11/4 22:00~06:00\n11/6 22:00~06:00\n11/9 22:00~06:00\n11/11 22:00~06:00\n11/13 22:00~06:00"})
            d = json.loads(res.content[0].text)
            print([(x["경우"], x["차액"]) for x in d["results"]])
            res = await s.call_tool("check_severance", {"start_date": "2025-10-01", "end_date": "2026-11-30", "weekly_hours": 20, "hourly_wage": 10320})
            print(json.loads(res.content[0].text)["퇴직금"])

asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/mcp"))
