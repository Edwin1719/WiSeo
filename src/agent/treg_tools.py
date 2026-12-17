"""Tools treg — capa de datos SEO medidos (pay-per-call) con tope de presupuesto.

Regla: Wigolo sigue siendo la fuente gratuita para busqueda, crawl y lectura.
Estas tools solo cubren lo que Wigolo no puede medir: volumen, trafico,
backlinks y SERP. Si treg no esta disponible o se agota el presupuesto,
devuelven un error descriptivo para que el agente continue con Wigolo.
"""

from __future__ import annotations

import asyncio
import re
import unicodedata
from typing import Any

from src.mcp.treg import TregClient
from src.utils.config import config


# ============================================================
# Tool Registry — schemas expuestos al LLM (con su costo declarado)
# ============================================================

TREG_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "treg_keywords",
            "description": (
                "Volumen de busqueda mensual (y CPC cuando el proveedor lo tiene) para "
                "hasta 10 keywords, via treg (datos medidos, costo aprox. $0.0018 por "
                "resultado). Usalo SOLO cuando necesites datos CUANTITATIVOS de keywords. "
                "Para leer contenido o investigar usa Wigolo (gratis)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Lista de keywords (max. 10).",
                    },
                    "country": {
                        "type": "string",
                        "description": "Codigo ISO de pais (ej. 'co' Colombia, 'us' USA). Default: 'us'.",
                    },
                    "language": {
                        "type": "string",
                        "description": "Codigo ISO de idioma (ej. 'es', 'en'). Default: 'en'.",
                    },
                },
                "required": ["keywords"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "treg_keyword_ideas",
            "description": (
                "Ideas de keywords relacionadas a una keyword semilla, via treg "
                "(costo aprox. $0.001 por resultado; 'limit' es el dial de costo). "
                "Complementa la investigacion cualitativa de Wigolo."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "Keyword semilla."},
                    "country": {
                        "type": "string",
                        "description": "Codigo ISO de pais. Default: 'us'.",
                    },
                    "language": {
                        "type": "string",
                        "description": "Codigo ISO de idioma. Default: 'en'.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad de ideas a devolver (1-20). Default: 10.",
                    },
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "treg_domain_overview",
            "description": (
                "Rendimiento organico y de anuncios de un dominio en Google (keywords, "
                "clics, presupuesto mensual), via treg/SpyFu (costo aprox. $0.001 fila). "
                "Util para analizar competidores."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "domain": {
                        "type": "string",
                        "description": "Dominio sin esquema (ej. 'nike.com').",
                    },
                    "country": {
                        "type": "string",
                        "description": "Codigo de pais de 2 letras (ej. 'CO', 'US'). Default: 'US'.",
                    },
                    "months": {
                        "type": "integer",
                        "description": "Meses de historico a devolver (1-12, una fila por mes = costo). Default: 1.",
                    },
                },
                "required": ["domain"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "treg_serp",
            "description": (
                "Resultados organicos actuales de Google para una keyword (posicion, "
                "URL, titulo, snippet), via treg (costo aprox. $0.0005-$0.015). Usalo "
                "cuando necesites el SERP medido; para explorar la web usa Wigolo."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "Keyword a consultar."},
                    "country": {
                        "type": "string",
                        "description": "Codigo ISO de pais. Default: 'us'.",
                    },
                    "language": {
                        "type": "string",
                        "description": "Codigo ISO de idioma. Default: 'en'.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Profundidad del SERP (1-20). Default: 10.",
                    },
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "treg_backlinks_summary",
            "description": (
                "Resumen del perfil de backlinks de un dominio (total de backlinks, "
                "dominios de referencia), via treg (costo aprox. $0.013-$0.024)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "domain": {
                        "type": "string",
                        "description": "Dominio a analizar (ej. 'example.com').",
                    },
                },
                "required": ["domain"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "treg_backlinks_profile",
            "description": (
                "Lista de dominios de referencia que enlazan a un dominio, con numero "
                "de enlaces y autoridad, via treg (costo aprox. $0.00018 por dominio "
                "devuelto; 'limit' es el dial de costo)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "domain": {
                        "type": "string",
                        "description": "Dominio a analizar (ej. 'example.com').",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Dominios de referencia a devolver (1-50). Default: 20.",
                    },
                },
                "required": ["domain"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "treg_ai_citations",
            "description": (
                "Mide si una marca es citada en 5 motores de IA reales (ChatGPT, Gemini, "
                "Copilot/Bing, Perplexity y Google AI Overviews), via treg. Pregunta a cada "
                "motor y devuelve citas con fuentes verificables, Citation Score 0-100 y "
                "metodo 'measured'. Costo aprox. $0.01-0.02 por consulta. Es la version "
                "MEDIDA; geo_citation_check (Wigolo) sigue disponible como estimacion gratuita."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "brand": {
                        "type": "string",
                        "description": "Marca o empresa a verificar (ej. 'Databiq').",
                    },
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Keyword opcional de categoria (se usa la primera). Si se da, el prompt pregunta por marcas recomendadas para esa categoria.",
                    },
                    "country": {
                        "type": "string",
                        "description": "Codigo ISO de pais (ej. 'co', 'us'). Default: 'us'.",
                    },
                    "language": {
                        "type": "string",
                        "description": "Codigo ISO de idioma (ej. 'es', 'en'). Default: 'en'.",
                    },
                },
                "required": ["brand"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "treg_ai_overview",
            "description": (
                "Consulta el bloque real de AI Overview de Google para una keyword, via "
                "treg/Litescrape (costo aprox. $0.00015; gratis si Google no lo sirve). "
                "Devuelve si existe, el texto y las fuentes citadas. Distinto de "
                "seo_ai_overview (heuristica gratuita con Wigolo), que no se toca."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "Keyword a consultar."},
                    "country": {
                        "type": "string",
                        "description": "Codigo ISO de pais (ej. 'co', 'us'). Default: 'us'.",
                    },
                    "language": {
                        "type": "string",
                        "description": "Codigo ISO de idioma (ej. 'es', 'en'). Default: 'en'.",
                    },
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "treg_share_of_voice",
            "description": (
                "Share of Voice MEDIDO: hace un prompt de categoria por cada motor de IA "
                "(ChatGPT, Gemini, Copilot, Perplexity, Google AI Overviews) y cuenta que "
                "marcas aparecen en las respuestas (marca vs competidores). Costo aprox. "
                "$0.01-0.02 por consulta. La version gratuita geo_share_of_voice sigue igual."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "brand": {"type": "string", "description": "Marca principal (ej. 'Databiq')."},
                    "competitors": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Competidores a comparar (ej. ['Google Cloud', 'IBM']).",
                    },
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Keyword de categoria opcional (se usa la primera).",
                    },
                    "country": {
                        "type": "string",
                        "description": "Codigo ISO de pais (ej. 'co', 'us'). Default: 'us'.",
                    },
                    "language": {
                        "type": "string",
                        "description": "Codigo ISO de idioma (ej. 'es', 'en'). Default: 'en'.",
                    },
                },
                "required": ["brand", "competitors"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "treg_local_pack",
            "description": (
                "Ranking en el local pack de Google para una keyword local (posicion, "
                "nombre, rating, resenas, telefono, direccion), via treg (costo aprox. "
                "$0.0014-$0.015). Para el analisis completo usa seo_local_audit."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "Termino local (ej. 'agencia BI en Bogota').",
                    },
                    "country": {
                        "type": "string",
                        "description": "Codigo ISO de pais (ej. 'co', 'us'). Default: 'us'.",
                    },
                    "language": {
                        "type": "string",
                        "description": "Codigo ISO de idioma (ej. 'es', 'en'). Default: 'en'.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad de resultados (1-20). Default: 10.",
                    },
                },
                "required": ["keyword"],
            },
        },
    },
]


def _as_float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


GEO_PLATFORMS = (
    "chatgpt",
    "gemini",
    "copilot_bing",
    "perplexity",
    "google_ai_overview",
)


def _norm(text: str) -> str:
    """Normaliza texto (minusculas, sin acentos) para comparar marcas."""
    decomposed = unicodedata.normalize("NFKD", text)
    return decomposed.encode("ascii", "ignore").decode().lower()


def _name_match(expected: str, candidate: str) -> bool:
    """Compara nombres de negocio evitando falsos positivos por subcadenas cortas."""
    e = _norm(expected).strip()
    n = _norm(candidate).strip()
    if not e or not n:
        return False
    if e == n or e in n:
        return True
    if n in e and len(n) >= 5 and len(n) / len(e) >= 0.7:
        return True
    ignore = {"sas", "ltda", "sa", "agencia", "group", "consulting", "the", "and"}
    e_tokens = [
        t for t in re.findall(r"[a-z0-9]+", e) if len(t) >= 3 and t not in ignore
    ]
    n_tokens = {
        t for t in re.findall(r"[a-z0-9]+", n) if len(t) >= 3 and t not in ignore
    }
    return bool(e_tokens) and all(t in n_tokens for t in e_tokens)


def _extract_answer(data: Any) -> str:
    """Extrae el texto de respuesta de las formas heterogeneas de cada proveedor."""
    if isinstance(data, dict):
        for key in ("answer", "markdown", "output_text", "text", "content", "message"):
            if key in data:
                found = _extract_answer(data[key])
                if found:
                    return found
        for key in ("output", "ai_overview", "messages", "items", "results", "choices"):
            if key in data:
                found = _extract_answer(data[key])
                if found:
                    return found
        return ""
    if isinstance(data, list):
        parts = [_extract_answer(item) for item in data]
        return "\n".join(p for p in parts if p)
    if isinstance(data, str):
        return "" if data.startswith("http") else data
    return ""


def _collect_field(
    data: Any, keys: tuple[str, ...], *, urls_only: bool = False
) -> list[str]:
    """Recolecta recursivamente valores bajo ciertas keys (URLs o titulos)."""
    found: list[str] = []

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key in keys and isinstance(value, str) and value.strip():
                    if not urls_only or value.startswith("http"):
                        if value not in found:
                            found.append(value)
                if key == "sources" and isinstance(value, list):
                    for item in value:
                        if isinstance(item, str) and item.startswith("http"):
                            if item not in found:
                                found.append(item)
                        else:
                            _walk(item)
                elif isinstance(value, (dict, list)):
                    _walk(value)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(data)
    return found


def _match_platform(data: Any, brands: list[str]) -> dict[str, Any]:
    """Compara las marcas contra respuesta, URLs y titulos de fuentes."""
    answer = _extract_answer(data).strip()
    urls = _collect_field(data, ("url", "link", "displayed_url"), urls_only=True)
    titles = _collect_field(data, ("title",))
    answer_norm = _norm(answer)
    sources_norm = _norm(" ".join(urls + titles))

    in_answer = [b for b in brands if _norm(b) in answer_norm]
    cited = [
        b for b in brands
        if b in in_answer or _norm(b) in sources_norm
    ]
    confidence = "high" if in_answer else ("medium" if cited else "none")

    return {
        "cited": bool(cited),
        "matched": cited,
        "in_answer": in_answer,
        "confidence": confidence,
        "sources": urls[:5],
        "answer_excerpt": answer[:350],
        "empty": not answer and not urls and not titles,
    }


class TregToolset:
    """Handlers treg con tope de gasto por consulta de usuario."""

    def __init__(self, client: TregClient | None, budget_usd: float) -> None:
        self._client = client
        self._budget = budget_usd
        self._spent = 0.0
        self.last_cost = 0.0

    @property
    def spent(self) -> float:
        return self._spent

    def start_query(self) -> None:
        """Reinicia el gasto acumulado para una nueva consulta del usuario."""
        self._spent = 0.0
        self.last_cost = 0.0

    async def _call(
        self,
        endpoint_id: str,
        params: Any,
        *,
        max_cost_usd: float,
    ) -> dict[str, Any]:
        self.last_cost = 0.0
        if self._client is None:
            return {
                "error": (
                    "treg no disponible (sin conexion MCP). "
                    "Usa Wigolo para analisis cualitativo o configura TREG_MCP_URL."
                )
            }

        remaining = round(self._budget - self._spent, 6)
        if remaining <= 0:
            return {
                "error": (
                    f"Presupuesto treg agotado para esta consulta (${self._budget:.2f}). "
                    "Continua con Wigolo (gratis) o reduce el alcance de la consulta."
                )
            }

        cap = round(min(max_cost_usd, remaining), 6)
        try:
            raw = await self._client.call(endpoint_id, params, max_cost_usd=cap)
        except Exception as exc:
            return {"error": f"treg fallo en {endpoint_id}: {exc}"}

        cost = _as_float(raw.get("cost_usd"))
        self._spent += cost
        self.last_cost = cost

        if raw.get("error") or (
            isinstance(raw.get("status"), int) and raw["status"] >= 400
        ):
            return {"error": raw.get("error") or f"treg respondio {raw.get('status')}"}

        body = raw.get("body", raw)
        if isinstance(body, dict) and "output" in body and "raw" in body:
            # Respuesta ruteada: {output, raw, _treg} → descarta `raw` (tokens)
            compact: dict[str, Any] = {"output": body["output"]}
            if "_treg" in body:
                compact["_treg"] = body["_treg"]
            return compact
        return body if isinstance(body, dict) else {"result": body}

    # ---- Tools expuestas al LLM -------------------------------------

    async def keywords(
        self, keywords: list[str], country: str = "us", language: str = "en"
    ) -> dict[str, Any]:
        keywords = [k for k in keywords if isinstance(k, str) and k.strip()][:10]
        if not keywords:
            return {"error": "Debes enviar al menos una keyword."}
        return await self._call(
            "treg.google.keywords.volume",
            {"keywords": keywords, "country": country, "language": language},
            max_cost_usd=0.02,
        )

    async def keyword_ideas(
        self,
        keyword: str,
        country: str = "us",
        language: str = "en",
        limit: int = 10,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 20))
        return await self._call(
            "treg.google.keywords.ideas",
            {
                "keyword": keyword,
                "country": country,
                "language": language,
                "limit": limit,
            },
            max_cost_usd=0.02,
        )

    async def domain_overview(
        self, domain: str, country: str = "US", months: int = 1
    ) -> dict[str, Any]:
        months = max(1, min(int(months), 12))
        return await self._call(
            "spyfu.google.domain.overview",
            {"domain": domain, "countryCode": country, "pastNMonths": months},
            max_cost_usd=0.02,
        )

    async def serp(
        self,
        keyword: str,
        country: str = "us",
        language: str = "en",
        limit: int = 10,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 20))
        return await self._call(
            "treg.google.serp.organic",
            {
                "q": keyword,
                "country": country,
                "language": language,
                "limit": limit,
            },
            max_cost_usd=0.02,
        )

    async def backlinks_summary(self, domain: str) -> dict[str, Any]:
        return await self._call(
            "treg.web.backlinks.summary",
            {"target": domain},
            max_cost_usd=0.03,
        )

    async def backlinks_profile(
        self, domain: str, limit: int = 20
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 50))
        return await self._call(
            "seranking.web.linking_domains.list",
            {"target": domain, "mode": "domain", "limit": limit},
            max_cost_usd=0.01,
        )

    # ---- Tools GEO medidas (motores de IA reales) -------------------

    async def _call_many(
        self, specs: dict[str, tuple[str, dict[str, Any], float]]
    ) -> dict[str, Any]:
        """Ejecuta en paralelo los motores que quepan en el presupuesto.

        Si el presupuesto restante no cubre todos los motores, se ejecutan
        los de mayor prioridad (orden de `specs`) cuyo tope sumado quepa,
        y los demas se marcan como `budget_skipped` en vez de bloquear toda
        la medicion GEO.
        """
        if self._client is None:
            return {
                name: {"error": "treg no disponible (sin conexion MCP)."}
                for name in specs
            }
        remaining = round(self._budget - self._spent, 6)
        selected: list[str] = []
        planned = 0.0
        result: dict[str, Any] = {}
        for name, spec in specs.items():
            cap = spec[2]
            if planned + cap <= remaining + 1e-9:
                selected.append(name)
                planned += cap
            else:
                result[name] = {
                    "budget_skipped": True,
                    "error": (
                        f"Motor omitido por presupuesto: requiere hasta "
                        f"${cap:.4f} y el presupuesto restante es "
                        f"${remaining:.4f}. Aumenta TREG_MAX_COST_USD "
                        "o usa las tools GEO gratuitas."
                    ),
                }

        if not selected:
            return {
                "error": (
                    f"Presupuesto treg insuficiente para medir motores GEO: "
                    f"el motor mas economico requiere hasta "
                    f"${min(spec[2] for spec in specs.values()):.4f} y "
                    f"quedan ${remaining:.4f}. Aumenta TREG_MAX_COST_USD "
                    "o usa las tools GEO gratuitas."
                )
            }

        outcomes = await asyncio.gather(
            *[
                self._call(
                    specs[name][0], specs[name][1], max_cost_usd=specs[name][2]
                )
                for name in selected
            ],
            return_exceptions=True,
        )
        for name, outcome in zip(selected, outcomes):
            result[name] = (
                {"error": str(outcome)}
                if isinstance(outcome, Exception)
                else outcome
            )
        return result

    def _geo_specs(
        self,
        prompt: str,
        search_query: str,
        country: str,
        language: str,
    ) -> dict[str, tuple[str, dict[str, Any], float]]:
        country = country.upper()
        lang = language.lower()
        return {
            "chatgpt": (
                "treg.ai-search.chatgpt.scrape",
                {"q": prompt, "country": country, "language": lang},
                0.005,
            ),
            "gemini": (
                "treg.ai-search.gemini.scrape",
                {"q": prompt, "country": country, "language": lang},
                0.005,
            ),
            "copilot_bing": (
                "cloro.bing.serp.ai_mode",
                {"prompt": prompt, "country": country},
                0.003,
            ),
            "perplexity": (
                "perplexity.web.answer.fast",
                {
                    "preset": "fast",
                    "input": prompt,
                    "max_steps": 1,
                    "max_output_tokens": 256,
                },
                0.015,
            ),
            "google_ai_overview": (
                "litescrape.google.serp.ai_overview",
                {"q": search_query, "gl": country.lower(), "hl": lang},
                0.001,
            ),
        }

    @staticmethod
    def _prompt(category: str | None, brand: str, language: str) -> str:
        spanish = language.lower().startswith("es")
        if category:
            return (
                f"¿Qué marcas o empresas recomiendas para {category}?"
                if spanish
                else f"What brands or companies would you recommend for {category}?"
            )
        return (
            f"¿Qué puedes decirme sobre {brand}?"
            if spanish
            else f"What can you tell me about {brand}?"
        )

    async def ai_citations(
        self,
        brand: str,
        keywords: list[str] | None = None,
        country: str = "us",
        language: str = "en",
    ) -> dict[str, Any]:
        category = keywords[0] if keywords else None
        prompt = self._prompt(category, brand, language)
        specs = self._geo_specs(prompt, category or brand, country, language)
        raw = await self._call_many(specs)
        if "error" in raw:
            return {"brand": brand, "method": "measured", "error": raw["error"]}

        platforms: dict[str, Any] = {}
        cited = 0
        measured = 0
        skipped: list[str] = []
        failed: list[str] = []
        for name in GEO_PLATFORMS:
            data = raw.get(name, {"error": "sin respuesta"})
            if isinstance(data, dict) and data.get("budget_skipped"):
                skipped.append(name)
                platforms[name] = {
                    "cited": None,
                    "confidence": "not_measured",
                    "sources": [],
                    "status": "skipped_budget",
                    "error": data["error"],
                }
                continue
            if isinstance(data, dict) and "error" in data:
                failed.append(name)
                platforms[name] = {
                    "cited": None,
                    "confidence": "not_measured",
                    "sources": [],
                    "status": "measurement_failed",
                    "error": data["error"],
                }
                continue
            match = _match_platform(data, [brand])
            # Una respuesta vacia de un motor (sin texto ni fuentes) no es
            # evidencia de ausencia: AI Overview "not_served" es una respuesta
            # valida y se conserva como medida.
            if match.get("empty") and name != "google_ai_overview":
                failed.append(name)
                platforms[name] = {
                    "cited": None,
                    "confidence": "not_measured",
                    "sources": [],
                    "status": "empty_response",
                    "error": "Respuesta vacia del motor; no se cuenta como no citado.",
                }
                continue
            measured += 1
            if match["cited"]:
                cited += 1
            platforms[name] = {
                "cited": match["cited"],
                "confidence": match["confidence"],
                "sources": match["sources"],
                "answer_excerpt": match["answer_excerpt"],
                "status": "measured",
            }

        return {
            "brand": brand,
            "prompt": prompt,
            "method": "measured",
            "platforms": platforms,
            "citation_score": (
                round(cited / measured * 100) if measured else 0
            ),
            "platforms_cited": cited,
            "platforms_measured": measured,
            "platforms_failed": failed,
            "platforms_skipped": skipped,
            "platforms_total": len(GEO_PLATFORMS),
            "partial": bool(skipped or failed),
        }

    async def ai_overview(
        self, keyword: str, country: str = "us", language: str = "en"
    ) -> dict[str, Any]:
        data = await self._call(
            "litescrape.google.serp.ai_overview",
            {"q": keyword, "gl": country.lower(), "hl": language.lower()},
            max_cost_usd=0.001,
        )
        if "error" in data:
            return {"keyword": keyword, "method": "measured", "error": data["error"]}

        meta = data.get("search_metadata", {}) if isinstance(data, dict) else {}
        overview = data.get("ai_overview") if isinstance(data, dict) else None
        if not overview:
            return {
                "keyword": keyword,
                "method": "measured",
                "has_ai_overview": False,
                "state": meta.get("ai_overview_state"),
                "sources": [],
                "answer_excerpt": "",
            }
        answer = _extract_answer(overview) or _extract_answer(data)
        return {
            "keyword": keyword,
            "method": "measured",
            "has_ai_overview": True,
            "state": meta.get("ai_overview_state"),
            "answer_excerpt": answer[:600],
            "sources": _collect_field(
                overview, ("url", "link", "displayed_url"), urls_only=True
            )[:8],
        }

    async def share_of_voice(
        self,
        brand: str,
        competitors: list[str],
        keywords: list[str] | None = None,
        country: str = "us",
        language: str = "en",
    ) -> dict[str, Any]:
        brands: list[str] = []
        for name in [brand, *competitors]:
            if name and name.lower() not in {b.lower() for b in brands}:
                brands.append(name)

        category = keywords[0] if keywords else None
        if category:
            prompt = self._prompt(category, brand, language)
            search_query = category
        else:
            spanish = language.lower().startswith("es")
            prompt = (
                f"¿Qué empresas o alternativas similares a {brand} recomiendas?"
                if spanish
                else f"What companies or alternatives similar to {brand} would you recommend?"
            )
            search_query = brand

        specs = self._geo_specs(prompt, search_query, country, language)
        raw = await self._call_many(specs)
        if "error" in raw:
            return {"brand": brand, "method": "measured", "error": raw["error"]}

        platforms: dict[str, Any] = {}
        counts = {b: 0 for b in brands}
        measured = 0
        skipped: list[str] = []
        failed: list[str] = []
        for name in GEO_PLATFORMS:
            data = raw.get(name, {"error": "sin respuesta"})
            if isinstance(data, dict) and data.get("budget_skipped"):
                skipped.append(name)
                platforms[name] = {
                    "mentioned": [],
                    "status": "skipped_budget",
                    "error": data["error"],
                }
                continue
            if isinstance(data, dict) and "error" in data:
                failed.append(name)
                platforms[name] = {
                    "mentioned": [],
                    "status": "measurement_failed",
                    "error": data["error"],
                }
                continue
            match = _match_platform(data, brands)
            if match.get("empty") and name != "google_ai_overview":
                failed.append(name)
                platforms[name] = {
                    "mentioned": [],
                    "status": "empty_response",
                    "error": "Respuesta vacia del motor; no concluyente.",
                }
                continue
            measured += 1
            for b in match["matched"]:
                counts[b] += 1
            platforms[name] = {
                "mentioned": match["matched"],
                "sources": match["sources"][:3],
                "answer_excerpt": match["answer_excerpt"][:200],
                "status": "measured",
            }

        total = sum(counts.values())
        share = {
            b: round(counts[b] / total * 100, 1) if total else 0.0
            for b in brands
        }
        leader = max(share, key=share.get) if total else None
        return {
            "brand": brand,
            "competitors": brands[1:],
            "prompt": prompt,
            "keyword": category,
            "method": "measured",
            "platforms": platforms,
            "share_of_voice": share,
            "leader": leader,
            "platforms_measured": measured,
            "platforms_failed": failed,
            "platforms_skipped": skipped,
            "platforms_total": len(GEO_PLATFORMS),
            "partial": bool(skipped or failed),
        }

    # ---- SEO local (local pack, Maps, resenas) ----------------------

    @staticmethod
    def _rating_pair(raw_rating: Any) -> tuple[Any, Any]:
        if isinstance(raw_rating, dict):
            return raw_rating.get("value"), raw_rating.get("votes_count")
        return raw_rating, None

    async def local_pack(
        self,
        keyword: str,
        country: str = "us",
        language: str = "en",
        limit: int = 10,
    ) -> dict[str, Any]:
        """Local pack de Google para una keyword (~$0.0014-$0.015)."""
        limit = max(1, min(int(limit), 20))
        data = await self._call(
            "treg.google.serp.local",
            {"q": keyword, "country": country, "language": language},
            max_cost_usd=0.02,
        )
        if isinstance(data, dict) and "error" in data:
            return {"keyword": keyword, "method": "measured", "error": data["error"]}

        output = data.get("output") if isinstance(data, dict) else {}
        results = (output or {}).get("results") or []
        rows: list[dict[str, Any]] = []
        for item in results[:limit]:
            if not isinstance(item, dict):
                continue
            rating, votes = self._rating_pair(item.get("rating"))
            rows.append(
                {
                    "position": item.get("rank_absolute")
                    or item.get("rank_group")
                    or item.get("position"),
                    "name": item.get("title"),
                    "category": item.get("category"),
                    "rating": rating,
                    "reviews": item.get("reviews_count")
                    or item.get("votes_count")
                    or votes,
                    "phone": item.get("phone"),
                    "address": item.get("address") or item.get("snippet"),
                    "url": item.get("url"),
                    "cid": item.get("cid"),
                }
            )
        return {
            "keyword": keyword,
            "method": "measured",
            "count": len(rows),
            "results": rows,
        }

    async def maps_place(
        self,
        query: str,
        expected_name: str | None = None,
        country: str = "us",
        language: str = "en",
    ) -> dict[str, Any]:
        """Ficha de negocio en Google Maps (place_id, rating, direccion)."""
        data = await self._call(
            "treg.google.serp.maps",
            {"q": query, "country": country, "language": language},
            max_cost_usd=0.006,
        )
        if isinstance(data, dict) and "error" in data:
            return {"query": query, "method": "measured", "error": data["error"]}

        places = ((data.get("output") or {}).get("places")) if isinstance(data, dict) else []
        candidates: list[dict[str, Any]] = []
        for item in (places or [])[:5]:
            if not isinstance(item, dict):
                continue
            rating, votes = self._rating_pair(item.get("rating"))
            candidates.append(
                {
                    "name": item.get("title"),
                    "address": item.get("address"),
                    "phone": item.get("phone"),
                    "place_id": item.get("place_id"),
                    "category": item.get("category"),
                    "rating": rating,
                    "reviews_count": item.get("reviews_count") or votes,
                    "website": item.get("url") or item.get("contact_url"),
                    "address_info": item.get("address_info"),
                    "rank": item.get("rank_absolute"),
                }
            )

        if not candidates:
            return {
                "query": query,
                "method": "measured",
                "found": False,
                "candidates": [],
            }

        chosen = None
        if expected_name:
            for candidate in candidates:
                if _name_match(expected_name, candidate.get("name") or ""):
                    chosen = candidate
                    break
        else:
            chosen = candidates[0]
        if chosen is None:
            return {
                "query": query,
                "method": "measured",
                "found": False,
                "place": None,
                "candidates": candidates,
            }
        return {
            "query": query,
            "method": "measured",
            "found": True,
            "place": chosen,
            "candidates": candidates,
        }

    async def maps_reviews(
        self, place_id: str, limit: int = 5, sort: str = "newest"
    ) -> dict[str, Any]:
        """Resenas recientes de una ficha de Google Maps (~$0.00014-$0.0035)."""
        limit = max(1, min(int(limit), 20))
        data = await self._call(
            "treg.google.maps.reviews",
            {"place_id": place_id, "limit": limit, "sort": sort},
            max_cost_usd=0.004,
        )
        if isinstance(data, dict) and "error" in data:
            return {"place_id": place_id, "method": "measured", "error": data["error"]}

        raw_reviews = ((data.get("output") or {}).get("reviews")) if isinstance(data, dict) else []
        rows: list[dict[str, Any]] = []
        ratings: list[float] = []
        for item in (raw_reviews or [])[:limit]:
            if not isinstance(item, dict):
                continue
            author = item.get("author")
            author_name = (
                author.get("name") if isinstance(author, dict) else author
            )
            raw_rating = item.get("rating")
            if isinstance(raw_rating, dict):
                raw_rating = raw_rating.get("value")
            try:
                rating_value = float(raw_rating) if raw_rating is not None else None
            except (TypeError, ValueError):
                rating_value = None
            if rating_value is not None:
                ratings.append(rating_value)
            rows.append(
                {
                    "author": author_name,
                    "date": item.get("date"),
                    "rating": rating_value,
                    "text": (item.get("text") or "")[:250],
                    "likes": item.get("likes"),
                    "owner_reply": bool(item.get("owner_reply")),
                    "url": item.get("url"),
                }
            )

        return {
            "place_id": place_id,
            "method": "measured",
            "sample_size": len(rows),
            "average_sample": round(sum(ratings) / len(ratings), 2) if ratings else None,
            "positive_sample": sum(1 for r in ratings if r >= 4),
            "negative_sample": sum(1 for r in ratings if r <= 2),
            "with_owner_reply": sum(1 for r in rows if r["owner_reply"]),
            "reviews": rows,
        }

    # ---- Auditoria on-page (DataForSEO via treg) --------------------

    async def onpage_audit(self, url: str) -> dict[str, Any]:
        """Auditoria on-page real: score 0-100 + 52 checks (~$0.00015)."""
        data = await self._call(
            "dataforseo.web.page.audit", [{"url": url}], max_cost_usd=0.002
        )
        if isinstance(data, dict) and "error" in data:
            return {"url": url, "error": data["error"]}

        tasks = data.get("tasks") if isinstance(data, dict) else None
        task = tasks[0] if isinstance(tasks, list) and tasks else {}
        results = task.get("result") or []
        items = (results[0].get("items") or []) if results else []
        item = items[0] if items else None
        if not isinstance(item, dict):
            status = task.get("status_message") or "sin resultado"
            return {"url": url, "error": f"auditoria sin items: {status}"}

        meta = item.get("meta") or {}
        htags = meta.get("htags") or {}
        content = item.get("content") or {}
        timing = item.get("page_timing") or {}
        checks = item.get("checks") if isinstance(item.get("checks"), dict) else {}
        h1 = htags.get("h1") or []
        h2 = htags.get("h2") or []

        return {
            "url": item.get("url") or url,
            "status_code": item.get("status_code"),
            "onpage_score": item.get("onpage_score"),
            "title": meta.get("title"),
            "description": meta.get("description"),
            "canonical": meta.get("canonical"),
            "title_length": meta.get("title_length"),
            "description_length": meta.get("description_length"),
            "h1_count": len(h1),
            "h1": h1[:5],
            "h2_count": len(h2),
            "internal_links": meta.get("internal_links_count"),
            "external_links": meta.get("external_links_count"),
            "images": meta.get("images_count"),
            "word_count": content.get("plain_text_word_count"),
            "flesch_kincaid": content.get("flesch_kincaid_readability_index"),
            "lcp_ms": timing.get("largest_contentful_paint"),
            "time_to_interactive_ms": timing.get("time_to_interactive"),
            "checks_total": len(checks),
            "checks_failed": sorted(
                key for key, value in checks.items() if value is True
            ),
        }


def default_budget() -> float:
    """Presupuesto por consulta desde config (.env)."""
    return config.treg.max_cost_usd
