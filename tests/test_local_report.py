"""Tests para SEO local (local pack, Maps, resenas, NAP) y reporte estructurado."""

from __future__ import annotations

import importlib.util
import io
import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pandas as pd
import pytest

from src.agent.orchestrator import ToolExecutor, _extract_result_sources
from src.ui.components import (
    build_report_metadata,
    export_to_excel,
    export_to_pdf,
)


def _local_pack_body() -> dict:
    return {
        "status": 200,
        "cost_usd": 0.0014,
        "body": {
            "output": {
                "results": [
                    {
                        "title": "Otra Agencia",
                        "rank_absolute": 1,
                        "rating": {"value": 4.5, "votes_count": 10},
                        "phone": "111",
                        "snippet": "Otra direccion",
                    },
                    {
                        "title": "DATABiQ",
                        "rank_absolute": 2,
                        "rating": {"value": 5.0, "votes_count": 7},
                        "phone": "318 7459649",
                        "snippet": "Cl. 77 #15-17, Bogota",
                        "cid": "123",
                    },
                ]
            },
            "raw": [],
        },
    }


def _maps_body() -> dict:
    return {
        "status": 200,
        "cost_usd": 0.0014,
        "body": {
            "output": {
                "places": [
                    {
                        "title": "Otra Agencia",
                        "place_id": "OTHER",
                        "address": "Calle 1",
                    },
                    {
                        "title": "DATABiQ SAS",
                        "place_id": "PLACE_DATABIQ",
                        "address": "Cl. 77 #15-17 Ofic 402, Bogota",
                        "phone": "+573187459649",
                        "rating": {"value": 4.9, "votes_count": 25},
                        "category": "Consultora",
                        "address_info": {"city": "Bogota"},
                    },
                ]
            },
            "raw": [],
        },
    }


def _reviews_body() -> dict:
    return {
        "status": 200,
        "cost_usd": 0.00014,
        "body": {
            "output": {
                "reviews": [
                    {
                        "author": {"name": "Ana"},
                        "date": "2026-12-01",
                        "rating": 5,
                        "text": "Excelente servicio",
                        "owner_reply": {"text": "Gracias"},
                    },
                    {
                        "author": {"name": "Luis"},
                        "date": "2026-11-20",
                        "rating": 1,
                        "text": "Malo",
                        "owner_reply": None,
                    },
                ]
            },
            "raw": [],
        },
    }


def _html_client(html: str):
    resp = MagicMock()
    resp.status_code = 200
    resp.text = html
    client = MagicMock()
    client.get = AsyncMock(return_value=resp)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    return client


class TestLocalSEO:
    @pytest.mark.asyncio
    async def test_local_pack_compacts_results(self, mock_wigolo, mock_treg):
        mock_treg.call = AsyncMock(return_value=_local_pack_body())
        executor = ToolExecutor(mock_wigolo, mock_treg)

        result = await executor.execute(
            "treg_local_pack",
            '{"keyword": "agencia BI Bogota", "country": "co", "language": "es"}',
            "c1",
        )

        parsed = json.loads(result.content)
        assert parsed["method"] == "measured"
        assert parsed["count"] == 2
        first = parsed["results"][0]
        assert first["position"] == 1
        assert first["rating"] == 4.5
        assert first["reviews"] == 10
        assert parsed["results"][1]["name"] == "DATABiQ"
        assert result.cost_usd == 0.0014

    @pytest.mark.asyncio
    async def test_local_audit_full_profile(self, mock_wigolo, mock_treg):
        def fake_call(endpoint_id, params, **kwargs):
            if endpoint_id == "treg.google.serp.local":
                return _local_pack_body()
            if endpoint_id == "treg.google.serp.maps":
                return _maps_body()
            if endpoint_id == "treg.google.maps.reviews":
                return _reviews_body()
            raise AssertionError(f"endpoint inesperado: {endpoint_id}")

        mock_treg.call = AsyncMock(side_effect=fake_call)
        executor = ToolExecutor(mock_wigolo, mock_treg)
        html = (
            "<html><title>DATABiQ</title><body>"
            "Servicios BI. Telefono: +57 318 745 9649. "
            "Direccion: Cl. 77 #15-17 Ofic 402, Bogota.</body></html>"
        )

        with patch(
            "src.agent.local_tools.httpx.AsyncClient",
            return_value=_html_client(html),
        ):
            result = await executor.execute(
                "seo_local_audit",
                '{"business": "DATABiQ", "keyword": "agencia BI Bogota", '
                '"location": "Bogota", "website": "https://databiq.com", '
                '"country": "co", "language": "es"}',
                "c1",
            )

        parsed = json.loads(result.content)
        assert parsed["method"] == "measured"
        assert parsed["local_pack_position"] == 2
        assert parsed["maps_place"]["name"] == "DATABiQ SAS"
        assert parsed["maps_place"]["place_id"] == "PLACE_DATABIQ"
        assert parsed["maps_place"]["rating"] == 4.9
        assert parsed["maps_place"]["reviews_count"] == 25
        assert parsed["reviews"]["sample_size"] == 2
        assert parsed["reviews"]["average_sample"] == 3.0
        assert parsed["reviews"]["negative_sample"] == 1
        assert parsed["reviews"]["with_owner_reply"] == 1
        assert parsed["nap"]["name_on_site"] is True
        assert parsed["nap"]["phone_on_site"] is True
        assert parsed["nap"]["address_on_site"] is True
        assert parsed["nap"]["score"] == 100
        assert "https://databiq.com" in parsed["sources"]
        assert (
            "https://www.google.com/maps/place/?q=place_id:PLACE_DATABIQ"
            in parsed["sources"]
        )
        assert result.cost_usd == 0.00294

    @pytest.mark.asyncio
    async def test_local_audit_handles_missing_site(self, mock_wigolo, mock_treg):
        def fake_call(endpoint_id, params, **kwargs):
            if endpoint_id == "treg.google.serp.local":
                return _local_pack_body()
            if endpoint_id == "treg.google.serp.maps":
                body = _maps_body()
                body["body"]["output"]["places"][1].pop("url", None)
                return body
            return _reviews_body()

        mock_treg.call = AsyncMock(side_effect=fake_call)
        executor = ToolExecutor(mock_wigolo, mock_treg)

        result = await executor.execute(
            "seo_local_audit",
            '{"business": "DATABiQ", "keyword": "agencia BI Bogota", "country": "co", "language": "es"}',
            "c1",
        )

        parsed = json.loads(result.content)
        assert parsed["nap"] is None
        assert parsed["local_pack_position"] == 2

    @pytest.mark.asyncio
    async def test_local_audit_does_not_pick_unrelated_place(
        self, mock_wigolo, mock_treg
    ):
        def fake_call(endpoint_id, params, **kwargs):
            if endpoint_id == "treg.google.serp.local":
                return _local_pack_body()
            if endpoint_id == "treg.google.serp.maps":
                body = _maps_body()
                body["body"]["output"]["places"] = [
                    {
                        "title": "data",
                        "place_id": "WRONG",
                        "address": "Otra direccion",
                    }
                ]
                return body
            return _reviews_body()

        mock_treg.call = AsyncMock(side_effect=fake_call)
        executor = ToolExecutor(mock_wigolo, mock_treg)

        result = await executor.execute(
            "seo_local_audit",
            '{"business": "DATABiQ", "country": "co", "language": "es"}',
            "c1",
        )

        parsed = json.loads(result.content)
        assert parsed["maps_place"] is None
        assert parsed["reviews"] == {}


class TestReportMetadata:
    def test_build_report_metadata_aggregates_cost_and_sources(self):
        tools_log = [
            {
                "name": "treg_keywords",
                "arguments": '{"keywords": ["seo", "bi"], "country": "co"}',
                "cost_usd": 0.003,
                "sources": ["https://fuente1.com", "https://fuente2.com"],
            },
            {
                "name": "wigolo_fetch",
                "arguments": '{"url": "https://databiq.com", "format": "markdown"}',
                "cost_usd": 0.0,
                "sources": ["https://fuente1.com"],
            },
        ]

        meta = build_report_metadata(tools_log)

        assert meta["total_tools"] == 2
        assert meta["costo_usd"] == 0.003
        assert meta["herramientas"][0]["herramienta"] == "treg_keywords"
        assert "keywords=seo, bi" in meta["herramientas"][0]["argumentos"]
        assert "https://databiq.com" in meta["fuentes"]
        assert meta["fuentes"].count("https://fuente1.com") == 1
        assert "treg" in meta["metodologia"]

    def test_excel_contains_structured_sheets(self):
        tools_log = [
            {
                "name": "seo_local_audit",
                "arguments": '{"business": "DATABiQ", "website": "https://databiq.com"}',
                "cost_usd": 0.00294,
                "sources": ["https://www.google.com/maps/place/?q=place_id:X"],
            }
        ]

        report = "## Análisis\nContenido\n\n### Plan\n- Punto uno\n- Punto dos"
        xlsx = export_to_excel(report, "audita local", tools_log=tools_log)

        book = pd.ExcelFile(io.BytesIO(xlsx))
        assert "Analisis SEO" in book.sheet_names
        assert "Metodologia" in book.sheet_names
        assert "Fuentes" in book.sheet_names
        assert "URLs fuente" in book.sheet_names
        analysis_df = book.parse("Analisis SEO")
        # Cada linea del informe queda en una fila (texto completo, sin truncar).
        assert len(analysis_df) == len(report.splitlines())
        assert analysis_df["Contenido"].fillna("").tolist() == report.splitlines()
        sources_df = book.parse("Fuentes")
        assert sources_df.iloc[0]["Herramienta"] == "seo_local_audit"
        assert sources_df.iloc[0]["Costo USD"] == pytest.approx(0.00294)

    @pytest.mark.skipif(
        not os.path.exists("C:/Windows/Fonts/segoeui.ttf")
        or importlib.util.find_spec("fpdf") is None,
        reason="Requiere fuentes Unicode de Windows y fpdf2 instalado",
    )
    def test_pdf_includes_metadata_section(self):
        tools_log = [
            {
                "name": "treg_serp",
                "arguments": '{"keyword": "seo", "country": "co"}',
                "cost_usd": 0.00048,
                "sources": ["https://example.com/resultado"],
            }
        ]

        pdf = export_to_pdf("## Resumen\nTexto de prueba", "consulta", tools_log=tools_log)

        assert pdf.startswith(b"%PDF")
        assert len(pdf) > 1000


class TestResultSources:
    def test_extracts_nested_sources_and_urls(self):
        content = json.dumps(
            {
                "url": "https://example.com",
                "platforms": {
                    "chatgpt": {"sources": ["https://source.ai/1"]},
                },
                "results": [{"url": "https://serp.com/1"}],
            }
        )

        sources = _extract_result_sources(content)

        assert "https://example.com" in sources
        assert "https://source.ai/1" in sources
        assert "https://serp.com/1" in sources
