"""
GEO (Generative Engine Optimization) — analisis de visibilidad en motores de IA.

Mejoras sobre la implementacion anterior:
  - Ejecucion paralela (asyncio.gather) en citation check y share of voice
  - Cache TTL por sesion — evita re-fetches identicos
  - Source attribution — cada cita incluye URLs fuente verificables
  - Confidence scoring — "high" (marca en titulo), "medium" (en snippet), "low" (mencion tangencial)
  - Content audit deterministico — 5 senales extraidas con regex + parseo de JSON-LD real
  - Content-Type validation en llms.txt
  - Soporte para llms-full.txt
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

from src.mcp.clients import WigoloClient

logger = logging.getLogger(__name__)


# ============================================================
# Cache TTL simple — evita re-fetches en misma sesion
# ============================================================

@dataclass
class _CacheEntry:
    value: Any
    created: float = field(default_factory=time.monotonic)


class GeoCache:
    """Cache con TTL por key. Sin dependencias externas."""

    def __init__(self) -> None:
        self._store: dict[str, _CacheEntry] = {}

    def get(self, key: str, ttl: float = 300) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.monotonic() - entry.created > ttl:
            del self._store[key]
            return None
        return entry.value

    def set(self, key: str, value: Any) -> None:
        self._store[key] = _CacheEntry(value=value)

    def clear(self) -> None:
        self._store.clear()


# ============================================================
# Plataformas de IA para citation checking
# ============================================================

PLATFORMS: dict[str, str] = {
    "google_ai_overview": '"{brand}" ai overview{suffix}',
    "chatgpt_search":     '"{brand}" chatgpt search{suffix}',
    "perplexity":         '"{brand}" perplexity ai{suffix}',
    "gemini":             '"{brand}" gemini google ai{suffix}',
    "copilot_bing":       '"{brand}" copilot microsoft bing{suffix}',
    "deepseek":           '"{brand}" deepseek ai{suffix}',
}


# ============================================================
# Dominios autoritativos para content audit
# ============================================================

AUTHORITATIVE_DOMAINS = {
    ".edu", ".gov", "wikipedia.org", "doi.org", "arxiv.org",
    "scholar.google", "who.int", "un.org", "researchgate.net",
    "pubmed.ncbi", "nature.com", "science.org", "ssrn.com",
}


# ============================================================
# GeoAnalyzer — todas las herramientas GEO
# ============================================================

class GeoAnalyzer:
    """Analisis GEO con ejecucion paralela, cache y source attribution."""

    def __init__(self, wigolo: WigoloClient) -> None:
        self._wigolo = wigolo
        self._cache = GeoCache()

    # ================================================================
    # llms.txt + llms-full.txt
    # ================================================================

    async def validate_llms_txt(self, url: str) -> dict:
        """Valida llms.txt + llms-full.txt para AI crawlers (llmstxt.org)."""
        parsed = urlparse(url)
        root = f"{parsed.scheme}://{parsed.netloc}"
        result: dict[str, Any] = {
            "url": root,
            "exists": False,
            "llms_full_exists": False,
            "sections": [],
            "issues": [],
        }

        cache_key = f"llms:{root}"
        cached = self._cache.get(cache_key, ttl=1800)
        if cached is not None:
            return cached

        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            llms_txt_content = await self._fetch_llms(client, root, "/llms.txt", result)

            full_result = await self._fetch_llms(client, root, "/llms-full.txt", None)
            if full_result is not None:
                result["llms_full_exists"] = True

            if llms_txt_content is None:
                self._cache.set(cache_key, result)
                return result

            result["exists"] = True
            content = llms_txt_content

            # Validar tamano
            size_kb = len(content.encode("utf-8")) / 1024
            if size_kb > 100:
                result["issues"].append({
                    "type": "warning",
                    "msg": f"llms.txt es grande ({size_kb:.0f} KB). Ideal: < 100 KB para crawlers de IA.",
                })

            sections = re.findall(r"^##\s+(.+)$", content, re.MULTILINE)
            urls = re.findall(r"^\s*-\s*\[([^\]]+)\]\(([^)]+)\)", content, re.MULTILINE)

            result["sections"] = sections
            result["urls_found"] = len(urls)
            result["size_kb"] = round(size_kb, 1)

            if not sections:
                result["issues"].append({
                    "type": "warning",
                    "msg": "Sin secciones (##). Agrega secciones como '## Docs' o '## API'.",
                })
            if not urls:
                result["issues"].append({
                    "type": "warning",
                    "msg": "Sin enlaces Markdown. Agrega: - [Titulo](url).",
                })

            def has(kw: str) -> bool:
                return any(kw in s.lower() for s in sections)
            for label, kw in [
                ("Docs", "doc"), ("Blog", "blog"), ("API", "api"), ("FAQ", "faq"),
                ("Changelog", "changelog"), ("Examples", "exampl"),
            ]:
                if not has(kw):
                    result["issues"].append({
                        "type": "suggestion",
                        "msg": f"Considera agregar seccion '## {label}'.",
                    })

        self._cache.set(cache_key, result)
        return result

    async def _fetch_llms(
        self, client: httpx.AsyncClient, root: str, path: str, result: dict | None,
    ) -> str | None:
        """Helper para fetch de archivos llms.*."""
        try:
            resp = await client.get(f"{root}{path}")
        except Exception as exc:
            if result is not None:
                result["issues"].append({
                    "type": "error", "msg": f"Error al obtener {path}: {exc}",
                })
            return None

        if resp.status_code == 404:
            if path == "/llms.txt" and result is not None:
                result["issues"].append({
                    "type": "warning",
                    "msg": "llms.txt no encontrado (HTTP 404). Los crawlers de IA no tienen guia de indexacion.",
                })
            return None

        if resp.status_code != 200:
            if result is not None:
                result["issues"].append({
                    "type": "error", "msg": f"{path} respondio HTTP {resp.status_code}",
                })
            return None

        ct = resp.headers.get("content-type", "")
        if "text/markdown" not in ct and "text/plain" not in ct:
            if result is not None:
                result["issues"].append({
                    "type": "warning",
                    "msg": f"Content-Type inesperado para {path}: '{ct}'. Deberia ser text/markdown.",
                })

        return resp.text

    # ================================================================
    # Citation Check — paralelo + source attribution + confidence
    # ================================================================

    async def check_citations(
        self, brand: str, keywords: list[str] | None = None,
    ) -> dict:
        """Detecta si una marca es citada en 6 plataformas de IA.

        Ejecuta las 6 busquedas en paralelo. Cada resultado incluye:
        - cited: bool
        - confidence: "high" | "medium" | "low" | "none"
        - source_urls: URLs donde se detecto la marca
        """
        suffix = f" {keywords[0]}" if keywords else ""

        cache_key = f"cite:{brand}:{suffix}"
        cached = self._cache.get(cache_key, ttl=300)
        if cached is not None:
            return cached

        queries = {
            name: query_tpl.format(brand=brand, suffix=suffix)
            for name, query_tpl in PLATFORMS.items()
        }

        tasks = [
            self._search_with_attribution(query, brand)
            for query in queries.values()
        ]
        gathered = await asyncio.gather(*tasks, return_exceptions=True)

        results: dict[str, dict] = {}
        for (name, _), raw in zip(queries.items(), gathered):
            if isinstance(raw, Exception):
                results[name] = {
                    "cited": False, "confidence": "none", "source_urls": [], "error": str(raw),
                }
            else:
                results[name] = raw

        cited_count = sum(1 for r in results.values() if r["cited"])
        high_conf = sum(1 for r in results.values() if r.get("confidence") == "high")
        medium_conf = sum(1 for r in results.values() if r.get("confidence") == "medium")

        result = {
            "brand": brand,
            "platforms": results,
            "citation_score": round(cited_count / len(PLATFORMS) * 100),
            "platforms_cited": cited_count,
            "platforms_total": len(PLATFORMS),
            "confidence_breakdown": {
                "high": high_conf,
                "medium": medium_conf,
                "low": cited_count - high_conf - medium_conf,
            },
        }

        self._cache.set(cache_key, result)
        return result

    async def _search_with_attribution(self, query: str, brand: str) -> dict:
        """Busca y detecta menciones con source URLs y nivel de confianza."""
        try:
            search = await self._wigolo.search(query, max_results=5)
        except Exception as exc:
            return {"cited": False, "confidence": "none", "source_urls": [], "error": str(exc)}

        raw = str(search)
        brand_lower = brand.lower()

        items = self._extract_search_items(search)
        source_urls: list[str] = []
        confidence = "none"

        for item in items:
            title = (item.get("title") or "").lower()
            snippet = (item.get("snippet") or item.get("description") or "").lower()
            url = item.get("url") or item.get("link") or ""

            if brand_lower in title:
                confidence = "high"
                if url:
                    source_urls.append(url)
            elif brand_lower in snippet and confidence != "high":
                confidence = "medium"
                if url:
                    source_urls.append(url)
            elif brand_lower in str(item).lower() and confidence == "none":
                confidence = "low"
                if url:
                    source_urls.append(url)

        # Fallback: resultado no estructurado → buscar en el string crudo
        if not items and brand_lower in raw.lower():
            confidence = "low"

        return {
            "cited": confidence != "none",
            "confidence": confidence,
            "source_urls": source_urls[:3],
        }

    @staticmethod
    def _extract_search_items(search_result: Any) -> list[dict]:
        """Extrae items estructurados de un resultado de busqueda (Wigolo)."""
        if isinstance(search_result, list):
            return [i for i in search_result if isinstance(i, dict)]
        if isinstance(search_result, dict):
            for key in ("results", "items", "data", "matches"):
                val = search_result.get(key)
                if isinstance(val, list):
                    return [i for i in val if isinstance(i, dict)]
            if search_result.get("title") or search_result.get("url"):
                return [search_result]
        return []

    # ================================================================
    # Content Audit — 5 senales deterministicas con evidencia
    # ================================================================

    async def audit_content(self, url: str) -> dict:
        """Audita una URL contra 5 senales GEO. Score 0-100 determinista.

        Senales:
          1. Structured Data (0-25): tipos schema.org detectados
          2. Estadisticas + fuentes (0-25): datos cuantitativos con fuentes autoritativas
          3. Estructura headings (0-20): jerarquia H1-H6
          4. Frescura (0-15): fechas, meta dates, frases de actualizacion
          5. Profundidad (0-15): palabras, parrafos, links internos/externos
        """
        cache_key = f"audit:{url}"
        cached = self._cache.get(cache_key, ttl=600)
        if cached is not None:
            return cached

        md, ex = await asyncio.gather(
            self._safe_fetch_markdown(url),
            self._safe_extract(url),
        )

        sd_score, sd_evidence = self._score_structured_data(ex)
        ss_score, ss_evidence = self._score_stats_and_sources(md)
        hd_score, hd_evidence = self._score_headings(md)
        fr_score, fr_evidence = self._score_freshness(md, ex)
        dp_score, dp_evidence = self._score_depth(md)

        signals = {
            "structured_data": sd_score,
            "stats_and_sources": ss_score,
            "heading_structure": hd_score,
            "freshness": fr_score,
            "depth": dp_score,
        }
        evidence = {
            "structured_data": sd_evidence,
            "stats_and_sources": ss_evidence,
            "heading_structure": hd_evidence,
            "freshness": fr_evidence,
            "depth": dp_evidence,
        }
        score = sum(signals.values())

        recommendations = self._generate_recommendations(signals, evidence)

        # Detalles legacy — compatibilidad con tests existentes
        words = len(re.findall(r"\b\w+\b", md))
        headings = re.findall(r"^(#{1,6})\s+(.+)$", md, re.MULTILINE)
        h1s = [h for lvl, h in headings if lvl == "#"]
        stats = re.findall(r"\b\d+[.,]?\d*\s*%|\b\d+\.\d+\b", md)
        authoritative = ss_evidence.get("authoritative_links", 0)

        result = {
            "url": url,
            "geo_score": score,
            "signals": signals,
            "evidence": evidence,
            "details": {
                "words": words,
                "h1_count": len(h1s),
                "headings_total": len(headings),
                "stats_found": len(stats),
                "authoritative_sources": authoritative,
            },
            "recommendations": recommendations,
        }

        self._cache.set(cache_key, result)
        return result

    async def _safe_fetch_markdown(self, url: str) -> str:
        try:
            return str(await self._wigolo.fetch(url, format="markdown"))
        except Exception:
            return ""

    async def _safe_extract(self, url: str) -> str:
        try:
            return str(await self._wigolo.extract(url))
        except Exception:
            return ""

    def _score_structured_data(self, ex: str) -> tuple[int, dict]:
        """Detecta tipos de schema.org reales en el extract."""
        evidence: dict[str, Any] = {"types_found": [], "has_jsonld": False}

        schema_types = re.findall(r'"@type"\s*:\s*"([^"]+)"', ex, re.IGNORECASE)
        evidence["types_found"] = list(set(schema_types))
        evidence["has_jsonld"] = bool(schema_types) or "ld+json" in ex.lower()

        if schema_types:
            return 25, evidence
        if "ld+json" in ex.lower() or "schema.org" in ex.lower():
            return 20, evidence  # senal debil: mencion pero no tipos parseables
        return 0, evidence

    def _score_stats_and_sources(self, md: str) -> tuple[int, dict]:
        """Detecta estadisticas cuantitativas y fuentes autoritativas."""
        pct = re.findall(r"\d+[.,]?\d*\s*%", md)
        numbers = re.findall(r"\b\d+\.\d+\b", md)
        ratios = re.findall(r"\d+\s+de\s+cada\s+\d+", md, re.IGNORECASE)
        citations = re.findall(r"seg[úu]n\s+\w+", md, re.IGNORECASE)
        all_stats = pct + numbers + ratios + citations

        links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", md)
        auth_links = [(title, url) for title, url in links
                      if any(d in url for d in AUTHORITATIVE_DOMAINS)]

        evidence: dict[str, Any] = {
            "stats_count": len(all_stats),
            "stats_examples": all_stats[:5],
            "authoritative_links": len(auth_links),
            "authoritative_examples": [url for _, url in auth_links[:3]],
        }

        if len(all_stats) >= 2 and len(auth_links) >= 1:
            return 25, evidence
        if len(all_stats) >= 1 or len(auth_links) >= 1:
            return 15, evidence
        return 0, evidence

    def _score_headings(self, md: str) -> tuple[int, dict]:
        """Evalua jerarquia de headings H1-H6."""
        headings = re.findall(r"^(#{1,6})\s+(.+)$", md, re.MULTILINE)
        h1s = [(lvl, txt) for lvl, txt in headings if lvl == "#"]
        h2s = [(lvl, txt) for lvl, txt in headings if lvl == "##"]

        evidence: dict[str, Any] = {
            "h1_count": len(h1s),
            "h2_count": len(h2s),
            "total_headings": len(headings),
            "h1_texts": [txt for _, txt in h1s],
        }

        if len(h1s) == 1 and len(headings) >= 3:
            return 20, evidence
        if h1s and headings:
            return 10, evidence
        return 0, evidence

    def _score_freshness(self, md: str, ex: str) -> tuple[int, dict]:
        """Detecta senales de frescura del contenido."""
        years = re.findall(r"\b(20[12]\d)\b", md)

        meta_dates = re.findall(
            r'"(?:dateModified|datePublished|dateCreated)"\s*:\s*"([^"]+)"',
            ex + md, re.IGNORECASE,
        )

        freshness_phrases = re.findall(
            r"(?:actualizado|updated|publicado|published|modified)[\s:]+(?:el\s+)?[\w\s,]+\d{4}",
            md, re.IGNORECASE,
        )

        evidence: dict[str, Any] = {
            "years_found": list(set(years)),
            "meta_dates": meta_dates[:3],
            "freshness_phrases": freshness_phrases[:3],
        }

        if meta_dates or freshness_phrases:
            return 15, evidence
        if years:
            return 12, evidence
        return 0, evidence

    def _score_depth(self, md: str) -> tuple[int, dict]:
        """Evalua profundidad del contenido."""
        words = len(re.findall(r"\b\w+\b", md))
        paragraphs = len(re.findall(r"\n\n+", md))
        links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", md)
        internal_links = sum(1 for _, url in links if not url.startswith("http"))
        external_links = sum(1 for _, url in links if url.startswith("http"))

        evidence: dict[str, Any] = {
            "words": words,
            "paragraphs": paragraphs,
            "internal_links": internal_links,
            "external_links": external_links,
        }

        if words >= 1500 and paragraphs >= 5:
            return 15, evidence
        if words >= 800:
            return 10, evidence
        if words >= 500:
            return 5, evidence
        return 0, evidence

    def _generate_recommendations(
        self, signals: dict[str, int], evidence: dict[str, dict],
    ) -> list[str]:
        """Genera recomendaciones priorizadas basadas en las senales."""
        recs: list[str] = []

        if signals["structured_data"] < 20:
            types_found = evidence["structured_data"].get("types_found", [])
            if types_found:
                recs.append(
                    f"Amplia el structured data ({', '.join(types_found)}). "
                    "Agrega tipos Article, FAQ, HowTo."
                )
            else:
                recs.append("Agrega JSON-LD structured data (schema.org/Article o Organization)")

        if signals["stats_and_sources"] < 25:
            recs.append("Incluye estadisticas con fuentes autoritativas (.edu, .gov, estudios)")

        if signals["heading_structure"] < 20:
            recs.append("Usa un unico H1 y jerarquia H2-H3 clara")

        if signals["freshness"] < 12:
            recs.append("Agrega fecha de publicacion visible y 'Actualizado el...'")

        if signals["depth"] < 15:
            w = evidence["depth"]["words"]
            if w < 500:
                recs.append(f"Contenido muy corto ({w} palabras). Minimo 500, ideal 1500+")
            else:
                recs.append(f"Expande a 1500+ palabras ({w} actuales) con mas secciones")

        return recs

    # ================================================================
    # Share of Voice — paralelo entre marcas + source attribution
    # ================================================================

    async def check_share_of_voice(
        self, brand: str, competitors: list[str], keywords: list[str] | None = None,
    ) -> dict:
        """Share of Voice en 6 plataformas de IA — paralelo entre marcas.

        Cada marca dispara sus 6 busquedas en paralelo. Cada resultado incluye
        source_urls y confidence.
        """
        suffix = f" {keywords[0]}" if keywords else ""
        all_brands = [brand] + competitors

        async def _brand_check(b: str) -> tuple[str, dict]:
            queries = {
                name: query_tpl.format(brand=b, suffix=suffix)
                for name, query_tpl in PLATFORMS.items()
            }
            tasks = [self._search_with_attribution(query, b) for query in queries.values()]
            gathered = await asyncio.gather(*tasks, return_exceptions=True)

            brand_results: dict[str, dict] = {}
            for (name, _), raw in zip(queries.items(), gathered):
                if isinstance(raw, Exception):
                    brand_results[name] = {
                        "cited": False, "confidence": "none",
                        "source_urls": [], "error": str(raw),
                    }
                else:
                    brand_results[name] = raw

            cited = sum(1 for r in brand_results.values() if r["cited"])
            return b, {
                "citation_score": round(cited / len(PLATFORMS) * 100),
                "platforms_cited": cited,
                "platforms_total": len(PLATFORMS),
                "platforms": {
                    p: {
                        "cited": v["cited"],
                        "confidence": v["confidence"],
                        "source_urls": v.get("source_urls", []),
                    }
                    for p, v in brand_results.items()
                },
            }

        gathered = await asyncio.gather(
            *[_brand_check(b) for b in all_brands], return_exceptions=True,
        )

        results: dict[str, dict] = {}
        for item in gathered:
            if isinstance(item, Exception):
                continue
            b_name, b_data = item
            results[b_name] = b_data

        ranked = sorted(results.items(), key=lambda x: x[1]["citation_score"], reverse=True)

        return {
            "brand": brand,
            "keywords": keywords,
            "share_of_voice": {b: r["citation_score"] for b, r in results.items()},
            "leader": ranked[0][0] if ranked else brand,
            "details": {
                b: f"{r['citation_score']}% ({r['platforms_cited']}/{r['platforms_total']})"
                for b, r in results.items()
            },
            "platforms_detail": {b: r["platforms"] for b, r in results.items()},
        }
