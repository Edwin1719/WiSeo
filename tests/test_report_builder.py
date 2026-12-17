"""Tests del entregable estructurado (MVP vendible) y validaciones de calidad."""

from __future__ import annotations

import io
import json
from unittest.mock import AsyncMock

import pandas as pd
import pytest

from src.agent.orchestrator import ToolExecutor
from src.ui.business_impact import build_impact_model
from src.ui.components import export_to_excel, export_to_pdf
from src.ui.report_builder import (
    append_cost_section,
    build_executive_summary,
    build_report_sheets,
)
from src.ui.snippet_guard import build_snippet_review


def _tools_log() -> list[dict]:
    return [
        {
            "name": "pagespeed_analyze",
            "arguments": '{"url": "https://nike.com.co", "strategy": "mobile"}',
            "cost_usd": 0.0,
            "sources": [],
            "result": {
                "url": "https://nike.com.co",
                "strategy": "mobile",
                "score": 8,
                "lcp": "10.3 s",
                "cls": "1.498",
                "inp": None,
                "ttfb": "40 ms",
                "fcp": "2.7 s",
                "si": "17.2 s",
                "lighthouse_version": "13.8.0",
            },
        },
        {
            "name": "seo_onpage_audit",
            "arguments": '{"url": "https://nike.com.co"}',
            "cost_usd": 0.00015,
            "sources": [],
            "result": {
                "url": "https://nike.com.co",
                "status_code": 200,
                "onpage_score": 89.76,
                "title": "Nike Colombia",
                "description": "Tienda oficial",
                "canonical": "https://www.nike.com.co/",
                "h1_count": 0,
                "h2_count": 1,
                "internal_links": 164,
                "external_links": 6,
                "word_count": 6768,
                "jsonld_types": ["Product", "Organization"],
                "hreflang": [],
                "checks_failed": ["no_h1_tag", "canonical"],
                "checks_total": 52,
            },
        },
        {
            "name": "treg_ai_citations",
            "arguments": '{"brand": "Nike"}',
            "cost_usd": 0.015,
            "sources": [],
            "result": {
                "brand": "Nike",
                "prompt": "¿Dónde comprar?",
                "citation_score": 60,
                "platforms_cited": 3,
                "platforms_measured": 5,
                "platforms_total": 5,
                "partial": False,
                "platforms": {
                    "chatgpt": {
                        "cited": True,
                        "confidence": "high",
                        "sources": ["https://nike.com.co/"],
                    },
                    "perplexity": {
                        "cited": False,
                        "confidence": "none",
                        "sources": [],
                    },
                },
            },
        },
        {
            "name": "treg_share_of_voice",
            "arguments": '{"brand": "Nike", "competitors": ["Adidas"]}',
            "cost_usd": 0.02,
            "sources": [],
            "result": {
                "brand": "Nike",
                "leader": "Nike",
                "share_of_voice": {"Nike": 50.0, "Adidas": 50.0},
                "platforms_measured": 5,
                "partial": False,
                "platforms": {
                    "chatgpt": {"mentioned": ["Nike", "Adidas"]},
                    "gemini": {"mentioned": ["Nike"]},
                },
            },
        },
        {
            "name": "seo_local_audit",
            "arguments": '{"business": "Nike Store Bogotá"}',
            "cost_usd": 0.003,
            "sources": ["https://nike.com.co/locales"],
            "result": {
                "business": "Nike Store Bogotá",
                "keyword": "nike store bogota",
                "local_pack_position": None,
                "maps_place": None,
                "reviews": {},
                "nap": {"score": 0, "name_on_site": False},
            },
        },
        {
            "name": "treg_keywords",
            "arguments": '{"keywords": ["tenis nike"]}',
            "cost_usd": 0.001,
            "sources": [],
            "result": {
                "output": {
                    "rows": [
                        {
                            "keyword": "tenis nike",
                            "volume": 18100,
                            "difficulty": 85,
                            "cpc": 0.03,
                        }
                    ]
                }
            },
        },
        {
            "name": "seo_track_keywords",
            "arguments": '{"project": "nike-co"}',
            "cost_usd": 0.00048,
            "sources": [],
            "result": {
                "project": "nike-co",
                "domain": "nike.com.co",
                "checked_at": "2026-12-17T16:04:25",
                "snapshots": {
                    "tenis nike": {"position": 3, "url": "https://nike.com.co/tenis"}
                },
            },
        },
    ]


REPORT = """# Auditoría SEO/GEO/AEO — Nike Colombia

## Resumen ejecutivo

Nike es recomendada pero no citada como fuente en el AI Overview; PageSpeed mobile 8/100 y CLS 1.498.

## Plan priorizado

| ID | Acción | Impacto | Esfuerzo | Evidencia |
|---|---|---|---|---|
| 1 | Eliminar Disallow /*map= | Alto | Muy bajo | URL #3 bloqueada |
| 2 | Añadir H1 | Alto | Bajo | no_h1_tag |

## Metodología

Datos medidos con treg y PageSpeed.
"""


class TestReportBuilder:
    def test_builds_structured_sheets(self):
        sheets = build_report_sheets(REPORT, "audita nike", _tools_log(), 0.04)

        for name in (
            "Resumen ejecutivo",
            "GEO",
            "Benchmark",
            "Rendimiento",
            "On-page",
            "Keywords",
            "Tracking",
            "Local",
            "Plan de acción",
            "Analisis SEO",
            "Metodologia",
            "Fuentes",
        ):
            assert name in sheets

        summary = sheets["Resumen ejecutivo"]
        metrics = summary[summary["Sección"] == "Métricas"]
        assert "PageSpeed mobile" in set(metrics["Item"])
        assert "89.76/100" in set(metrics["Valor"])
        assert "60/100" in set(metrics["Valor"])

        benchmark = sheets["Benchmark"]
        assert set(benchmark["Marca"]) == {"Nike", "Adidas"}
        assert bool(benchmark["Empate"].iloc[0])

        plan = sheets["Plan de acción"]
        assert len(plan) == 2
        assert plan.iloc[0]["Acción"] == "Eliminar Disallow /*map="

        geo = sheets["GEO"]
        assert "chatgpt" in set(geo["Motor"])
        assert "google_ai_overview" not in set(geo["Motor"])  # no se ejecutó
        assert "Citado" in geo.columns

        onpage = sheets["On-page"]
        assert onpage.iloc[0]["H1"] == 0
        assert onpage.iloc[0]["Score"] == 89.76

    def test_executive_summary_extracts_findings(self):
        summary = build_executive_summary(REPORT, _tools_log())

        assert summary["metrics"]
        assert any("AI Overview" in f for f in summary["findings"])
        assert len(summary["plan_rows"]) == 2

    def test_excel_contains_all_sheets_and_data(self):
        xlsx = export_to_excel(REPORT, "audita nike", _tools_log(), 0.04)

        book = pd.ExcelFile(io.BytesIO(xlsx))
        assert "Resumen ejecutivo" in book.sheet_names
        assert "Benchmark" in book.sheet_names
        assert "Plan de acción" in book.sheet_names
        assert "On-page" in book.sheet_names

        rendimiento = book.parse("Rendimiento")
        assert rendimiento.iloc[0]["Score"] == 8
        local = book.parse("Local")
        assert local.iloc[0]["NAP score"] == 0

    def test_hreflang_dicts_are_serialized_for_export(self):
        tools = _tools_log()
        tools[1]["result"]["hreflang"] = [
            {"hreflang": "es-cl", "href": "https://nike.com.co/cl"},
            {"hreflang": "es-co", "href": "https://nike.com.co/"},
        ]
        sheets = build_report_sheets(REPORT, "audita nike", tools, 0.04)
        cell = sheets["On-page"].iloc[0]["hreflang"]
        assert "es-cl -> https://nike.com.co/cl" in cell
        assert "es-co -> https://nike.com.co/" in cell

        xlsx = export_to_excel(REPORT, "audita nike", tools, 0.04)
        book = pd.ExcelFile(io.BytesIO(xlsx))
        assert "On-page" in book.sheet_names
        assert "es-cl" in str(book.parse("On-page").iloc[0]["hreflang"])

    @pytest.mark.skipif(
        not __import__("os").path.exists("C:/Windows/Fonts/segoeui.ttf"),
        reason="Requiere fuentes Unicode de Windows para el PDF",
    )
    def test_pdf_builds_with_executive_summary(self):
        pdf = export_to_pdf(REPORT, "audita nike", tools_log=_tools_log())

        assert pdf.startswith(b"%PDF")
        assert len(pdf) > 1000


class TestEconomicImpact:
    def test_requires_business_inputs(self):
        impact = build_impact_model(_tools_log(), {})

        assert impact["available"] is False
        assert len(impact["missing"]) == 3

    def test_computes_revenue_with_cap_and_levers(self):
        impact = build_impact_model(
            _tools_log(),
            {
                "monthly_organic_sessions": 10000,
                "conversion_rate_pct": 2.0,
                "avg_order_value": 100.0,
            },
        )

        assert impact["available"] is True
        # Palancas: 10 + 8 + 5 + 5 = 28 -> tope 25%
        assert impact["total_uplift_pct"] == 25.0
        assert impact["monthly_sessions_uplift"] == 2500.0
        assert impact["monthly_revenue_opportunity"] == 5000.0
        assert impact["annual_revenue_opportunity"] == 60000.0
        assert len(impact["levers"]) == 4

    def test_sheets_and_excel_include_economic_impact(self):
        context = {
            "monthly_organic_sessions": 10000,
            "conversion_rate_pct": 2.0,
            "avg_order_value": 100.0,
        }
        sheets = build_report_sheets(
            REPORT, "audita nike", _tools_log(), 0.04, business_context=context
        )

        assert "Impacto económico" in sheets
        impact_df = sheets["Impacto económico"]
        assert "Oportunidad mensual (USD)" in set(impact_df["Item"])
        summary = sheets["Resumen ejecutivo"]
        economic = summary[summary["Sección"] == "Impacto económico"]
        assert 5000.0 in set(economic["Valor"])

        xlsx = export_to_excel(
            REPORT, "audita nike", _tools_log(), 0.04, business_context=context
        )
        book = pd.ExcelFile(io.BytesIO(xlsx))
        assert "Impacto económico" in book.sheet_names
        assert book.parse("Impacto económico").shape[0] >= 7


class TestSnippetAndCostGuards:
    def test_snippet_guard_flags_blocked_urls_and_unmeasured_values(self):
        report = """## Snippets
```json
{
  "@context": "https://schema.org",
  "@type": "Organization",
  "name": "Nike",
  "url": "https://nike.com.co/",
  "logo": {"@type": "ImageObject", "url": "https://nike.com.co/logo.png"},
  "telephone": "+57 1 234 5678",
  "potentialAction": {
    "@type": "SearchAction",
    "target": "https://nike.com.co/s?q={search_term_string}"
  },
  "geo": {"@type": "GeoCoordinates", "latitude": 4.6, "longitude": -74.1}
}
```
```json
{"@type": "Organization", "name": "Nike", "telephone": "{{telefono}}"}
```
```robots
User-agent: GPTBot
Allow: /
User-agent: GPTBot
Allow: /
```
"""
        tools = [
            {
                "name": "seo_validate_sitemaps",
                "arguments": '{"url": "https://nike.com.co"}',
                "cost_usd": 0.0,
                "result": {
                    "url": "https://nike.com.co",
                    "robots_txt": {"Disallow": "/s?", "status": "ok"},
                },
            }
        ]

        review = build_snippet_review(report, tools)

        assert review["summary"]["invalid"] >= 1
        assert review["summary"]["with_blocked_urls"] >= 1
        assert review["summary"]["with_placeholders"] >= 1
        warnings = " ".join(review["warnings"]) + " " + " ".join(
            item["Advertencias"] for item in review["snippets"]
        )
        assert "URL bloqueada por robots.txt" in warnings
        assert "Campo sensible sin respaldo medido" in warnings
        assert "User-agent duplicado" in warnings

    def test_cost_section_is_appended_once_with_real_totals(self):
        report = "## Resumen\nContenido"

        once = append_cost_section(report, _tools_log())
        twice = append_cost_section(once, _tools_log())

        assert once.count("Costo treg y uso de herramientas") == 1
        assert twice == once
        assert "| `treg_ai_citations` | 1 | 0.015000 |" in once
        assert "$0.039630 USD" in once

    def test_sheets_include_snippets_costs_and_benchmark_matrix(self):
        report = REPORT + """
## Snippets
```json
{"@type": "Organization", "telephone": "{{telefono}}"}
```
"""
        tools = _tools_log() + [
            {
                "name": "treg_serp",
                "arguments": '{"keyword": "tenis nike"}',
                "cost_usd": 0.0005,
                "result": {
                    "keyword": "tenis nike",
                    "results": [
                        {"position": 2, "url": "https://nike.com.co/tenis", "title": "Nike"},
                        {"position": 1, "url": "https://adidas.co/tenis", "title": "Adidas"},
                    ],
                },
            },
            {
                "name": "seo_validate_sitemaps",
                "arguments": '{"url": "https://nike.com.co"}',
                "cost_usd": 0.0,
                "result": {
                    "url": "https://nike.com.co",
                    "robots_txt": {"Disallow": "/s?", "status": "ok"},
                },
            },
        ]

        sheets = build_report_sheets(report, "audita nike", tools, 0.041)
        assert "Snippets" in sheets
        assert "Costos" in sheets
        assert "SERP" in sheets
        assert sheets["Snippets"].iloc[0]["Estado"] in ("ok", "review")
        assert sheets["Snippets"].iloc[0]["Placeholders"] == "telephone"
        costs = sheets["Costos"]
        assert costs[costs["Herramienta"] == "TOTAL"].iloc[0]["Llamadas"] == len(tools)

        benchmark = sheets["Benchmark"]
        assert "PageSpeed mobile" in benchmark.columns
        assert "Google AI Overview" in benchmark.columns
        assert "Mejor posición SERP" in benchmark.columns
        nike = benchmark[benchmark["Marca"] == "Nike"].iloc[0]
        adidas = benchmark[benchmark["Marca"] == "Adidas"].iloc[0]
        assert nike["PageSpeed mobile"] == 8
        assert nike["Mejor posición SERP"] == 2
        assert adidas["Mejor posición SERP"] == 1

    def test_executive_summary_includes_snippets_and_cost(self):
        summary = build_executive_summary(REPORT, _tools_log())

        assert summary["snippets"]["summary"]["total"] == 0
        assert summary["cost"]["total_usd"] == pytest.approx(0.03963)


class TestQualityWarnings:
    @pytest.mark.asyncio
    async def test_track_keywords_flags_serp_position_offset(
        self, mock_wigolo, mock_treg, tmp_path
    ):
        from src.utils.store import Store

        mock_treg.call = AsyncMock(
            return_value={
                "status": 200,
                "cost_usd": 0.00048,
                "body": {
                    "output": {
                        "results": [
                            {"domain": "other.com", "position_absolute": 3, "url": "https://other.com"},
                            {"domain": "other2.com", "position_absolute": 4, "url": "https://other2.com"},
                        ]
                    }
                },
            }
        )
        store = Store(tmp_path / "wiseo.db")
        executor = ToolExecutor(mock_wigolo, mock_treg, store=store)

        result = await executor.execute(
            "seo_track_keywords",
            '{"project": "nike-co", "domain": "nike.com.co", "keywords": ["nike colombia"]}',
            "call_1",
        )

        parsed = json.loads(result.content)
        assert parsed["warnings"]
        assert "desde #3" in parsed["warnings"][0]
        snapshot = parsed["snapshots"]["nike colombia"]
        assert snapshot["position"] is None
        assert snapshot["provisional"] is True
