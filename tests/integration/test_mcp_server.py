"""Drive the production ASGI app over real SSE, the way Genie does.

Calling the Python functions directly cannot catch a broken transport, a
wrong schema or an incompatible `mcp` release.
"""

import asyncio
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.sse import sse_client
from nutrition_tools import db, server

PHONE = "+5511900000001"


@pytest.fixture(scope="module")
def base_url(db_url):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    app = uvicorn.Server(
        uvicorn.Config(server.mcp.sse_app(), host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=app.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not app.started:
        assert time.monotonic() < deadline, "server did not start"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    app.should_exit = True
    app.force_exit = True
    thread.join(timeout=5)


def _run(base_url: str, scenario):
    async def go():
        async with sse_client(f"{base_url}/sse") as streams, ClientSession(*streams) as session:
            await session.initialize()
            return await scenario(session)

    return asyncio.run(go())


def test_tools_are_published_with_usable_schemas(base_url):
    async def scenario(session):
        return {tool.name: tool for tool in (await session.list_tools()).tools}

    tools = _run(base_url, scenario)
    assert len(tools) == 10
    assert all(tool.description for tool in tools.values())
    assert tools["save_user_profile"].inputSchema["properties"]["sex"]["enum"] == ["M", "F"]
    [item] = tools["save_meals"].inputSchema["$defs"].values()
    assert set(item["required"]) == {"food_name", "quantity_g"}


@pytest.mark.parametrize(
    ("tool", "args", "code"),
    [
        (
            "save_user_profile",
            {"weight_kg": 80, "height_cm": 180, "age": 30, "sex": "X", "goal": "lose"},
            "validation_error",
        ),
        ("save_meals", {"items": [{"food_name": "x", "quantity_g": 1}]}, "profile_not_found"),
        ("delete_meal", {"meal_id": 1}, "not_found"),
    ],
)
def test_error_codes_reach_the_client(base_url, tool, args, code):
    async def scenario(session):
        return await session.call_tool(tool, {"phone": PHONE, **args})

    result = _run(base_url, scenario)
    assert result.isError
    assert f"{code}: " in result.content[0].text


def test_healthz_reports_database_state(base_url):
    url = f"{base_url}/healthz"
    assert urllib.request.urlopen(url, timeout=5).status == 200
    db._pool.closeall()
    try:
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(url, timeout=5)
        assert error.value.code == 503
    finally:
        db.init_pool()
