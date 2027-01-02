"""The tool text every MCP host reads must match the reviewed copy in tool_definitions.json.

A tool's description is its docstring, so a docstring edit changes what connected agents
are told. After an intended change, rewrite the file and review its diff:
    make tool-definitions
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from unittest.mock import patch

import orjson
from mcp.shared.memory import create_connected_server_and_client_session as connect

from argus import builders
from argus.config import Settings
from argus.mcp_server import build_mcp_server
from argus.tools.registry import ToolRegistry

LOCK: Path = Path(__file__).with_name("tool_definitions.json")


def _all_tools_enabled() -> Settings:
    return Settings(rag_enabled=True, exec_python_enabled=True)


async def served_definitions() -> list[dict[str, Any]]:
    with patch.object(builders, "get_settings", _all_tools_enabled):
        registry: ToolRegistry = builders.build_registry()
    async with connect(build_mcp_server(registry, expose_ask=True)) as client:
        listed = await client.list_tools()
    return [tool.model_dump(mode="json", exclude_none=True) for tool in listed.tools]


def reviewed_definitions() -> list[dict[str, Any]]:
    return orjson.loads(LOCK.read_bytes())


async def test_served_tool_definitions_match_the_reviewed_copy() -> None:
    served: dict[str, dict[str, Any]] = {t["name"]: t for t in await served_definitions()}
    reviewed: dict[str, dict[str, Any]] = {t["name"]: t for t in reviewed_definitions()}
    changed: list[str] = sorted(
        name for name in served.keys() | reviewed.keys() if served.get(name) != reviewed.get(name)
    )
    assert not changed, (
        f"tool definitions changed: {changed}. Agents will read the new text. "
        "If that is intended, run `make tool-definitions` and review the diff."
    )


if __name__ == "__main__":
    LOCK.write_bytes(
        orjson.dumps(
            asyncio.run(served_definitions()),
            option=orjson.OPT_INDENT_2 | orjson.OPT_APPEND_NEWLINE,
        )
    )
