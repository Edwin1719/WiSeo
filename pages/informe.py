"""
Pagina dedicada para visualizar el informe SEO + GEO completo.
Se alimenta del ultimo analisis generado en la sesion del chat.
"""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from src.ui.components import (
    build_report_metadata,
    export_to_excel,
    export_to_pdf,
)
from src.ui.report_builder import build_executive_summary

st.set_page_config(
    page_title="Informe SEO + GEO",
    page_icon="📄",
    layout="wide",
)

# ── Recuperar ultimo informe ──
report = st.session_state.get("last_report", "")
query = st.session_state.get("last_query", "")
report_meta = st.session_state.get("last_report_meta") or {}
tools_log = report_meta.get("tools_log") or []
business_context = report_meta.get("business_context") or {}
meta = build_report_metadata(tools_log)
summary = build_executive_summary(
    report, tools_log, business_context=business_context
)

st.title("📄 Informe Completo SEO + GEO")
st.caption("Visualizacion dedicada del ultimo analisis generado por el agente")

if not report:
    st.info(
        "Aun no hay un informe generado. "
        "Ve al **Chat** y haz una consulta de analisis SEO para generar tu primer informe."
    )
    st.page_link("streamlit_app.py", label="💬 Ir al Chat", icon="💬")
    st.stop()

# ── Metadata ──
cola, colb, colc, cold = st.columns(4)
with cola:
    st.metric("Fecha", datetime.now().strftime("%d/%m/%Y %H:%M"))
with colb:
    word_count = len(report.split())
    st.metric("Palabras", f"{word_count:,}")
with colc:
    st.metric("Tools ejecutadas", meta["total_tools"])
with cold:
    st.metric("Costo treg (USD)", f"${meta['costo_usd']:.4f}")

# ── Cuantificación económica ──
impact = summary.get("impact") or {}
if impact.get("available"):
    with st.expander("💰 Cuantificación económica (estimación)", expanded=True):
        st.metric(
            "Oportunidad mensual estimada",
            f"${impact['monthly_revenue_opportunity']:,.2f} USD",
        )
        st.metric(
            "Oportunidad anual estimada",
            f"${impact['annual_revenue_opportunity']:,.2f} USD",
        )
        st.caption(impact["assumptions"])
        if impact.get("levers"):
            st.dataframe(impact["levers"], use_container_width=True, hide_index=True)
elif impact:
    st.info(
        "Cuantificación económica pendiente: configura sesiones orgánicas, "
        "conversión y ticket en la barra lateral del Chat. Falta: "
        + ", ".join(impact.get("missing") or [])
    )

# ── Revisión automática de snippets ──
snippet_review = summary.get("snippets") or {}
if snippet_review.get("snippets"):
    counts = snippet_review.get("summary") or {}
    needs_review = bool(
        counts.get("invalid") or counts.get("review") or counts.get("with_placeholders")
    )
    with st.expander("🧩 Revisión automática de snippets", expanded=needs_review):
        counts = snippet_review.get("summary") or {}
        st.caption(
            f"{counts.get('total', 0)} snippets · "
            f"{counts.get('invalid', 0)} inválidos · "
            f"{counts.get('review', 0)} con advertencias · "
            f"{counts.get('with_placeholders', 0)} con placeholders · "
            "robots.txt "
            + ("medido" if counts.get("robots_checked") else "no medido (validación limitada)")
        )
        for warning in snippet_review.get("warnings") or []:
            st.warning(warning)
        st.dataframe(
            snippet_review["snippets"],
            use_container_width=True,
            hide_index=True,
        )

# ── Metodologia y fuentes ──
with st.expander("🧾 Metodología, fuentes y costo", expanded=False):
    st.markdown(f"**{meta['metodologia']}**")
    if meta["herramientas"]:
        st.dataframe(
            meta["herramientas"],
            use_container_width=True,
            hide_index=True,
        )
    if meta["fuentes"]:
        st.markdown("**URLs fuente**")
        for source in meta["fuentes"]:
            st.markdown(f"- {source}")

if query:
    with st.expander("🔍 Consulta original", expanded=False):
        st.markdown(f"> {query}")

# ── Botones de descarga ──
col_xlsx, col_pdf = st.columns([1, 1])
with col_xlsx:
    xlsx = export_to_excel(
        report, query, tools_log=tools_log, business_context=business_context
    )
    st.download_button(
        "📥 Descargar Excel",
        xlsx,
        file_name=f"seo_informe_{datetime.now():%Y%m%d_%H%M}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
with col_pdf:
    pdf = export_to_pdf(
        report, query, tools_log=tools_log, business_context=business_context
    )
    st.download_button(
        "📕 Descargar PDF",
        pdf,
        file_name=f"seo_informe_{datetime.now():%Y%m%d_%H%M}.pdf",
        mime="application/pdf",
        use_container_width=True,
    )

st.divider()

# ── Informe completo en formato legible ──
st.markdown(report)

# ── Footer ──
st.divider()
st.caption(
    f"Wiseo v0.10 — Informe generado el {datetime.now():%Y-%m-%d %H:%M}. "
    "Datos de DeepSeek V4, Wigolo, treg y Google PageSpeed Insights; "
    "metodología, fuentes y costo incluidos en las exportaciones."
)
