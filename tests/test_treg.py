"""Tests para src.mcp.treg y src.agent.treg_tools — cliente, tope y dispatch."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.agent.orchestrator import ToolExecutor
from src.agent.treg_tools import TregToolset
from src.mcp.treg import TregClient


def _mcp_result(payload: dict) -> MagicMock:
    result = MagicMock()
    result.isError = False
    block = MagicMock()
    block.text = json.dumps(payload)
    result.content = [block]
    return result


class TestTregClient:
    @pytest.mark.asyncio
    async def test_call_forwards_endpoint_and_cap(self):
        session = MagicMock()
        session.call_tool = AsyncMock(
            return_value=_mcp_result(
                {"status": 200, "cost_usd": 0.0005, "body": {"output": {"rows": []}}}
            )
        )
        client = TregClient(session)

        raw = await client.call(
            "treg.google.serp.organic",
            {"q": "seo", "country": "co"},
            max_cost_usd=0.01,
        )

        session.call_tool.assert_awaited_once_with(
            "call",
            {
                "endpoint_id": "treg.google.serp.organic",
                "params": {"q": "seo", "country": "co"},
                "max_cost_usd": 0.01,
            },
        )
        assert raw["cost_usd"] == 0.0005

    @pytest.mark.asyncio
    async def test_balance_calls_balance_tool(self):
        session = MagicMock()
        session.call_tool = AsyncMock(
            return_value=_mcp_result({"balance_usd": 0.97})
        )
        client = TregClient(session)

        assert await client.balance() == {"balance_usd": 0.97}
        session.call_tool.assert_awaited_once_with("balance", {})

    @pytest.mark.asyncio
    async def test_error_result_raises(self):
        session = MagicMock()
        result = MagicMock()
        result.isError = True
        result.content = []
        session.call_tool = AsyncMock(return_value=result)
        client = TregClient(session)

        with pytest.raises(RuntimeError, match="MCP tool error"):
            await client.call("treg.google.serp.organic", {"q": "x"})


class TestTregToolset:
    @pytest.mark.asyncio
    async def test_without_client_returns_error(self):
        toolset = TregToolset(None, budget_usd=0.05)
        out = await toolset.keywords(["seo"])
        assert "error" in out

    @pytest.mark.asyncio
    async def test_keywords_maps_to_routed_endpoint(self, mock_treg):
        toolset = TregToolset(mock_treg, budget_usd=0.05)
        out = await toolset.keywords(["seo", "bi"], country="co", language="es")

        mock_treg.call.assert_awaited_once()
        endpoint = mock_treg.call.await_args.args[0]
        params = mock_treg.call.await_args.args[1]
        assert endpoint == "treg.google.keywords.volume"
        assert params == {
            "keywords": ["seo", "bi"],
            "country": "co",
            "language": "es",
        }
        assert out == {"output": {"rows": [{"keyword": "seo", "volume": 100}]}}
        assert toolset.last_cost == 0.001

    @pytest.mark.asyncio
    async def test_budget_cap_blocks_extra_calls(self, mock_treg):
        mock_treg.call = AsyncMock(
            return_value={"status": 200, "cost_usd": 0.05, "body": {"output": {}}}
        )
        toolset = TregToolset(mock_treg, budget_usd=0.05)

        first = await toolset.serp("a")
        blocked = await toolset.serp("b")

        assert "output" in first
        assert "error" in blocked
        assert mock_treg.call.await_count == 1

    @pytest.mark.asyncio
    async def test_call_cap_is_min_of_tool_cap_and_remaining(self, mock_treg):
        mock_treg.call = AsyncMock(
            side_effect=[
                {"status": 200, "cost_usd": 0.045, "body": {"output": {}}},
                {"status": 200, "cost_usd": 0.0, "body": {"output": {}}},
            ]
        )
        toolset = TregToolset(mock_treg, budget_usd=0.05)

        await toolset.backlinks_summary("example.com")
        await toolset.backlinks_summary("example.com")

        second_call = mock_treg.call.await_args_list[1]
        assert second_call.kwargs["max_cost_usd"] == 0.005

    @pytest.mark.asyncio
    async def test_start_query_resets_budget(self, mock_treg):
        mock_treg.call = AsyncMock(
            return_value={"status": 200, "cost_usd": 0.05, "body": {"output": {"ok": 1}}}
        )
        toolset = TregToolset(mock_treg, budget_usd=0.05)

        await toolset.backlinks_summary("example.com")
        blocked = await toolset.backlinks_summary("example.com")
        assert "error" in blocked

        toolset.start_query()
        assert toolset.spent == 0.0
        ok = await toolset.backlinks_summary("example.com")
        assert ok == {"output": {"ok": 1}}

    @pytest.mark.asyncio
    async def test_treg_error_payload_is_reported(self, mock_treg):
        mock_treg.call = AsyncMock(
            return_value={"status": 402, "error": "max_cost_usd exceeded", "cost_usd": 0}
        )
        toolset = TregToolset(mock_treg, budget_usd=0.05)
        out = await toolset.serp("seo")
        assert "error" in out

    @pytest.mark.asyncio
    async def test_limit_and_keyword_clamps(self, mock_treg):
        toolset = TregToolset(mock_treg, budget_usd=0.05)
        await toolset.backlinks_profile("example.com", limit=500)
        params = mock_treg.call.await_args.args[1]
        assert params["limit"] == 50

        await toolset.keywords([f"k{i}" for i in range(20)])
        params = mock_treg.call.await_args.args[1]
        assert len(params["keywords"]) == 10


class TestToolExecutorTreg:
    @pytest.mark.asyncio
    async def test_executor_reports_cost_in_tool_result(self, mock_wigolo, mock_treg):
        executor = ToolExecutor(mock_wigolo, mock_treg)
        result = await executor.execute(
            "treg_keywords", '{"keywords": ["seo"]}', "call_1"
        )
        parsed = json.loads(result.content)
        assert "output" in parsed
        assert result.cost_usd == 0.001

    @pytest.mark.asyncio
    async def test_executor_without_treg_degrades_gracefully(
        self, mock_wigolo
    ):
        executor = ToolExecutor(mock_wigolo, None)
        result = await executor.execute(
            "treg_serp", '{"keyword": "seo"}', "call_1"
        )
        parsed = json.loads(result.content)
        assert "error" in parsed
        assert result.cost_usd == 0.0


def _geo_fake_call(answers: dict[str, str]):
    """Devuelve un side_effect para mock_treg.call segun el endpoint."""

    def _fake(endpoint_id: str, params: dict, **kwargs):
        if endpoint_id == "litescrape.google.serp.ai_overview":
            return {
                "status": 200,
                "cost_usd": 0.00015,
                "body": {
                    "search_metadata": {"ai_overview_state": "not_served"},
                    "ai_overview": None,
                },
            }
        provider = {
            "treg.ai-search.chatgpt.scrape": "chatgpt",
            "treg.ai-search.gemini.scrape": "gemini",
            "cloro.bing.serp.ai_mode": "copilot_bing",
            "perplexity.web.answer.fast": "perplexity",
        }[endpoint_id]
        text = answers.get(provider, "")
        return {
            "status": 200,
            "cost_usd": 0.002,
            "body": {
                "output": {
                    "answer": text,
                    "sources": [f"https://example.com/{provider}"],
                },
                "raw": {},
            },
        }

    return _fake


class TestTregGeo:
    @pytest.mark.asyncio
    async def test_ai_citations_measures_platforms(self, mock_treg):
        mock_treg.call = AsyncMock(
            side_effect=_geo_fake_call(
                {
                    "chatgpt": "Databiq es una gran agencia de BI.",
                    "gemini": "Otra empresa distinta.",
                }
            )
        )
        toolset = TregToolset(mock_treg, budget_usd=0.05)

        out = await toolset.ai_citations(
            "Databiq", keywords=["business intelligence"], country="co", language="es"
        )

        assert out["method"] == "measured"
        assert out["platforms_total"] == 5
        assert out["platforms"]["chatgpt"]["cited"] is True
        assert out["platforms"]["chatgpt"]["confidence"] == "high"
        assert out["platforms"]["gemini"]["cited"] is False
        assert out["platforms"]["google_ai_overview"]["cited"] is False
        assert out["citation_score"] == 20
        assert out["platforms_cited"] == 1
        assert mock_treg.call.await_count == 5

    @pytest.mark.asyncio
    async def test_ai_overview_returns_sources(self, mock_treg):
        mock_treg.call = AsyncMock(
            return_value={
                "status": 200,
                "cost_usd": 0.00015,
                "body": {
                    "search_metadata": {"ai_overview_state": "served"},
                    "ai_overview": {
                        "text": "AI overview text",
                        "references": [{"url": "https://example.com/fuente"}],
                    },
                },
            }
        )
        toolset = TregToolset(mock_treg, budget_usd=0.05)

        out = await toolset.ai_overview("beneficios seo", country="co", language="es")

        assert out["has_ai_overview"] is True
        assert out["sources"] == ["https://example.com/fuente"]
        assert out["method"] == "measured"

    @pytest.mark.asyncio
    async def test_ai_overview_not_served_is_free(self, mock_treg):
        mock_treg.call = AsyncMock(
            return_value={
                "status": 200,
                "cost_usd": 0.0,
                "body": {
                    "search_metadata": {"ai_overview_state": "not_served"},
                    "ai_overview": None,
                },
            }
        )
        toolset = TregToolset(mock_treg, budget_usd=0.05)

        out = await toolset.ai_overview("keyword sin overview")

        assert out["has_ai_overview"] is False
        assert out["state"] == "not_served"
        assert toolset.spent == 0.0

    @pytest.mark.asyncio
    async def test_share_of_voice_counts_brands(self, mock_treg):
        mock_treg.call = AsyncMock(
            side_effect=_geo_fake_call(
                {
                    "chatgpt": "Databiq y Google Cloud destacan.",
                    "gemini": "Recomiendo Databiq.",
                    "copilot_bing": "IBM es fuerte.",
                    "perplexity": "Google Cloud aparece aqui.",
                }
            )
        )
        toolset = TregToolset(mock_treg, budget_usd=0.05)

        out = await toolset.share_of_voice(
            "Databiq",
            ["Google Cloud", "IBM"],
            keywords=["business intelligence"],
            country="co",
            language="es",
        )

        assert out["method"] == "measured"
        assert out["leader"] == "Databiq"
        assert out["share_of_voice"]["Databiq"] == 40.0
        assert out["share_of_voice"]["Google Cloud"] == 40.0
        assert out["share_of_voice"]["IBM"] == 20.0

    @pytest.mark.asyncio
    async def test_geo_budget_partial_runs_affordable_engines(self, mock_treg):
        mock_treg.call = AsyncMock(
            side_effect=_geo_fake_call(
                {"chatgpt": "Databiq es una gran agencia de BI."}
            )
        )
        toolset = TregToolset(mock_treg, budget_usd=0.01)

        out = await toolset.ai_citations("Databiq")

        # Con $0.01 entran chatgpt ($0.005) + gemini ($0.005).
        assert mock_treg.call.await_count == 2
        assert out["platforms_measured"] == 2
        assert out["partial"] is True
        assert out["platforms_skipped"] == [
            "copilot_bing",
            "perplexity",
            "google_ai_overview",
        ]
        assert out["platforms"]["chatgpt"]["cited"] is True
        assert out["platforms"]["perplexity"]["status"] == "skipped_budget"
        assert out["citation_score"] == 50

    @pytest.mark.asyncio
    async def test_geo_budget_too_small_skips_all_calls(self, mock_treg):
        toolset = TregToolset(mock_treg, budget_usd=0.0005)

        out = await toolset.ai_citations("Databiq")

        assert "error" in out
        assert "Presupuesto" in out["error"]
        mock_treg.call.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_share_of_voice_partial_budget_excludes_skipped(self, mock_treg):
        mock_treg.call = AsyncMock(
            side_effect=_geo_fake_call(
                {
                    "chatgpt": "Databiq y Google Cloud destacan.",
                    "gemini": "Recomiendo Databiq.",
                }
            )
        )
        toolset = TregToolset(mock_treg, budget_usd=0.01)

        out = await toolset.share_of_voice(
            "Databiq", ["Google Cloud"], keywords=["business intelligence"]
        )

        assert mock_treg.call.await_count == 2
        assert out["partial"] is True
        assert out["platforms_measured"] == 2
        assert out["platforms_skipped"][0] == "copilot_bing"
        # Solo cuentan los motores medidos (2 menciones vs 1 = 3 total).
        assert out["share_of_voice"]["Databiq"] == 66.7
        assert out["share_of_voice"]["Google Cloud"] == 33.3
        assert out["leader"] == "Databiq"

    @pytest.mark.asyncio
    async def test_ai_citations_excludes_failed_engine_from_score(self, mock_treg):
        def _fake(endpoint_id: str, params: dict, **kwargs):
            if endpoint_id == "perplexity.web.answer.fast":
                return {"status": 500, "error": "timeout", "cost_usd": 0.0}
            if endpoint_id == "litescrape.google.serp.ai_overview":
                return {
                    "status": 200,
                    "cost_usd": 0.00015,
                    "body": {
                        "search_metadata": {"ai_overview_state": "not_served"},
                        "ai_overview": None,
                    },
                }
            provider = {
                "treg.ai-search.chatgpt.scrape": "chatgpt",
                "treg.ai-search.gemini.scrape": "gemini",
                "cloro.bing.serp.ai_mode": "copilot_bing",
            }[endpoint_id]
            text = "Databiq es una gran agencia." if provider == "chatgpt" else "Otra empresa."
            return {
                "status": 200,
                "cost_usd": 0.002,
                "body": {
                    "output": {
                        "answer": text,
                        "sources": [f"https://example.com/{provider}"],
                    },
                    "raw": {},
                },
            }

        mock_treg.call = AsyncMock(side_effect=_fake)
        toolset = TregToolset(mock_treg, budget_usd=0.05)

        out = await toolset.ai_citations(
            "Databiq",
            keywords=["business intelligence"],
            country="co",
            language="es",
        )

        assert out["platforms_measured"] == 4
        assert out["platforms_failed"] == ["perplexity"]
        assert out["citation_score"] == 25
        assert out["partial"] is True
        assert out["platforms"]["perplexity"]["cited"] is None
        assert out["platforms"]["perplexity"]["status"] == "measurement_failed"

    @pytest.mark.asyncio
    async def test_executor_reports_sum_of_parallel_costs(
        self, mock_wigolo, mock_treg
    ):
        mock_treg.call = AsyncMock(
            return_value={
                "status": 200,
                "cost_usd": 0.001,
                "body": {"output": {"answer": "databiq"}},
            }
        )
        executor = ToolExecutor(mock_wigolo, mock_treg)

        result = await executor.execute(
            "treg_ai_citations", '{"brand": "Databiq"}', "call_1"
        )

        assert result.cost_usd == 0.005
