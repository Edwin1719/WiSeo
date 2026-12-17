"""Tests para Store SQLite y tools locales (rank tracking + on-page audit)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.agent.orchestrator import ToolExecutor
from src.utils.store import Store


def _ts(days_ago: float = 0) -> str:
    return (
        datetime.now(timezone.utc) - timedelta(days=days_ago)
    ).isoformat()


def _serp_result(domain: str | None, position: int | None) -> dict:
    results = [
        {"domain": "other.com", "position": 1, "url": "https://other.com/a"}
    ]
    if domain:
        results.append(
            {
                "domain": domain,
                "position": position,
                "url": f"https://{domain}/",
            }
        )
    return {
        "status": 200,
        "cost_usd": 0.00048,
        "body": {"output": {"results": results}},
    }


def _audit_body(score: float) -> dict:
    return {
        "status": 200,
        "cost_usd": 0.00015,
        "body": {
            "tasks": [
                {
                    "result": [
                        {
                            "items": [
                                {
                                    "url": "https://example.com/",
                                    "status_code": 200,
                                    "onpage_score": score,
                                    "meta": {
                                        "title": "Example",
                                        "description": "Desc",
                                        "canonical": "https://example.com/",
                                        "title_length": 7,
                                        "description_length": 4,
                                        "htags": {
                                            "h1": ["Hola"],
                                            "h2": ["Sub1", "Sub2"],
                                        },
                                        "internal_links_count": 5,
                                        "external_links_count": 2,
                                        "images_count": 3,
                                    },
                                    "content": {
                                        "plain_text_word_count": 450,
                                        "flesch_kincaid_readability_index": 60.0,
                                    },
                                    "page_timing": {
                                        "largest_contentful_paint": 1200,
                                        "time_to_interactive": 2000,
                                    },
                                    "checks": {
                                        "no_title": False,
                                        "missing_h1": False,
                                        "long_title": True,
                                    },
                                }
                            ]
                        }
                    ]
                }
            ]
        },
    }


HTML = """
<html><head>
<link rel="alternate" hreflang="es" href="https://example.com/es/" />
<link rel="alternate" hreflang="en" href="https://example.com/en/" />
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"Article","author":{"@type":"Organization"}}
</script>
<script type="application/ld+json">{not valid json</script>
</head><body></body></html>
"""


def _mock_html_client():
    resp = MagicMock()
    resp.status_code = 200
    resp.text = HTML
    client = MagicMock()
    client.get = AsyncMock(return_value=resp)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    return client


class TestStore:
    def test_track_keywords_idempotent(self, tmp_path):
        store = Store(tmp_path / "wiseo.db")
        store.track_keywords("demo", ["seo", "bi", "seo"])
        store.track_keywords("demo", ["bi", "analitica"])

        assert set(store.tracked_keywords("demo")) == {"seo", "bi", "analitica"}

    def test_rank_history_filters_by_days(self, tmp_path):
        store = Store(tmp_path / "wiseo.db")
        store.save_rank_snapshot("p", "seo", "example.com", 5, checked_at=_ts(40))
        store.save_rank_snapshot("p", "seo", "example.com", 3, checked_at=_ts(2))
        store.save_rank_snapshot("p", "seo", "example.com", 2, checked_at=_ts(0))

        rows = store.rank_history("p", days=30)["seo"]
        assert [r["position"] for r in rows] == [3, 2]

    def test_latest_audit_returns_last_payload(self, tmp_path):
        store = Store(tmp_path / "wiseo.db")
        store.save_audit_snapshot("p", "https://x.com", {"score": 50}, checked_at=_ts(1))
        store.save_audit_snapshot("p", "https://x.com", {"score": 80}, checked_at=_ts(0))

        latest = store.latest_audit("p", "https://x.com")
        assert latest is not None
        assert latest["payload"] == {"score": 80}


class TestLocalTools:
    @pytest.mark.asyncio
    async def test_track_keywords_saves_position_and_cost(
        self, mock_wigolo, mock_treg, tmp_path
    ):
        mock_treg.call = AsyncMock(
            return_value=_serp_result("www.example.com", 3)
        )
        store = Store(tmp_path / "wiseo.db")
        executor = ToolExecutor(mock_wigolo, mock_treg, store=store)

        result = await executor.execute(
            "seo_track_keywords",
            '{"project": "demo", "domain": "example.com", "keywords": ["seo"]}',
            "call_1",
        )

        parsed = json.loads(result.content)
        assert parsed["snapshots"]["seo"]["position"] == 3
        assert parsed["domain"] == "example.com"
        assert result.cost_usd == 0.00048
        assert store.rank_history("demo")["seo"][0]["position"] == 3

    @pytest.mark.asyncio
    async def test_track_keywords_not_found_stores_none(
        self, mock_wigolo, mock_treg, tmp_path
    ):
        mock_treg.call = AsyncMock(return_value=_serp_result(None, None))
        store = Store(tmp_path / "wiseo.db")
        executor = ToolExecutor(mock_wigolo, mock_treg, store=store)

        result = await executor.execute(
            "seo_track_keywords",
            '{"project": "demo", "domain": "example.com", "keywords": ["seo"]}',
            "call_1",
        )

        parsed = json.loads(result.content)
        assert parsed["snapshots"]["seo"]["position"] is None
        assert store.rank_history("demo")["seo"][0]["position"] is None

    @pytest.mark.asyncio
    async def test_rank_history_computes_delta(
        self, mock_wigolo, mock_treg, tmp_path
    ):
        store = Store(tmp_path / "wiseo.db")
        store.save_rank_snapshot("p", "seo", "example.com", 8, checked_at=_ts(3))
        store.save_rank_snapshot("p", "seo", "example.com", 2, checked_at=_ts(0))
        executor = ToolExecutor(mock_wigolo, mock_treg, store=store)

        result = await executor.execute(
            "seo_rank_history", '{"project": "p", "days": 30}', "call_1"
        )

        parsed = json.loads(result.content)
        assert parsed["summary"]["seo"]["first"] == 8
        assert parsed["summary"]["seo"]["latest"] == 2
        assert parsed["summary"]["seo"]["delta"] == 6
        assert result.cost_usd == 0.0
        mock_treg.call.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_onpage_audit_extracts_extras_and_drift(
        self, mock_wigolo, mock_treg, tmp_path
    ):
        mock_treg.call = AsyncMock(side_effect=[_audit_body(92.3), _audit_body(80.0)])
        store = Store(tmp_path / "wiseo.db")
        executor = ToolExecutor(mock_wigolo, mock_treg, store=store)

        with patch(
            "src.agent.local_tools.httpx.AsyncClient",
            return_value=_mock_html_client(),
        ):
            first = await executor.execute(
                "seo_onpage_audit", '{"project": "p", "url": "example.com"}', "c1"
            )
            second = await executor.execute(
                "seo_onpage_audit", '{"project": "p", "url": "https://example.com/"}', "c2"
            )

        one = json.loads(first.content)
        assert one["onpage_score"] == 92.3
        assert one["h1_count"] == 1
        assert one["h2_count"] == 2
        assert one["checks_failed"] == ["long_title"]
        assert one["checks_total"] == 3
        assert one["jsonld_types"] == ["Article", "Organization"]
        assert one["jsonld_invalid"] == 1
        assert [h["hreflang"] for h in one["hreflang"]] == ["es", "en"]
        assert one["stored"] is True
        assert one["drift"] == {}
        assert first.cost_usd == 0.00015

        two = json.loads(second.content)
        assert two["drift"]["onpage_score"] == {"before": 92.3, "after": 80.0}

    @pytest.mark.asyncio
    async def test_onpage_audit_html_error_still_returns_audit(
        self, mock_wigolo, mock_treg, tmp_path
    ):
        mock_treg.call = AsyncMock(return_value=_audit_body(70.0))
        store = Store(tmp_path / "wiseo.db")
        executor = ToolExecutor(mock_wigolo, mock_treg, store=store)

        with patch(
            "src.agent.local_tools.httpx.AsyncClient",
            side_effect=Exception("red caida"),
        ):
            result = await executor.execute(
                "seo_onpage_audit", '{"url": "https://example.com"}', "c1"
            )

        parsed = json.loads(result.content)
        assert parsed["onpage_score"] == 70.0
        assert parsed["html_error"] == "red caida"
