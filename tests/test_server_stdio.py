"""Teste de fumaça: sobe o servidor via stdio e exercita o protocolo MCP."""

from __future__ import annotations

import json
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED_TOOLS = {
    "listar_blueprints",
    "detalhar_blueprint",
    "gerar_blueprint",
    "auditar_entrega",
}


async def _smoke() -> None:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "mcp_devops_iox.server"]
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            assert {t.name for t in tools.tools} == EXPECTED_TOOLS

            prompts = await session.list_prompts()
            assert "grill_me_arquitetura" in {p.name for p in prompts.prompts}

            resources = await session.list_resources()
            assert "governanca://regras" in {str(r.uri) for r in resources.resources}

            res = await session.read_resource("governanca://regras")
            assert res.contents and res.contents[0].text.strip()

            prompt = await session.get_prompt(
                "grill_me_arquitetura",
                {"orgao": "OrgaoTeste", "sistema": "SistemaTeste"},
            )
            text = "".join(
                m.content.text
                for m in prompt.messages
                if getattr(m.content, "type", None) == "text"
            )
            assert "OrgaoTeste" in text and "SistemaTeste" in text

            result = await session.call_tool("listar_blueprints", {})
            assert not result.isError
            payload = result.structuredContent
            if payload is None:
                payload = json.loads(result.content[0].text)
            caminhos = [b["caminho"] for b in payload["blueprints"]]
            assert "aws/landing-zone/padrao" in caminhos


def test_server_stdio_smoke() -> None:
    async def run() -> None:
        with anyio.fail_after(60):
            await _smoke()

    anyio.run(run)
