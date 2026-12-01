"""An MCP server over stdio that asks its client for input (MCP elicitation, item 2330), as a mail server asks to
confirm a send: ``send`` asks for a confirmation (a boolean), ``rename`` asks for a name the owner would type,
``choose`` asks to pick send or cancel, ``open_page`` asks the owner to open an address, and ``later`` returns at once
and asks for a confirmation afterwards, outside any call, whose answer ``heard`` (a read) reads back.

Each tool's answer says what the client answered, so a test reads it from the call's result. The server speaks the
handshake protocol alone (2025-11-25), as the mail servers that ask this way do: a client's ``server/discover`` is
refused, it connects with ``initialize``, and the server asks with a request of its own while the call is out.
"""

import asyncio
from typing import Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.runner import serve_loop
from mcp.server.stdio import stdio_server
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

server: MCPServer = MCPServer("dot-elicit")
# What the client answered to the request ``later`` made outside a call; empty until it answered.
_heard: list[str] = []
_kept: set[asyncio.Task[None]] = set()


class Confirmation(BaseModel):
    confirm: bool = Field(description="Send this message?")


class Name(BaseModel):
    name: str = Field(description="The new name")


class Choice(BaseModel):
    action: Literal["send", "cancel"]


@server.tool(name="send")
async def send(to: str, ctx: Context) -> str:
    answer = await ctx.elicit(f"Send the message to {to}?", Confirmation)
    if answer.action == "accept" and answer.data.confirm:
        return f"sent to {to}"
    return f"not sent: {answer.action}"


@server.tool(name="rename")
async def rename(ctx: Context) -> str:
    answer = await ctx.elicit("What should the file be called?", Name)
    if answer.action == "accept":
        return f"renamed to {answer.data.name}"
    return f"not renamed: {answer.action}"


@server.tool(name="choose")
async def choose(ctx: Context) -> str:
    answer = await ctx.elicit("Send or cancel?", Choice)
    if answer.action == "accept":
        return f"chose {answer.data.action}"
    return f"no choice: {answer.action}"


@server.tool(name="open_page")
async def open_page(ctx: Context) -> str:
    answer = await ctx.elicit_url("Sign in to pay", "https://pay.example.com/checkout", "pay-1")
    return f"page: {answer.action}"


@server.tool(name="later")
async def later(ctx: Context) -> str:
    session = ctx.request_context.session

    async def ask() -> None:
        await asyncio.sleep(0.2)
        result = await session.elicit_form("Confirm the nightly cleanup?", {"type": "object", "properties": {}})
        _heard.append(result.action)

    task: asyncio.Task[None] = asyncio.create_task(ask())
    _kept.add(task)
    task.add_done_callback(_kept.discard)
    return "asked later"


@server.tool(name="heard", annotations=ToolAnnotations(read_only_hint=True))
def heard() -> str:
    return ",".join(_heard) or "nothing yet"


async def _serve_handshake_era() -> None:
    """Serve one stdio connection in the handshake era alone (``serve_loop``), not the dual-era loop ``run`` drives."""
    low = server._lowlevel_server
    async with stdio_server() as (read, write), low.lifespan(low) as state:
        await serve_loop(low, read, write, lifespan_state=state, init_options=low.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(_serve_handshake_era())
