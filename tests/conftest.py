"""Fixtures compartidos para los tests del SEO Agent."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest


# ============================================================
# MCP CallToolResult helpers
# ============================================================

def make_mcp_result(text: str, *, is_error: bool = False) -> MagicMock:
    """Crea un CallToolResult simulado de MCP con un text block."""
    result = MagicMock()
    result.isError = is_error
    block = MagicMock()
    block.text = text
    result.content = [block]
    return result


def make_mcp_result_non_json(text: str) -> MagicMock:
    """Crea un CallToolResult con texto no-JSON."""
    return make_mcp_result(text)


def make_mcp_result_no_text() -> MagicMock:
    """Crea un CallToolResult sin text blocks."""
    result = MagicMock()
    result.isError = False
    result.content = [MagicMock(spec=[])]  # objeto sin atributo .text
    return result


# ============================================================
# Mock MCP Clients
# ============================================================

@pytest.fixture
def mock_wigolo() -> AsyncMock:
    """Mock del WigoloClient con todas las tools como AsyncMock."""
    client = AsyncMock()
    client.search = AsyncMock()
    client.fetch = AsyncMock()
    client.extract = AsyncMock()
    client.crawl = AsyncMock()
    client.research = AsyncMock()
    client.find_similar = AsyncMock()
    return client


@pytest.fixture
def mock_treg() -> AsyncMock:
    """Mock del TregClient con call/balance como AsyncMock."""
    client = AsyncMock()
    client.call = AsyncMock(
        return_value={
            "status": 200,
            "cost_usd": 0.001,
            "body": {"output": {"rows": [{"keyword": "seo", "volume": 100}]}},
        }
    )
    client.balance = AsyncMock(return_value={"balance_usd": 1.0})
    return client
