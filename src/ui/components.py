"""
Componentes UI reutilizables para el SEO Agent.

Cards de metricas, tablas de keywords, visualizaciones de datos SEO.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


# ============================================================
# Metric Cards
# ============================================================

def metric_card(
    label: str,
    value: str | int | float,
    delta: str | None = None,
    *,
    icon: str = "",
    help_text: str = "",
) -> None:
    """Muestra una metrica con estilo de card."""
    delta_color = "normal"
    if delta and delta.startswith("+"):
        delta_color = "normal"
    elif delta and delta.startswith("-"):
        delta_color = "inverse"

    label_text = f"{icon} {label}" if icon else label
    st.metric(
        label=label_text,
        value=value,
        delta=delta,
        delta_color=delta_color,
        border=True,
        help=help_text or None,
    )


def kpi_row(metrics: list[dict]) -> None:
    """Fila de KPIs en cards horizontales.

    Cada dict debe tener: label, value. Opcional: delta, icon.
    """
    with st.container():
        cols = st.columns(len(metrics))
        for col, m in zip(cols, metrics):
            with col:
                metric_card(
                    label=m["label"],
                    value=m["value"],
                    delta=m.get("delta"),
                    icon=m.get("icon", ""),
                    help_text=m.get("help", ""),
                )


# ============================================================
# Keyword Research Display
# ============================================================

def keyword_table(keywords_data: list[dict]) -> None:
    """Tabla de keywords con metricas SEO.

    Espera lista de dicts con keys como:
    keyword, search_volume, difficulty, cpc, competition
    """
    if not keywords_data:
        st.info("No hay datos de keywords para mostrar.")
        return

    df = pd.DataFrame(keywords_data)

    # Renombrar columnas para display
    column_map = {
        "keyword": "Keyword",
        "search_volume": "Vol. Búsqueda",
        "difficulty": "Dificultad",
        "cpc": "CPC (USD)",
        "competition": "Competencia",
        "monthly_searches": "Vol. Mensual",
    }

    display_cols = [c for c in column_map if c in df.columns]
    df_display = df[display_cols].rename(columns=column_map)

    # Formatear numeros
    st_col_config = {}
    for col_name in df_display.columns:
        if "Vol." in col_name or "CPC" in col_name:
            st_col_config[col_name] = st.column_config.NumberColumn(format="%,d")
        elif "Dificultad" in col_name:
            st_col_config[col_name] = st.column_config.ProgressColumn(
                format="%d", min_value=0, max_value=100
            )
        elif "Competencia" in col_name:
            st_col_config[col_name] = st.column_config.NumberColumn(format="%.2f")

    st.dataframe(
        df_display,
        use_container_width=True,
        hide_index=True,
        column_config=st_col_config or None,
    )


# ============================================================
# SERP Results Display
# ============================================================

def serp_results_table(serp_data: list[dict]) -> None:
    """Tabla de resultados SERP: posicion, titulo, URL, tipo."""
    if not serp_data:
        st.info("No hay datos SERP para mostrar.")
        return

    df = pd.DataFrame(serp_data)

    # Seleccionar columnas utiles
    cols = []
    for c in ["position", "rank_position", "title", "url", "description", "type"]:
        if c in df.columns:
            cols.append(c)

    if not cols:
        st.dataframe(df, use_container_width=True, hide_index=True)
        return

    df_display = df[cols].rename(columns={
        "position": "#",
        "rank_position": "#",
        "title": "Título",
        "url": "URL",
        "description": "Descripción",
        "type": "Tipo",
    })

    st.dataframe(
        df_display,
        use_container_width=True,
        hide_index=True,
        column_config={
            "#": st.column_config.NumberColumn(width="small"),
            "URL": st.column_config.LinkColumn(width="medium"),
        },
    )


# ============================================================
# Domain Overview Card
# ============================================================

def domain_overview_card(domain: str, overview: dict) -> None:
    """Card resumen de un dominio con KPIs principales."""
    with st.container(border=True):
        st.subheader(f":globe_with_meridians: {domain}")

        metrics = []

        if "organic_traffic" in overview:
            metrics.append({
                "label": "Tráfico Orgánico",
                "value": f"{overview['organic_traffic']:,}",
                "icon": ":material/trending_up:",
            })
        if "traffic_cost" in overview:
            metrics.append({
                "label": "Valor Tráfico",
                "value": f"${overview['traffic_cost']:,.0f}",
                "icon": ":material/payments:",
            })
        if "total_keywords" in overview:
            metrics.append({
                "label": "Keywords",
                "value": f"{overview['total_keywords']:,}",
                "icon": ":material/search:",
            })
        if "backlinks_count" in overview or "backlinks" in overview:
            bl = overview.get("backlinks_count", overview.get("backlinks", 0))
            metrics.append({
                "label": "Backlinks",
                "value": f"{bl:,}",
                "icon": ":material/link:",
            })

        if metrics:
            kpi_row(metrics)
        else:
            st.json(overview)


# ============================================================
# Backlinks Display
# ============================================================

def backlinks_table(backlinks_data: list[dict]) -> None:
    """Tabla de backlinks con fuente, anchor, tipo."""
    if not backlinks_data:
        st.info("No hay datos de backlinks.")
        return

    df = pd.DataFrame(backlinks_data)

    rename = {
        "source": "Origen",
        "target": "Destino",
        "anchor": "Anchor Text",
        "type": "Tipo",
        "domain_authority": "DA",
        "page_authority": "PA",
        "first_seen": "Primera vez",
        "last_seen": "Última vez",
    }

    display_cols = [c for c in rename if c in df.columns]
    df_display = df[display_cols].rename(columns=rename)

    st.dataframe(
        df_display,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Origen": st.column_config.LinkColumn(width="medium"),
            "DA": st.column_config.NumberColumn(width="small"),
        },
    )


# ============================================================
# Rank Tracking Chart
# ============================================================

def rank_tracking_chart(
    keyword_ranks: dict[str, list[dict]],
    *,
    height: int = 400,
) -> None:
    """Grafico de evolucion de rankings por keyword.

    keyword_ranks: {"keyword": [{"date": ..., "position": ...}, ...]}
    """
    if not keyword_ranks:
        st.info("No hay datos de rank tracking.")
        return

    fig = go.Figure()

    for kw, data in keyword_ranks.items():
        dates = [d.get("date", d.get("datetime", "")) for d in data]
        positions = [d.get("position", d.get("rank", 0)) for d in data]
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=positions,
                mode="lines+markers",
                name=kw,
                hovertemplate="%{x}<br>Posición: %{y}",
            )
        )

    fig.update_layout(
        title="Evolución de Rankings",
        yaxis=dict(
            title="Posición",
            autorange="reversed",  # #1 arriba
            dtick=5,
        ),
        height=height,
        margin=dict(l=20, r=20, t=40, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )

    st.plotly_chart(fig, use_container_width=True)


# ============================================================
# Tool Call Status Display
# ============================================================

def tool_call_status(tool_name: str, args: str = "", status: str = "running") -> None:
    """Muestra el estado de una tool call durante la ejecucion del agente."""
    status_icon = {
        "running": ":material/hourglass_top:",
        "done": ":material/check_circle:",
        "error": ":material/error:",
    }

    icon = status_icon.get(status, ":material/circle:")
    color = {"running": "orange", "done": "green", "error": "red"}.get(status, "gray")

    label = {
        "wigolo_search": f"Buscando: {args}",
        "wigolo_fetch": f"Cargando: {args}",
        "wigolo_extract": f"Extrayendo: {args}",
        "wigolo_crawl": f"Crawleando: {args}",
        "wigolo_research": f"Investigando: {args}",
        "treg_keywords": f"Keywords (treg): {args}",
        "treg_keyword_ideas": f"Ideas de keywords (treg): {args}",
        "treg_domain_overview": f"Dominio (treg): {args}",
        "treg_serp": f"SERP (treg): {args}",
        "treg_backlinks_summary": f"Backlinks (treg): {args}",
        "treg_backlinks_profile": f"Dominios de referencia (treg): {args}",
        "treg_ai_citations": f"Citas en motores de IA (medido): {args}",
        "treg_ai_overview": f"AI Overview real (medido): {args}",
        "treg_share_of_voice": f"Share of Voice en IA (medido): {args}",
        "treg_local_pack": f"Local pack (treg): {args}",
        "seo_track_keywords": f"Rastreando keywords: {args}",
        "seo_rank_history": f"Historial de ranking: {args}",
        "seo_onpage_audit": f"Auditoria on-page: {args}",
        "seo_local_audit": f"Auditoria SEO local: {args}",
        "pagespeed_analyze": f"PageSpeed: {args}",
    }.get(tool_name, f"{tool_name}: {args}")

    st.markdown(f":{color}[{icon}] {label}")


# ============================================================
# PageSpeed Results Card
# ============================================================

def pagespeed_card(data: dict) -> None:
    """Muestra resultados de PageSpeed Insights con score y metricas."""
    score = data.get("score", 0)
    strategy = data.get("strategy", "mobile").capitalize()

    color = "#22C55E" if score >= 90 else "#EAB308" if score >= 50 else "#EF4444"
    label = "Bueno" if score >= 90 else "Mejorable" if score >= 50 else "Pobre"

    st.markdown(f"""
    <div style='border:1px solid #e0e0e0;border-radius:12px;padding:16px;margin:8px 0'>
        <div style='display:flex;align-items:center;gap:16px;margin-bottom:12px'>
            <div style='
                width:72px;height:72px;border-radius:50%;
                background:conic-gradient({color} {score}%, #e0e0e0 {score}%);
                display:flex;align-items:center;justify-content:center;
                font-size:1.5rem;font-weight:700;color:{color};
            '>{score}</div>
            <div>
                <div style='font-weight:600;font-size:1rem'>PageSpeed Score</div>
                <div style='color:{color};font-weight:500'>{label} ({strategy})</div>
                <div style='font-size:0.75rem;color:#888'>Lighthouse v{data.get("lighthouse_version","")}</div>
            </div>
        </div>
        <div style='display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px'>
    """, unsafe_allow_html=True)

    metrics = [
        ("LCP", data.get("lcp"), "Largest Contentful Paint"),
        ("CLS", data.get("cls"), "Cumulative Layout Shift"),
        ("INP", data.get("inp"), "Interaction to Next Paint"),
        ("TTFB", data.get("ttfb"), "Time to First Byte"),
        ("FCP", data.get("fcp"), "First Contentful Paint"),
        ("SI", data.get("si"), "Speed Index"),
    ]
    for name, value, help_text in metrics:
        val = value or "—"
        st.markdown(
            f"<div style='background:#f5f5f5;border-radius:8px;padding:8px;text-align:center'>"
            f"  <div style='font-size:0.7rem;color:#888'>{name}</div>"
            f"  <div style='font-weight:600;font-size:0.95rem'>{val}</div>"
            f"  <div style='font-size:0.6rem;color:#aaa'>{help_text}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

    st.markdown("</div></div>", unsafe_allow_html=True)


# ============================================================
# Report Metadata — metodologia, fuentes y costo
# ============================================================

REPORT_METHODOLOGY = (
    "Wigolo se usa para investigacion web, lectura y analisis cualitativo (gratuito). "
    "treg se usa para datos medidos con costo por llamada (volumen, backlinks, SERP, "
    "GEO en motores de IA, local y auditoria on-page); el costo real de cada tool se "
    "registra por separado. Google PageSpeed Insights mide rendimiento. Los snapshots "
    "y el historial de ranking viven en SQLite local (data/wiseo.db). Los resultados "
    "marcados como 'measured' provienen de motores/proveedores reales; las estimaciones "
    "basadas en busqueda web se etiquetan como tales. Los datos tienen fecha de consulta "
    "y pueden variar con el tiempo."
)

_ARG_KEYS = (
    "url",
    "domain",
    "keyword",
    "keywords",
    "brand",
    "competitors",
    "business",
    "website",
    "location",
    "query",
    "project",
    "place_id",
)

_URL_RE = re.compile(r'https?://[^\s"\'\],;]+')


def _summarize_args(arguments: Any) -> str:
    try:
        args = (
            json.loads(arguments)
            if isinstance(arguments, str)
            else (arguments or {})
        )
    except Exception:
        return str(arguments)[:180]
    if not isinstance(args, dict):
        return str(args)[:180]
    parts: list[str] = []
    for key in _ARG_KEYS:
        if key in args and args[key] not in (None, "", []):
            value = args[key]
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            parts.append(f"{key}={value}")
    if not parts:
        parts = [f"{k}={v}" for k, v in list(args.items())[:3]]
    return "; ".join(parts)[:200]


def build_report_metadata(
    tools_log: list[dict[str, Any]] | None = None,
    cost_usd: float | None = None,
) -> dict[str, Any]:
    """Construye metodologia, fuentes, herramientas y costo del informe."""
    tools: list[dict[str, Any]] = []
    sources: list[str] = []
    total = 0.0

    for tc in tools_log or []:
        if not isinstance(tc, dict):
            continue
        name = str(tc.get("name") or "")
        try:
            cost = float(tc.get("cost_usd") or 0.0)
        except (TypeError, ValueError):
            cost = 0.0
        total += cost
        arg_summary = _summarize_args(tc.get("arguments"))
        tools.append(
            {
                "herramienta": name,
                "argumentos": arg_summary,
                "costo_usd": round(cost, 6),
            }
        )
        raw_args = str(tc.get("arguments") or "")
        for url in _URL_RE.findall(raw_args):
            url = url.rstrip(".,;)")
            if url not in sources:
                sources.append(url)
        logged_sources = tc.get("sources")
        if isinstance(logged_sources, list):
            for src in logged_sources:
                if (
                    isinstance(src, str)
                    and src.startswith("http")
                    and src not in sources
                ):
                    sources.append(src)

    if cost_usd is not None:
        try:
            total = float(cost_usd)
        except (TypeError, ValueError):
            pass

    return {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "herramientas": tools,
        "total_tools": len(tools),
        "costo_usd": round(total, 6),
        "fuentes": sources[:30],
        "metodologia": REPORT_METHODOLOGY,
    }


# ============================================================
# Excel Export
# ============================================================

def export_to_excel(
    response: str,
    query: str = "",
    tools_log: list[dict[str, Any]] | None = None,
    cost_usd: float | None = None,
    business_context: dict[str, Any] | None = None,
) -> bytes:
    """Genera Excel estructurado: resumen ejecutivo, hojas por área y metodologia."""
    import io

    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter

    from src.ui.report_builder import build_report_sheets

    sheets = build_report_sheets(
        response, query, tools_log, cost_usd, business_context=business_context
    )

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for sheet_name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=sheet_name[:31], index=False)

        for sheet_name, sheet in writer.sheets.items():
            for col_idx, column_cells in enumerate(sheet.columns, start=1):
                header = column_cells[0].value if column_cells else ""
                max_len = max(
                    [len(str(header or ""))]
                    + [len(str(c.value or "")) for c in list(column_cells[1:])[:200]]
                )
                width = min(max(12, max_len + 2), 110)
                sheet.column_dimensions[get_column_letter(col_idx)].width = width
                for row in sheet.iter_rows(min_row=2):
                    for cell in row:
                        cell.alignment = Alignment(wrap_text=True, vertical="top")
    return buf.getvalue()


# ============================================================
# PDF Export
# ============================================================

def export_to_pdf(
    response: str,
    query: str = "",
    url: str = "",
    tools_log: list[dict[str, Any]] | None = None,
    cost_usd: float | None = None,
    business_context: dict[str, Any] | None = None,
) -> bytes:
    """Genera un PDF profesional desde el markdown del agente usando fpdf2 + fuente Unicode."""
    import io

    from fpdf import FPDF

    now = datetime.now()
    meta = build_report_metadata(tools_log, cost_usd)

    # ── Fuentes Unicode del sistema (Windows) ──
    _FONT_DIR = "C:/Windows/Fonts"

    pdf = FPDF()
    pdf.add_font("UI", "", f"{_FONT_DIR}/segoeui.ttf", uni=True)
    pdf.add_font("UI", "B", f"{_FONT_DIR}/segoeuib.ttf", uni=True)
    pdf.add_font("UI", "I", f"{_FONT_DIR}/segoeuii.ttf", uni=True)
    pdf.set_auto_page_break(auto=True, margin=20)

    # ── Colores corporativos ──
    BLUE = (0, 102, 255)
    DARK = (42, 42, 42)
    GRAY = (136, 136, 136)
    LIGHT_BG = (240, 246, 255)

    # ── Helpers ──
    def _write_header() -> None:
        pdf.set_font("UI", "B", 18)
        pdf.set_text_color(*BLUE)
        pdf.cell(0, 10, "Wiseo", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("UI", "", 9)
        pdf.set_text_color(*GRAY)
        pdf.cell(0, 5, "Informe de Analisis SEO + GEO", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    def _write_meta() -> None:
        pdf.set_font("UI", "", 8)
        pdf.set_text_color(*GRAY)
        pdf.cell(0, 4, f"Fecha: {now:%Y-%m-%d %H:%M}", new_x="LMARGIN", new_y="NEXT")
        if url:
            pdf.cell(0, 4, f"URL analizada: {url}", new_x="LMARGIN", new_y="NEXT")
        if query:
            pdf.multi_cell(0, 4, f"Consulta: {query}")
        pdf.cell(
            0,
            4,
            f"Costo treg registrado: ${meta['costo_usd']:.4f} USD",
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(5)
        # Linea separadora
        pdf.set_draw_color(*BLUE)
        pdf.set_line_width(0.3)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(5)

    def _section_title(title: str) -> None:
        pdf.set_font("UI", "B", 13)
        pdf.set_fill_color(*LIGHT_BG)
        pdf.set_text_color(*BLUE)
        pdf.cell(0, 9, f"  {title}", fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    def _sub_title(text: str) -> None:
        pdf.set_font("UI", "B", 10.5)
        pdf.set_text_color(*DARK)
        pdf.cell(0, 7, text, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    def _body(text: str) -> None:
        pdf.set_font("UI", "", 9)
        pdf.set_text_color(*DARK)
        pdf.multi_cell(0, 5, text, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

    def _bold_line(text: str) -> None:
        pdf.set_font("UI", "B", 9)
        pdf.set_text_color(*DARK)
        pdf.multi_cell(0, 5, text)
        pdf.ln(1)

    def _bullet(text: str) -> None:
        pdf.set_font("UI", "", 9)
        pdf.set_text_color(60, 60, 60)
        x0 = pdf.get_x()
        pdf.cell(5, 5, "•")
        pdf.multi_cell(pdf.w - pdf.l_margin - pdf.r_margin - 5, 5, text)
        pdf.set_x(x0)


    def _render_line(line: str) -> None:
        """Renderiza una linea de markdown con su formato correspondiente."""
        stripped = line.strip()
        if not stripped:
            pdf.ln(2)
            return

        # Tablas markdown: saltar lineas de formato |---|----|
        if re.match(r"^\|[\s\-:|]+\|$", stripped):
            return

        # Bullet list
        if re.match(r"^[\-\*\+]\s", stripped):
            _bullet(stripped[2:])
            return

        # Lista numerada
        m = re.match(r"^\d+[\.\)]\s+", stripped)
        if m:
            _bullet(stripped[m.end():])
            return

        # Limpiar markdown inline
        text = stripped
        # Negrita
        text = re.sub(r"\*\*(.+?)\*\*", lambda m: m.group(1), text)
        # Italica
        text = re.sub(r"\*(.+?)\*", lambda m: m.group(1), text)
        # Codigo inline
        text = re.sub(r"`(.+?)`", lambda m: m.group(1), text)

        # Detectar si es una linea que empieza con bold (ej: **Mobile:** score 72)
        if stripped.startswith("**") and "**" in stripped[2:]:
            _bold_line(re.sub(r"\*\*", "", stripped))
            return

        _body(text)

    # ── Pagina ──
    pdf.add_page()
    _write_header()
    _write_meta()

    # ── Resumen ejecutivo ──
    from src.ui.report_builder import build_executive_summary

    summary = build_executive_summary(
        response, tools_log, business_context=business_context
    )
    if summary["metrics"]:
        _section_title("Resumen ejecutivo")
        for metric in summary["metrics"]:
            _bullet(
                f"{metric['Indicador']}: {metric['Valor']} "
                f"({metric['Detalle']})"
            )
        pdf.ln(2)
    if summary["findings"]:
        _sub_title("Hallazgos clave")
        for finding in summary["findings"]:
            _bullet(finding)
        pdf.ln(2)

    impact = summary.get("impact") or {}
    if impact.get("available"):
        _section_title("Cuantificación económica")
        _bullet(
            f"Oportunidad mensual estimada: ${impact['monthly_revenue_opportunity']:,.2f} USD "
            f"· anual ${impact['annual_revenue_opportunity']:,.2f} USD"
        )
        _bullet(
            f"Uplift conservador aplicado: {impact['total_uplift_pct']}% "
            f"({impact['monthly_sessions_uplift']} sesiones/mes adicionales)"
        )
        for lever in impact.get("levers") or []:
            _bullet(
                f"{lever['Palanca']}: ${lever['Ingresos/mes (USD)']:,.2f}/mes "
                f"({lever['Señal medida']} · uplift {lever['Uplift %']}%)"
            )
        _body(impact["assumptions"])
    elif impact:
        _section_title("Cuantificación económica")
        _body(
            "Pendiente de datos del negocio: "
            + ", ".join(impact.get("missing") or [])
            + ". Configura sesiones orgánicas, conversión y ticket en la barra lateral."
        )
    pdf.ln(2)

    snippet_review = summary.get("snippets") or {}
    if snippet_review.get("snippets"):
        _section_title("Revisión de snippets")
        for warning in snippet_review.get("warnings") or []:
            _bullet(warning)
        for item in snippet_review.get("snippets") or []:
            detail = (
                f"{item.get('Sección') or 'Snippet'} · {item.get('Tipo')} · "
                f"estado: {item.get('Estado')}"
            )
            if item.get("Placeholders"):
                detail += f" · placeholders: {item['Placeholders'][:120]}"
            if item.get("URLs bloqueadas"):
                detail += f" · URL bloqueada: {item['URLs bloqueadas'][:120]}"
            if item.get("Advertencias"):
                detail += f" · {item['Advertencias'][:240]}"
            _bullet(detail)
        pdf.ln(2)

    # ── Render contenido ──
    for block in response.split("\n\n"):
        block = block.strip()
        if not block:
            continue

        lines = block.split("\n")
        first = lines[0].strip()
        rest = lines[1:]

        # Detectar tipo de bloque
        if re.match(r"^[═╔╗╚╝║╠╣╦╩╬]+", first):
            # Header de seccion estilo "═══ TITULO ═══"
            title = first.strip(" ═╔╗╚╝║╠╣╦╩╬=").strip()
            if title:
                _section_title(title)
            continue

        if first.startswith("## "):
            _section_title(first[3:].strip())
            for line in rest:
                _render_line(line)
            continue

        if first.startswith("### "):
            _sub_title(first[4:].strip())
            for line in rest:
                _render_line(line)
            continue

        if first.startswith("#### "):
            _sub_title(first[5:].strip())
            for line in rest:
                _render_line(line)
            continue

        # Bloque completo
        for line in lines:
            _render_line(line)

    # ── Metodología y fuentes ──
    _section_title("Metodología y fuentes")
    _body(meta["metodologia"])
    pdf.ln(2)
    pdf.set_font("UI", "B", 9)
    pdf.set_text_color(*DARK)
    pdf.cell(
        0,
        5,
        f"Costo total registrado: ${meta['costo_usd']:.4f} USD",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    if meta["herramientas"]:
        _sub_title("Herramientas ejecutadas")
        for item in meta["herramientas"]:
            _bullet(
                f"{item['herramienta']}: {item['argumentos']} "
                f"(${item['costo_usd']:.4f})"
            )
    if meta["fuentes"]:
        _sub_title("URLs fuente")
        for source in meta["fuentes"]:
            _bullet(source)

    buf = io.BytesIO()
    pdf.output(buf)
    return buf.getvalue()
