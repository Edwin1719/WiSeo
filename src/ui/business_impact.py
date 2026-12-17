"""Modelo determinista y transparente de cuantificacion economica.

Convierte las metricas medidas (PageSpeed, GEO, on-page, local) en una
oportunidad estimada de sesiones e ingresos usando datos del negocio
aportados por el usuario y supuestos conservadores explicitos.
"""

from __future__ import annotations

import re
from typing import Any

# Supuestos conservadores de uplift mensual por palanca.
UPLIFT_PERFORMANCE_PCT = 10.0
UPLIFT_GEO_HIGH_PCT = 8.0
UPLIFT_GEO_MEDIUM_PCT = 4.0
UPLIFT_ONPAGE_PCT = 5.0
UPLIFT_LOCAL_PCT = 5.0
MAX_TOTAL_UPLIFT_PCT = 25.0

INPUT_KEYS = {
    "monthly_organic_sessions": "Sesiones orgánicas/mes",
    "conversion_rate_pct": "Tasa de conversión (%)",
    "avg_order_value": "Ticket promedio / valor por conversión (USD)",
}


def _to_float(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", "."))
        if match:
            try:
                return float(match.group())
            except ValueError:
                return None
    return None


def _seconds(value: Any) -> float | None:
    number = _to_float(value)
    if number is None:
        return None
    if isinstance(value, str) and "ms" in value.lower() and "s" not in value.lower():
        return number / 1000.0
    return number


def _iter(tools_log: list[dict[str, Any]] | None, name: str):
    for tc in tools_log or []:
        if not isinstance(tc, dict) or tc.get("name") != name:
            continue
        result = tc.get("result")
        if isinstance(result, dict):
            yield result


def _normalize_inputs(business_context: dict[str, Any] | None) -> tuple[dict[str, float], list[str]]:
    raw = business_context or {}
    values: dict[str, float] = {}
    missing: list[str] = []
    for key, label in INPUT_KEYS.items():
        value = _to_float(raw.get(key))
        if value is None or value <= 0:
            missing.append(label)
        else:
            values[key] = value
    return values, missing


def _detect_levers(tools_log: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    levers: list[dict[str, Any]] = []

    perf_score: float | None = None
    perf_cls: float | None = None
    perf_lcp: float | None = None
    for result in _iter(tools_log, "pagespeed_analyze"):
        if result.get("error"):
            continue
        score = _to_float(result.get("score"))
        cls = _to_float(result.get("cls"))
        lcp = _seconds(result.get("lcp"))
        if score is not None and (perf_score is None or score < perf_score):
            perf_score = score
        if cls is not None and (perf_cls is None or cls > perf_cls):
            perf_cls = cls
        if lcp is not None and (perf_lcp is None or lcp > perf_lcp):
            perf_lcp = lcp
    perf_triggered = (
        (perf_score is not None and perf_score < 50)
        or (perf_cls is not None and perf_cls > 0.25)
        or (perf_lcp is not None and perf_lcp > 4.0)
    )
    if perf_triggered:
        observed = []
        if perf_score is not None:
            observed.append(f"score {perf_score:g}/100")
        if perf_cls is not None:
            observed.append(f"CLS {perf_cls:g}")
        if perf_lcp is not None:
            observed.append(f"LCP {perf_lcp:g}s")
        levers.append(
            {
                "Palanca": "Rendimiento / Core Web Vitals",
                "Señal medida": ", ".join(observed),
                "Uplift %": UPLIFT_PERFORMANCE_PCT,
                "Supuesto": (
                    "Recuperación conservadora de tráfico por mejora de "
                    "LCP/CLS/score móvil (<50). Ajustable con datos reales."
                ),
            }
        )

    citation_scores: list[float] = []
    for result in _iter(tools_log, "treg_ai_citations"):
        if result.get("error"):
            continue
        score = _to_float(result.get("citation_score"))
        if score is not None:
            citation_scores.append(score)
    if citation_scores:
        worst = min(citation_scores)
        if worst < 70:
            uplift = UPLIFT_GEO_HIGH_PCT
        elif worst < 100:
            uplift = UPLIFT_GEO_MEDIUM_PCT
        else:
            uplift = 0.0
        if uplift:
            levers.append(
                {
                    "Palanca": "Visibilidad GEO en motores de IA",
                    "Señal medida": f"Citation Score mínimo {worst:g}/100",
                    "Uplift %": uplift,
                    "Supuesto": (
                        "Ganancia conservadora de sesiones al aumentar citas "
                        "en motores de IA y respuestas conversacionales."
                    ),
                }
            )

    onpage_problem = False
    onpage_observed: list[str] = []
    for result in _iter(tools_log, "seo_onpage_audit"):
        if result.get("error"):
            onpage_problem = True
            onpage_observed.append("error de auditoría")
            continue
        score = _to_float(result.get("onpage_score"))
        h1 = result.get("h1_count")
        canonical = result.get("canonical")
        jsonld = result.get("jsonld_types") or []
        if (
            (score is not None and score < 90)
            or h1 == 0
            or not canonical
            or not jsonld
        ):
            onpage_problem = True
            if score is not None and score < 90:
                onpage_observed.append(f"on-page {score:g}/100")
            if h1 == 0:
                onpage_observed.append("sin H1")
            if not canonical:
                onpage_observed.append("sin canonical")
            if not jsonld:
                onpage_observed.append("sin JSON-LD")
    if onpage_problem:
        levers.append(
            {
                "Palanca": "On-page / datos estructurados",
                "Señal medida": ", ".join(onpage_observed[:3]),
                "Uplift %": UPLIFT_ONPAGE_PCT,
                "Supuesto": (
                    "Mejora conservadora de CTR/tráfico al corregir señales "
                    "on-page y schema detectadas."
                ),
            }
        )

    local_problem = False
    local_observed: list[str] = []
    for result in _iter(tools_log, "seo_local_audit"):
        nap = result.get("nap") or {}
        nap_score = _to_float(nap.get("score"))
        if (
            (nap_score is not None and nap_score < 80)
            or result.get("local_pack_position") is None
            or result.get("maps_place") is None
        ):
            local_problem = True
            if nap_score is not None:
                local_observed.append(f"NAP {nap_score:g}/100")
            if result.get("maps_place") is None:
                local_observed.append("ficha Maps no resoluble")
            if result.get("local_pack_position") is None:
                local_observed.append("sin posición local pack")
    if local_problem:
        levers.append(
            {
                "Palanca": "SEO local / entidad Google Maps",
                "Señal medida": ", ".join(local_observed[:3]),
                "Uplift %": UPLIFT_LOCAL_PCT,
                "Supuesto": (
                    "Ganancia conservadora de tráfico local al completar NAP "
                    "y ficha de Google Maps."
                ),
            }
        )

    return levers


def build_impact_model(
    tools_log: list[dict[str, Any]] | None,
    business_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Calcula la oportunidad económica mensual/anual con supuestos visibles."""
    values, missing = _normalize_inputs(business_context)
    levers = _detect_levers(tools_log)

    if missing:
        return {
            "available": False,
            "missing": missing,
            "levers": levers,
            "inputs": values,
        }

    sessions = values["monthly_organic_sessions"]
    conversion = values["conversion_rate_pct"] / 100.0
    aov = values["avg_order_value"]
    baseline_conversions = sessions * conversion
    baseline_revenue = baseline_conversions * aov

    rows: list[dict[str, Any]] = []
    total_uplift_pct = 0.0
    for lever in levers:
        uplift_pct = float(lever["Uplift %"])
        total_uplift_pct = min(MAX_TOTAL_UPLIFT_PCT, total_uplift_pct + uplift_pct)
        uplift_sessions = sessions * uplift_pct / 100.0
        monthly = uplift_sessions * conversion * aov
        rows.append(
            {
                "Palanca": lever["Palanca"],
                "Señal medida": lever["Señal medida"],
                "Uplift %": uplift_pct,
                "Sesiones/mes adicionales": round(uplift_sessions, 1),
                "Ingresos/mes (USD)": round(monthly, 2),
                "Ingresos/año (USD)": round(monthly * 12, 2),
                "Supuesto": lever["Supuesto"],
            }
        )

    # Si el cap global recorta, recalcular el total mostrado
    summed_uplift_pct = sum(float(lever["Uplift %"]) for lever in levers)
    effective_uplift_pct = min(MAX_TOTAL_UPLIFT_PCT, summed_uplift_pct)
    if effective_uplift_pct != summed_uplift_pct and rows:
        factor = effective_uplift_pct / summed_uplift_pct if summed_uplift_pct else 0
        for row in rows:
            row["Uplift %"] = round(row["Uplift %"] * factor, 2)
            sessions_rows = float(row["Sesiones/mes adicionales"]) * factor
            row["Sesiones/mes adicionales"] = round(sessions_rows, 1)
            monthly = sessions_rows * conversion * aov
            row["Ingresos/mes (USD)"] = round(monthly, 2)
            row["Ingresos/año (USD)"] = round(monthly * 12, 2)

    monthly_sessions_uplift = sessions * effective_uplift_pct / 100.0
    monthly_revenue = monthly_sessions_uplift * conversion * aov
    return {
        "available": True,
        "missing": [],
        "inputs": {
            "monthly_organic_sessions": sessions,
            "conversion_rate_pct": values["conversion_rate_pct"],
            "avg_order_value": aov,
        },
        "baseline": {
            "monthly_conversions": round(baseline_conversions, 1),
            "monthly_revenue": round(baseline_revenue, 2),
        },
        "levers": rows,
        "total_uplift_pct": round(effective_uplift_pct, 2),
        "monthly_sessions_uplift": round(monthly_sessions_uplift, 1),
        "monthly_revenue_opportunity": round(monthly_revenue, 2),
        "annual_revenue_opportunity": round(monthly_revenue * 12, 2),
        "assumptions": (
            "Modelo conservador: uplift sobre sesiones orgánicas actuales, "
            "misma conversión y ticket; no descuenta costos de implementación "
            "ni cambio de estacionalidad. Usar como orden de magnitud, no como garantía."
        ),
    }


def build_impact_rows(impact: dict[str, Any]) -> list[dict[str, Any]]:
    """Aplana el modelo en filas legibles para Excel/PDF."""
    if not impact.get("available"):
        missing = ", ".join(impact.get("missing") or [])
        return [
            {
                "Sección": "Datos faltantes",
                "Item": "Inputs requeridos",
                "Valor": missing,
                "Detalle": "Configura los datos del negocio en la barra lateral (Chat).",
            }
        ]
    rows: list[dict[str, Any]] = [
        {
            "Sección": "Supuestos base",
            "Item": "Sesiones orgánicas/mes",
            "Valor": impact["inputs"]["monthly_organic_sessions"],
            "Detalle": "",
        },
        {
            "Sección": "Supuestos base",
            "Item": "Tasa de conversión (%)",
            "Valor": impact["inputs"]["conversion_rate_pct"],
            "Detalle": "",
        },
        {
            "Sección": "Supuestos base",
            "Item": "Ticket promedio (USD)",
            "Valor": impact["inputs"]["avg_order_value"],
            "Detalle": "",
        },
        {
            "Sección": "Resumen",
            "Item": "Uplift total aplicado (%)",
            "Valor": impact["total_uplift_pct"],
            "Detalle": impact["assumptions"],
        },
        {
            "Sección": "Resumen",
            "Item": "Sesiones adicionales/mes",
            "Valor": impact["monthly_sessions_uplift"],
            "Detalle": "",
        },
        {
            "Sección": "Resumen",
            "Item": "Oportunidad mensual (USD)",
            "Valor": impact["monthly_revenue_opportunity"],
            "Detalle": "",
        },
        {
            "Sección": "Resumen",
            "Item": "Oportunidad anual (USD)",
            "Valor": impact["annual_revenue_opportunity"],
            "Detalle": "",
        },
    ]
    for lever in impact.get("levers") or []:
        rows.append(
            {
                "Sección": "Palanca",
                "Item": lever["Palanca"],
                "Valor": lever["Ingresos/mes (USD)"],
                "Detalle": (
                    f"{lever['Señal medida']} · uplift {lever['Uplift %']}% · "
                    f"{lever['Sesiones/mes adicionales']} sesiones/mes"
                ),
            }
        )
    return rows
