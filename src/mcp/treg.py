"""Cliente MCP para treg — datos SEO medidos pay-per-call.

No sustituye a Wigolo: solo se usa cuando se necesita un dato que la web
no expone directamente (volumen de busqueda, backlinks, trafico, SERP).
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client

from mcp import ClientSession, StdioServerParameters
from src.mcp.clients import _parse_tool_result
from src.utils.config import config

logger = logging.getLogger(__name__)


@asynccontextmanager
async def treg_session() -> AsyncIterator[ClientSession]:
    """Conecta al servidor MCP de treg (HTTP si TREG_MCP_URL, si no stdio)."""
    treg = config.treg
    if treg.mcp_url:
        if "treg.to" in treg.mcp_url and not treg.token:
            raise RuntimeError(
                "TREG_TOKEN requerido para conectar al MCP de treg "
                "(Authorization: Bearer). Ejecuta `treg login` o define el token en .env"
            )
        headers = (
            {"Authorization": f"Bearer {treg.token}"} if treg.token else None
        )
        async with streamablehttp_client(
            treg.mcp_url, headers=headers
        ) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                logger.info("treg MCP conectado (HTTP)")
                yield session
        return

    if not treg.command:
        raise RuntimeError(
            "treg MCP no configurado: define TREG_MCP_URL o "
            "TREG_MCP_COMMAND/TREG_MCP_ARGS en .env"
        )

    params = StdioServerParameters(command=treg.command, args=treg.args)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            logger.info("treg MCP conectado (stdio)")
            yield session


class TregClient:
    """Wrapper minimo sobre las tools MCP `call` y `balance` de treg."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session

    async def call(
        self,
        endpoint_id: str,
        params: dict[str, Any] | None = None,
        *,
        max_cost_usd: float | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Ejecuta un endpoint del catalogo treg y devuelve la respuesta cruda.

        La respuesta incluye `cost_usd` y `body` (payload del proveedor).
        """
        args: dict[str, Any] = {"endpoint_id": endpoint_id, "params": params or {}}
        if max_cost_usd is not None:
            args["max_cost_usd"] = max_cost_usd
        if idempotency_key:
            args["idempotency_key"] = idempotency_key
        result = await self._session.call_tool("call", args)
        return _parse_tool_result(result)

    async def balance(self) -> dict[str, Any]:
        """Saldo prepago disponible del equipo."""
        result = await self._session.call_tool("balance", {})
        return _parse_tool_result(result)
