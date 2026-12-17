"""Construccion de entregables estructurados (resumen ejecutivo, hojas y hallazgos)."""

from __future__ import annotations

import json
import re
from typing import Any

import pandas as pd

from src.ui.snippet_guard import build_snippet_review

REPORT_TOOL_NAMES = {
    "pagespeed_analyze",
    "seo_onpage_audit",
    "seo_local_audit",
    "treg_ai_citations",
    "treg_ai_overview",
    "treg_share_of_voice",
    "treg_keywords",
    "treg_keyword_ideas",
    "treg_serp",
    "treg_local_pack",
    "seo_track_keywords",
    "seo_validate_sitemaps",
}


def parse_tool_result_for_log(name: str, content: str) -> dict[str, Any] | None:
    """Devuelve el resultado JSON de una tool reportable para el informe."""
    if name not in REPORT_TOOL_NAMES:
        return None
    try:
        parsed = json.loads(content)
    except Exception:
        return None
    return parsed if isinstance(parsed, dict) else None


def _parse_args(raw: Any) -> dict[str, Any]:
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _join_cell(value: Any) -> str:
    """Convierte listas/dicts heterogeneos (hreflang, JSON-LD) a texto de celda."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if "hreflang" in value:
            lang = str(value.get("hreflang") or "")
            href = str(value.get("href") or value.get("url") or "")
            if lang and href:
                return f"{lang} -> {href}"
            return lang or href or json.dumps(value, ensure_ascii=False)
        return json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (list, tuple, set)):
        return str(value)
    parts: list[str] = []
    for item in value:
        if item is None:
            continue
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict) and "hreflang" in item:
            lang = str(item.get("hreflang") or "")
            href = str(item.get("href") or item.get("url") or "")
            if lang or href:
                parts.append(f"{lang} -> {href}".strip(" ->"))
            else:
                parts.append(json.dumps(item, ensure_ascii=False))
        elif isinstance(item, (dict, list, tuple, set)):
            parts.append(json.dumps(item, ensure_ascii=False))
        else:
            parts.append(str(item))
    return ", ".join(parts)


def _iter_entries(tools_log: list[dict[str, Any]] | None, name: str):
    for tc in tools_log or []:
        if not isinstance(tc, dict) or tc.get("name") != name:
            continue
        result = tc.get("result")
        if isinstance(result, dict):
            yield _parse_args(tc.get("arguments")), result


def build_cost_summary(
    tools_log: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Agrupa llamadas y costo por herramienta para el informe."""
    grouped: dict[str, dict[str, Any]] = {}
    total = 0.0
    calls = 0
    for tc in tools_log or []:
        if not isinstance(tc, dict):
            continue
        name = str(tc.get("name") or "desconocida")
        try:
            cost = float(tc.get("cost_usd") or 0.0)
        except (TypeError, ValueError):
            cost = 0.0
        total += cost
        calls += 1
        item = grouped.setdefault(name, {"Herramienta": name, "Llamadas": 0, "Costo (USD)": 0.0})
        item["Llamadas"] += 1
        item["Costo (USD)"] += cost
    rows = sorted(grouped.values(), key=lambda row: (-row["Costo (USD)"], row["Herramienta"]))
    for row in rows:
        row["Costo (USD)"] = round(row["Costo (USD)"], 6)
    return {"total_usd": round(total, 6), "calls": calls, "rows": rows}


def append_cost_section(
    response: str,
    tools_log: list[dict[str, Any]] | None,
    cost_usd: float | None = None,
) -> str:
    """Añade de forma determinista el costo treg real al texto del informe."""
    if not response or not tools_log:
        return response
    if "Costo treg y uso de herramientas" in response:
        return response
    summary = build_cost_summary(tools_log)
    total = summary["total_usd"] if cost_usd is None else round(float(cost_usd), 6)
    lines = [
        "",
        "## Costo treg y uso de herramientas",
        "",
        "| Herramienta | Llamadas | Costo (USD) |",
        "|---|---:|---:|",
    ]
    for row in summary["rows"]:
        lines.append(
            f"| `{row['Herramienta']}` | {row['Llamadas']} | {row['Costo (USD)']:.6f} |"
        )
    lines.append(f"| **Total** | **{summary['calls']}** | **{total:.6f}** |")
    lines.append("")
    lines.append(
        f"Costo treg registrado para esta consulta: **${total:.6f} USD**. "
        "Las herramientas gratuitas (Wigolo, PageSpeed) aparecen con costo $0."
    )
    return response.rstrip() + "\n" + "\n".join(lines)


def _serp_rows(tools_log: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for args, result in _iter_entries(tools_log, "treg_serp"):
        if result.get("error"):
            continue
        keyword = str(result.get("keyword") or args.get("keyword") or "")
        for raw in _first_row_list(result):
            url = str(raw.get("url") or raw.get("link") or "")
            domain = str(raw.get("domain") or "")
            if not domain and url:
                from urllib.parse import urlparse

                domain = urlparse(url).hostname or ""
            position = None
            for key in ("position", "position_absolute", "rank", "rank_position"):
                if raw.get(key) is not None:
                    position = raw.get(key)
                    break
            rows.append(
                {
                    "Keyword": keyword,
                    "Posición": position,
                    "URL": url,
                    "Dominio": domain,
                    "Título": str(raw.get("title") or ""),
                    "Snippet": str(raw.get("snippet") or raw.get("description") or "")[:300],
                }
            )
    return rows


def _norm_text(value: Any) -> str:
    import unicodedata

    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text.lower()).strip()


def _host_from_url(value: Any) -> str:
    try:
        from urllib.parse import urlparse

        candidate = str(value or "")
        if not re.match(r"^https?://", candidate, re.I):
            candidate = "//" + candidate
        return _norm_text(urlparse(candidate).hostname or "").removeprefix("www.")
    except Exception:
        return ""


def _site_metrics(tools_log: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Metricas medidas del sitio objetivo, indexadas por host."""
    by_host: dict[str, dict[str, Any]] = {}

    def _row(host: str) -> dict[str, Any]:
        return by_host.setdefault(
            host,
            {
                "host": host,
                "pagespeed_mobile": None,
                "onpage_score": None,
                "jsonld": "",
                "local_pack": None,
            },
        )

    for args, result in _iter_entries(tools_log, "pagespeed_analyze"):
        if result.get("error"):
            continue
        host = _host_from_url(result.get("url") or args.get("url"))
        if not host:
            continue
        if str(result.get("strategy") or args.get("strategy")).lower() == "mobile":
            _row(host)["pagespeed_mobile"] = result.get("score")
    for args, result in _iter_entries(tools_log, "seo_onpage_audit"):
        host = _host_from_url(result.get("url") or args.get("url"))
        if not host:
            continue
        if result.get("onpage_score") is not None:
            _row(host)["onpage_score"] = result.get("onpage_score")
        if result.get("jsonld_types"):
            _row(host)["jsonld"] = _join_cell(result.get("jsonld_types"))
    for args, result in _iter_entries(tools_log, "seo_local_audit"):
        if result.get("error"):
            continue
        business = _norm_text(result.get("business") or args.get("business"))
        target = next(iter(by_host.values()), None)
        if target is None:
            host = _host_from_url(args.get("website") or "")
            target = _row(host) if host else None
        if target is not None:
            target["local_pack"] = result.get("local_pack_position")
            target["business"] = business
    return list(by_host.values())


def _match_site(brand: str, sites: list[dict[str, Any]]) -> dict[str, Any] | None:
    brand_norm = _norm_text(brand)
    if not brand_norm:
        return None
    for site in sites:
        host = site["host"]
        if brand_norm and (brand_norm in host or host.split(".")[0] in brand_norm):
            return site
        if brand_norm in _norm_text(site.get("business")):
            return site
    return None


def _first_row_list(result: Any) -> list[dict[str, Any]]:
    """Busca la primera lista de dicts dentro de la respuesta de una tool."""
    if isinstance(result, list):
        if result and isinstance(result[0], dict):
            return result
        return []
    if isinstance(result, dict):
        for key in ("rows", "results", "items", "places", "reviews", "data"):
            value = result.get(key)
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return value
        for value in result.values():
            if isinstance(value, (dict, list)):
                found = _first_row_list(value)
                if found:
                    return found
    return []


def _find_tables(text: str) -> list[dict[str, Any]]:
    lines = text.splitlines()
    tables: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|") and i + 1 < len(lines):
            sep = lines[i + 1].strip()
            if re.match(r"^\|[\s\-:|]+\|$", sep):
                headers = [c.strip() for c in line.strip("|").split("|")]
                rows: list[dict[str, str]] = []
                j = i + 2
                while j < len(lines) and lines[j].strip().startswith("|"):
                    cells = [c.strip() for c in lines[j].strip().strip("|").split("|")]
                    while len(cells) < len(headers):
                        cells.append("")
                    rows.append(dict(zip(headers, cells[: len(headers)])))
                    j += 1
                heading = ""
                for k in range(i - 1, -1, -1):
                    candidate = lines[k].strip()
                    if candidate.startswith("#") or (
                        candidate.startswith("**") and candidate.endswith("**")
                    ):
                        heading = re.sub(r"^#+\s*|^\*\*|\*\*$", "", candidate).strip()
                        break
                tables.append(
                    {"section": heading, "headers": headers, "rows": rows}
                )
                i = j
                continue
        i += 1
    return tables


def _plan_rows(response: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for table in _find_tables(response):
        headers = " ".join(table["headers"]).lower()
        if any(k in headers for k in ("acci", "impacto", "esfuerzo", "hallazgo")):
            for row in table["rows"]:
                item = {"Sección": table["section"]}
                item.update(row)
                rows.append(item)
    if rows:
        return rows
    # Fallback: lineas de la seccion de plan
    lines = response.splitlines()
    in_plan = False
    for line in lines:
        stripped = line.strip()
        if re.match(r"^#{1,4}\s+.*(plan|entregable|recomendaci)", stripped, re.I):
            in_plan = True
            continue
        if in_plan and re.match(r"^#{1,2}\s+", stripped):
            break
        if in_plan and stripped:
            rows.append({"Sección": "Plan", "Acción": stripped})
    return rows


def _key_findings(response: str, limit: int = 6) -> list[str]:
    lines = response.splitlines()
    wanted = re.compile(
        r"(resumen ejecutivo|frases que resumen|conclusi|hallazgo)", re.I
    )
    collected: list[str] = []
    in_section = False
    for line in lines:
        stripped = line.strip()
        if re.match(r"^#{1,4}\s+", stripped):
            in_section = bool(wanted.search(stripped))
            continue
        if in_section and stripped:
            cleaned = re.sub(r"^[\-\*\d\.\)\s]+", "", stripped)
            cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", cleaned)
            if len(cleaned) >= 40:
                collected.append(cleaned[:500])
                if len(collected) >= limit:
                    return collected
    # Fallback: parrafos largos del inicio
    if not collected:
        for line in lines[1:]:
            stripped = line.strip()
            if len(stripped) >= 80 and not stripped.startswith("|"):
                cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", stripped)
                collected.append(cleaned[:500])
                if len(collected) >= 3:
                    break
    return collected


def _metrics(tools_log: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    metrics: list[dict[str, str]] = []

    for args, result in _iter_entries(tools_log, "pagespeed_analyze"):
        error = result.get("error")
        if error:
            metrics.append(
                {
                    "Indicador": f"PageSpeed {args.get('strategy', '')}".strip(),
                    "Valor": "No disponible",
                    "Detalle": str(error)[:160],
                    "Fuente": "PageSpeed",
                }
            )
            continue
        metrics.append(
            {
                "Indicador": f"PageSpeed {result.get('strategy', '')}".strip(),
                "Valor": f"{result.get('score')}/100",
                "Detalle": (
                    f"LCP {result.get('lcp')} · CLS {result.get('cls')} · "
                    f"TTFB {result.get('ttfb')}"
                ),
                "Fuente": "PageSpeed",
            }
        )

    for args, result in _iter_entries(tools_log, "seo_onpage_audit"):
        if result.get("error"):
            metrics.append(
                {
                    "Indicador": f"On-page {result.get('url', args.get('url', ''))}",
                    "Valor": "Error",
                    "Detalle": str(result.get("error"))[:160],
                    "Fuente": "seo_onpage_audit",
                }
            )
            continue
        metrics.append(
            {
                "Indicador": f"On-page {result.get('url', args.get('url', ''))}",
                "Valor": f"{result.get('onpage_score')}/100",
                "Detalle": (
                    f"status {result.get('status_code')} · H1 {result.get('h1_count')} · "
                    f"checks fallidos {len(result.get('checks_failed') or [])}"
                ),
                "Fuente": "seo_onpage_audit",
            }
        )

    for _args, result in _iter_entries(tools_log, "treg_ai_citations"):
        if result.get("error"):
            continue
        failed = result.get("platforms_failed") or []
        detail = (
            f"{result.get('platforms_cited')} de "
            f"{result.get('platforms_measured')} motores medidos"
            + (" (parcial)" if result.get("partial") else "")
        )
        if failed:
            detail += f" · fallaron: {', '.join(failed)}"
        metrics.append(
            {
                "Indicador": f"Citas IA · {result.get('brand', '')}".strip(),
                "Valor": f"{result.get('citation_score')}/100",
                "Detalle": detail,
                "Fuente": "treg_ai_citations",
            }
        )

    for _args, result in _iter_entries(tools_log, "treg_share_of_voice"):
        if result.get("error"):
            continue
        share = result.get("share_of_voice") or {}
        values = list(share.values())
        tie = len(values) > 1 and max(values) == sorted(values)[-2]
        top = max(share.items(), key=lambda kv: kv[1]) if share else ("", 0)
        metrics.append(
            {
                "Indicador": "Share of Voice (IA)",
                "Valor": f"{top[0]} {top[1]}%",
                "Detalle": (
                    "Empate en el liderazgo" if tie else f"Líder: {result.get('leader')}"
                )
                + (" · medición parcial" if result.get("partial") else ""),
                "Fuente": "treg_share_of_voice",
            }
        )

    for _args, result in _iter_entries(tools_log, "seo_local_audit"):
        nap = result.get("nap") or {}
        metrics.append(
            {
                "Indicador": f"SEO local · {result.get('business', '')}".strip(),
                "Valor": (
                    f"NAP {nap.get('score')}/100"
                    if nap.get("score") is not None
                    else "NAP sin evaluar"
                ),
                "Detalle": (
                    f"Local pack {result.get('local_pack_position')} · "
                    f"Maps {((result.get('maps_place') or {}).get('name')) or 'sin ficha única'}"
                ),
                "Fuente": "seo_local_audit",
            }
        )

    for _args, result in _iter_entries(tools_log, "treg_keywords"):
        rows = _first_row_list(result)
        if rows:
            metrics.append(
                {
                    "Indicador": "Keywords medidas",
                    "Valor": str(len(rows)),
                    "Detalle": "Filas con volumen/dificultad/CPC",
                    "Fuente": "treg_keywords",
                }
            )

    return metrics


def _geo_sheet(tools_log: list[dict[str, Any]] | None) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for _args, result in _iter_entries(tools_log, "treg_ai_citations"):
        if result.get("error"):
            continue
        platforms = result.get("platforms") or {}
        for name, data in platforms.items():
            if not isinstance(data, dict):
                continue
            rows.append(
                {
                    "Tipo": "Citas IA",
                    "Consulta": result.get("prompt", ""),
                    "Motor": name,
                    "Citado": data.get("cited"),
                    "Confianza": data.get("confidence"),
                    "Estado": data.get("status", "medido"),
                    "Fuentes": _join_cell(data.get("sources"))[:600],
                    "Error": data.get("error"),
                }
            )
    for _args, result in _iter_entries(tools_log, "treg_ai_overview"):
        if result.get("error"):
            continue
        rows.append(
            {
                "Tipo": "AI Overview",
                "Consulta": result.get("keyword", ""),
                "Motor": "google_ai_overview",
                "Citado": result.get("has_ai_overview"),
                "Confianza": result.get("state"),
                "Estado": "medido",
                "Fuentes": _join_cell(result.get("sources"))[:600],
                "Error": None,
            }
        )
    return pd.DataFrame(
        rows,
        columns=["Tipo", "Consulta", "Motor", "Citado", "Confianza", "Estado", "Fuentes", "Error"],
    )


def _brand_in_text(text: str, brand_norm: str) -> bool:
    if not brand_norm:
        return False
    return (
        re.search(
            r"(?<![a-z0-9])" + re.escape(brand_norm) + r"(?![a-z0-9])",
            text,
        )
        is not None
    )


def _benchmark_sheet(tools_log: list[dict[str, Any]] | None) -> pd.DataFrame:
    """Matriz competitiva con toda la evidencia medida disponible por marca."""
    rows: list[dict[str, Any]] = []
    serp_rows = _serp_rows(tools_log)
    sites = _site_metrics(tools_log)

    for _args, result in _iter_entries(tools_log, "treg_share_of_voice"):
        if result.get("error"):
            continue
        share = result.get("share_of_voice") or {}
        values = list(share.values())
        tie = len(values) > 1 and max(values) == sorted(values)[-2]
        platforms = result.get("platforms") or {}
        for brand, pct in share.items():
            present = [
                name
                for name, data in platforms.items()
                if isinstance(data, dict) and brand in (data.get("mentioned") or [])
            ]
            aio_data = platforms.get("google_ai_overview")
            if not isinstance(aio_data, dict):
                aio = "N/D"
            elif aio_data.get("status") in (
                "skipped_budget",
                "measurement_failed",
                "empty_response",
            ):
                aio = "N/D"
            else:
                aio = "Sí" if brand in (aio_data.get("mentioned") or []) else "No"

            brand_norm = _norm_text(brand)
            best_pos = None
            best_url = ""
            for serp in serp_rows:
                haystack = " ".join(
                    [
                        serp.get("Dominio", ""),
                        serp.get("Título", ""),
                        serp.get("URL", ""),
                    ]
                )
                if not _brand_in_text(_norm_text(haystack), brand_norm):
                    continue
                pos = serp.get("Posición")
                if pos is None:
                    continue
                if best_pos is None or (isinstance(pos, (int, float)) and pos < best_pos):
                    best_pos = pos
                    best_url = serp.get("URL", "")
            site = _match_site(brand, sites)
            rows.append(
                {
                    "Marca": brand,
                    "SoV %": pct,
                    "Menciones IA": len(present),
                    "Plataformas donde aparece": _join_cell(present),
                    "Google AI Overview": aio,
                    "Mejor posición SERP": best_pos if best_pos is not None else "N/D",
                    "URL SERP": best_url or "N/D",
                    "PageSpeed mobile": (
                        site.get("pagespeed_mobile")
                        if site and site.get("pagespeed_mobile") is not None
                        else "N/D"
                    ),
                    "On-page score": (
                        site.get("onpage_score")
                        if site and site.get("onpage_score") is not None
                        else "N/D"
                    ),
                    "JSON-LD": (site.get("jsonld") or "N/D") if site else "N/D",
                    "Local pack": (
                        site.get("local_pack")
                        if site and site.get("local_pack") is not None
                        else "N/D"
                    ),
                    "Motores medidos": result.get("platforms_measured"),
                    "Motores fallidos": _join_cell(result.get("platforms_failed")),
                    "Empate": tie,
                    "Parcial": result.get("partial", False),
                }
            )

    if not rows:
        for site in sites:
            rows.append(
                {
                    "Marca": site.get("business") or site.get("host"),
                    "SoV %": "N/D",
                    "Menciones IA": "N/D",
                    "Plataformas donde aparece": "N/D",
                    "Google AI Overview": "N/D",
                    "Mejor posición SERP": "N/D",
                    "URL SERP": "N/D",
                    "PageSpeed mobile": site.get("pagespeed_mobile")
                    if site.get("pagespeed_mobile") is not None
                    else "N/D",
                    "On-page score": site.get("onpage_score")
                    if site.get("onpage_score") is not None
                    else "N/D",
                    "JSON-LD": site.get("jsonld") or "N/D",
                    "Local pack": site.get("local_pack")
                    if site.get("local_pack") is not None
                    else "N/D",
                    "Motores medidos": "N/D",
                    "Motores fallidos": "",
                    "Empate": False,
                    "Parcial": True,
                }
            )
    return pd.DataFrame(rows)


def _serp_sheet(tools_log: list[dict[str, Any]] | None) -> pd.DataFrame:
    return pd.DataFrame(
        _serp_rows(tools_log),
        columns=["Keyword", "Posición", "URL", "Dominio", "Título", "Snippet"],
    )


def _results_sheet(
    tools_log: list[dict[str, Any]] | None, tool_name: str
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for args, result in _iter_entries(tools_log, tool_name):
        if tool_name == "pagespeed_analyze":
            if not result.get("error"):
                rows.append(
                    {
                        "URL": result.get("url", args.get("url")),
                        "Estrategia": result.get("strategy"),
                        "Score": result.get("score"),
                        "LCP": result.get("lcp"),
                        "CLS": result.get("cls"),
                        "INP": result.get("inp"),
                        "TTFB": result.get("ttfb"),
                        "FCP": result.get("fcp"),
                        "Speed Index": result.get("si"),
                        "Lighthouse": result.get("lighthouse_version"),
                    }
                )
        elif tool_name == "seo_onpage_audit":
            rows.append(
                {
                    "URL": result.get("url", args.get("url")),
                    "Status": result.get("status_code"),
                    "Score": result.get("onpage_score"),
                    "Title": result.get("title"),
                    "Meta description": result.get("description"),
                    "Canonical": result.get("canonical"),
                    "H1": result.get("h1_count"),
                    "H2": result.get("h2_count"),
                    "Enlaces internos": result.get("internal_links"),
                    "Enlaces externos": result.get("external_links"),
                    "Palabras": result.get("word_count"),
                    "JSON-LD": _join_cell(result.get("jsonld_types")),
                    "hreflang": _join_cell(result.get("hreflang")),
                    "Checks fallidos": _join_cell(result.get("checks_failed")),
                    "Error": result.get("error"),
                }
            )
        elif tool_name == "seo_local_audit":
            place = result.get("maps_place") or {}
            reviews = result.get("reviews") or {}
            nap = result.get("nap") or {}
            rows.append(
                {
                    "Negocio": result.get("business"),
                    "Keyword": result.get("keyword"),
                    "Posición local pack": result.get("local_pack_position"),
                    "Ficha Maps": place.get("name"),
                    "place_id": place.get("place_id"),
                    "Dirección": place.get("address"),
                    "Teléfono": place.get("phone"),
                    "Rating": place.get("rating"),
                    "Reseñas (total)": place.get("reviews_count"),
                    "Web en ficha": place.get("website"),
                    "Reseñas analizadas": reviews.get("sample_size"),
                    "Promedio muestra": reviews.get("average_sample"),
                    "Reseñas negativas": reviews.get("negative_sample"),
                    "NAP score": nap.get("score"),
                    "Nombre en web": nap.get("name_on_site"),
                    "Teléfono en web": nap.get("phone_on_site"),
                    "Dirección en web": nap.get("address_on_site"),
                }
            )
    return pd.DataFrame(rows)


def _keywords_sheet(tools_log: list[dict[str, Any]] | None) -> pd.DataFrame:
    collected: list[dict[str, Any]] = []
    for _args, result in _iter_entries(tools_log, "treg_keywords"):
        for row in _first_row_list(result):
            collected.append(row)
    if not collected:
        return pd.DataFrame()
    return pd.DataFrame(collected)


def _tracking_sheet(tools_log: list[dict[str, Any]] | None) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for _args, result in _iter_entries(tools_log, "seo_track_keywords"):
        for kw, snap in (result.get("snapshots") or {}).items():
            if not isinstance(snap, dict):
                continue
            rows.append(
                {
                    "Proyecto": result.get("project"),
                    "Dominio": result.get("domain"),
                    "Keyword": kw,
                    "Posición": snap.get("position"),
                    "URL": snap.get("url"),
                    "Fecha": result.get("checked_at"),
                    "Error": snap.get("error"),
                }
            )
    return pd.DataFrame(rows)


def build_report_sheets(
    response: str,
    query: str,
    tools_log: list[dict[str, Any]] | None,
    cost_usd: float | None,
    business_context: dict[str, Any] | None = None,
) -> dict[str, pd.DataFrame]:
    """Genera hojas estructuradas listas para Excel."""
    from src.ui.business_impact import build_impact_model, build_impact_rows
    from src.ui.components import build_report_metadata

    meta = build_report_metadata(tools_log, cost_usd)
    metrics = _metrics(tools_log)
    findings = _key_findings(response)
    impact = build_impact_model(tools_log, business_context)
    snippet_review = build_snippet_review(response, tools_log)
    cost_summary = build_cost_summary(tools_log)

    summary_rows: list[dict[str, Any]] = [
        {"Sección": "Entrega", "Item": "Consulta", "Valor": query, "Detalle": "", "Fuente": ""},
        {"Sección": "Entrega", "Item": "Fecha", "Valor": meta["fecha"], "Detalle": "", "Fuente": ""},
        {
            "Sección": "Entrega",
            "Item": "Herramientas ejecutadas",
            "Valor": meta["total_tools"],
            "Detalle": "",
            "Fuente": "",
        },
        {
            "Sección": "Entrega",
            "Item": "Costo treg (USD)",
            "Valor": meta["costo_usd"],
            "Detalle": "",
            "Fuente": "",
        },
    ]
    for metric in metrics:
        summary_rows.append(
            {
                "Sección": "Métricas",
                "Item": metric["Indicador"],
                "Valor": metric["Valor"],
                "Detalle": metric["Detalle"],
                "Fuente": metric["Fuente"],
            }
        )
    if impact.get("available"):
        summary_rows.extend(
            [
                {
                    "Sección": "Impacto económico",
                    "Item": "Oportunidad mensual estimada (USD)",
                    "Valor": impact["monthly_revenue_opportunity"],
                    "Detalle": (
                        f"Uplift total {impact['total_uplift_pct']}% · "
                        f"{impact['monthly_sessions_uplift']} sesiones/mes adicionales"
                    ),
                    "Fuente": "Modelo de impacto (supuestos conservadores)",
                },
                {
                    "Sección": "Impacto económico",
                    "Item": "Oportunidad anual estimada (USD)",
                    "Valor": impact["annual_revenue_opportunity"],
                    "Detalle": impact["assumptions"],
                    "Fuente": "Modelo de impacto",
                },
            ]
        )
    else:
        summary_rows.append(
            {
                "Sección": "Impacto económico",
                "Item": "Cuantificación económica",
                "Valor": "Pendiente de datos del negocio",
                "Detalle": "Falta: " + ", ".join(impact.get("missing") or []),
                "Fuente": "Configurar datos en la barra lateral",
            }
        )
    for idx, finding in enumerate(findings, start=1):
        summary_rows.append(
            {
                "Sección": "Hallazgos clave",
                "Item": f"Hallazgo {idx}",
                "Valor": finding,
                "Detalle": "",
                "Fuente": "Informe",
            }
        )
    snippet_summary = snippet_review.get("summary") or {}
    summary_rows.append(
        {
            "Sección": "Snippets",
            "Item": "Revisión automática",
            "Valor": (
                f"{snippet_summary.get('total', 0)} snippets · "
                f"{snippet_summary.get('invalid', 0)} inválidos · "
                f"{snippet_summary.get('review', 0)} con advertencias · "
                f"{snippet_summary.get('with_placeholders', 0)} con placeholders"
            ),
            "Detalle": " | ".join(snippet_review.get("warnings") or [])[:500],
            "Fuente": "snippet_guard",
        }
    )

    report_lines = response.splitlines() or [""]
    full_df = pd.DataFrame(
        [
            {
                "Fecha": meta["fecha"] if i == 0 else "",
                "Consulta": query if i == 0 else "",
                "Contenido": line,
            }
            for i, line in enumerate(report_lines)
        ]
    )

    plan = pd.DataFrame(_plan_rows(response))
    methodology = pd.DataFrame(
        [
            {
                "Fecha": meta["fecha"],
                "Consulta": query,
                "Costo total (USD)": meta["costo_usd"],
                "Herramientas ejecutadas": meta["total_tools"],
                "Metodologia": meta["metodologia"],
            }
        ]
    )
    tools_rows = meta["herramientas"] or [
        {"herramienta": "(sin herramientas)", "argumentos": "", "costo_usd": 0.0}
    ]
    sources_df = pd.DataFrame(tools_rows).rename(
        columns={
            "herramienta": "Herramienta",
            "argumentos": "Argumentos",
            "costo_usd": "Costo USD",
        }
    )
    urls_df = pd.DataFrame({"URL fuente": meta["fuentes"]})
    cost_df = pd.DataFrame(cost_summary["rows"])
    if cost_df.empty:
        cost_df = pd.DataFrame(
            [{"Herramienta": "(sin herramientas)", "Llamadas": 0, "Costo (USD)": 0.0}]
        )
    else:
        cost_df = pd.concat(
            [
                cost_df,
                pd.DataFrame(
                    [
                        {
                            "Herramienta": "TOTAL",
                            "Llamadas": cost_summary["calls"],
                            "Costo (USD)": cost_summary["total_usd"],
                        }
                    ]
                ),
            ],
            ignore_index=True,
        )
    snippets_df = pd.DataFrame(
        snippet_review.get("snippets") or [],
        columns=[
            "Sección",
            "Tipo",
            "Estado",
            "Válido",
            "URLs",
            "URLs bloqueadas",
            "Placeholders",
            "Advertencias",
            "Vista previa",
        ],
    )

    sheets = {
        "Resumen ejecutivo": pd.DataFrame(summary_rows),
        "Impacto económico": pd.DataFrame(build_impact_rows(impact)),
        "GEO": _geo_sheet(tools_log),
        "Benchmark": _benchmark_sheet(tools_log),
        "SERP": _serp_sheet(tools_log),
        "Rendimiento": _results_sheet(tools_log, "pagespeed_analyze"),
        "On-page": _results_sheet(tools_log, "seo_onpage_audit"),
        "Keywords": _keywords_sheet(tools_log),
        "Tracking": _tracking_sheet(tools_log),
        "Local": _results_sheet(tools_log, "seo_local_audit"),
        "Plan de acción": plan,
        "Snippets": snippets_df,
        "Costos": cost_df,
        "Analisis SEO": full_df,
        "Metodologia": methodology,
        "Fuentes": sources_df,
    }
    if not urls_df.empty and meta["fuentes"]:
        sheets["URLs fuente"] = urls_df
    return sheets


def build_executive_summary(
    response: str,
    tools_log: list[dict[str, Any]] | None = None,
    business_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resumen tipado para PDF/pagina Informe."""
    from src.ui.business_impact import build_impact_model

    return {
        "metrics": _metrics(tools_log),
        "findings": _key_findings(response),
        "plan_rows": _plan_rows(response)[:12],
        "impact": build_impact_model(tools_log, business_context),
        "snippets": build_snippet_review(response, tools_log),
        "cost": build_cost_summary(tools_log),
    }
