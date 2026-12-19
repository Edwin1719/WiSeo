"""
SEO Agent — Interfaz principal con Streamlit.

Agente virtual SEO profesional que combina:
  - Wigolo MCP (investigacion web gratuita e ilimitada)
  - treg MCP (datos SEO medidos, pay-per-call, opcional)
  - DeepSeek (orquestador LLM)

Uso:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path

import streamlit as st

# Asegura que src/ esta en el path (necesario si corres desde la raiz del proyecto)
sys.path.insert(0, str(Path(__file__).parent))

from src.agent.orchestrator import SEOAgent
from src.mcp.clients import WigoloClient, wigolo_session
from src.mcp.treg import TregClient, treg_session
from src.ui.business_impact import build_impact_model
from src.ui.components import (
    build_report_metadata,
    export_to_excel,
    export_to_pdf,
    tool_call_status,
)
from src.ui.report_builder import append_cost_section, build_snippet_review
from src.utils.config import config

logging.basicConfig(level=logging.INFO)
# Silencia logs ruidosos del SDK MCP durante limpieza
logging.getLogger("asyncio").setLevel(logging.WARNING)
logger = logging.getLogger("seo-agent")


# ============================================================
# Event loop persistente
# ============================================================

@st.cache_resource
def _get_loop() -> asyncio.AbstractEventLoop:
    """Crea un event loop persistente que sobrevive re-runs de Streamlit."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    return loop


# ============================================================
# Page Config
# ============================================================

st.set_page_config(
    page_title="Wiseo",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ============================================================
# CSS Minimal
# ============================================================

st.markdown("""
<style>
    /* Metric cards mas compactas */
    [data-testid="stMetric"] {
        padding: 0.5rem 1rem;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.5rem;
    }
    /* Chat messages mas legibles */
    .stChatMessage {
        font-size: 0.95rem;
    }
    /* Sidebar dark theme */
    [data-testid="stSidebar"] {
        background: #0f1117;
    }
    [data-testid="stSidebar"] * {
        color: #e0e2e6;
    }
    [data-testid="stSidebar"] .stMarkdown {
        color: #e0e2e6;
    }
    [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3, [data-testid="stSidebar"] h4,
    [data-testid="stSidebar"] h5, [data-testid="stSidebar"] h6 {
        color: #f0f2f6;
    }
    [data-testid="stSidebar"] hr {
        border-color: #2e3038;
    }
    [data-testid="stSidebar"] .stButton button {
        background: #1e2030;
        color: #e0e2e6;
        border: 1px solid #2e3038;
    }
    [data-testid="stSidebar"] .stButton button:hover {
        background: #2a2d3e;
        border-color: #0066FF;
    }
    [data-testid="stSidebar"] .stExpander {
        background: transparent;
    }
    [data-testid="stSidebar"] .stExpander summary {
        color: #a0a2a6;
    }
    [data-testid="stSidebar"] a {
        color: #4a9eff;
    }
    [data-testid="stSidebar"] a:hover {
        color: #7ab8ff;
    }
    /* Ocultar navegacion nativa de Streamlit para poner la nuestra */
    [data-testid="stSidebarNav"] {
        display: none;
    }
    /* Page links en sidebar oscuro */
    [data-testid="stSidebar"] .stPageLink {
        background: #1e2030;
        border: 1px solid #2e3038;
        border-radius: 8px;
    }
    [data-testid="stSidebar"] .stPageLink:hover {
        border-color: #0066FF;
    }
    [data-testid="stSidebar"] .stPageLink p {
        color: #e0e2e6 !important;
    }
</style>
""", unsafe_allow_html=True)


# ============================================================
# Session State — Manejo de conexiones MCP y agente
# ============================================================

def _init_session_state() -> None:
    """Inicializa el session state de Streamlit."""
    defaults = {
        "messages": [],          # Historial del chat
        "agent_ready": False,    # Si las conexiones MCP estan vivas
        "agent": None,           # Instancia de SEOAgent
        "mcp_status": {          # Estado de cada MCP
            "wigolo": "disconnected",
            "treg": "disconnected",
        },
        "treg_balance": None,    # Saldo prepago treg (si conecta)
        "seo_stats": {           # Dashboard KPIs
            "keywords": [],
            "domains": [],
            "serps": [],
            "pagespeed": [],
            "tool_count": 0,
            "cost_usd": 0.0,
        },
        "last_report": "",       # Ultimo informe completo del agente
        "last_report_meta": {"tools_log": []},  # Tools/fuentes/costo del ultimo informe
        "last_query": "",        # Ultima consulta del usuario
        "biz_sessions": 0.0,     # Sesiones organicas/mes (impacto economico)
        "biz_conversion": 0.0,   # Tasa de conversion (%)
        "biz_aov": 0.0,          # Ticket promedio / valor por conversion (USD)
    }
    for key, default in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = default


def _extract_seo_stats() -> None:
    """Escanea el historial de tool calls y actualiza las estadisticas del dashboard."""
    stats = st.session_state.seo_stats
    agent = st.session_state.agent
    if not agent:
        return

    keywords = set(stats["keywords"])
    domains = set(stats["domains"])
    serps = set(stats["serps"])
    pagespeed = list(stats["pagespeed"])
    tool_count = len(agent.tool_calls_log)

    for tc in agent.tool_calls_log:
        name = tc["name"]
        try:
            args = json.loads(tc["arguments"])
        except Exception:
            continue

        if name == "treg_keywords":
            keywords.update(args.get("keywords", []))
        elif name == "treg_domain_overview":
            if args.get("domain"):
                domains.add(args["domain"])
        elif name == "treg_serp":
            if args.get("keyword"):
                serps.add(args["keyword"])
        elif name in ("treg_ai_overview",):
            if args.get("keyword"):
                keywords.add(args["keyword"])
        elif name in ("treg_ai_citations", "treg_share_of_voice"):
            keywords.update(args.get("keywords", []) or [])
        elif name == "seo_track_keywords":
            keywords.update(args.get("keywords", []) or [])
        elif name == "seo_onpage_audit":
            if args.get("url"):
                domains.add(args["url"])
        elif name == "seo_local_audit":
            if args.get("keyword"):
                keywords.add(args["keyword"])
            if args.get("website"):
                domains.add(args["website"])
        elif name == "wigolo_search":
            q = args.get("query", "")
            if isinstance(q, str):
                keywords.add(q)
            elif isinstance(q, list):
                keywords.update(q)
        elif name == "wigolo_fetch":
            if args.get("url"):
                domains.add(args["url"])
        elif name == "pagespeed_analyze":
            ps = {"url": args.get("url", ""), "strategy": args.get("strategy", "mobile")}
            pagespeed.append(ps)

    cost_usd = sum(float(tc.get("cost_usd") or 0) for tc in agent.tool_calls_log)

    st.session_state.seo_stats = {
        "keywords": sorted(keywords),
        "domains": sorted(domains),
        "serps": sorted(serps),
        "pagespeed": pagespeed[-5:],
        "tool_count": tool_count,
        "cost_usd": round(cost_usd, 6),
    }


_init_session_state()


# ============================================================
# Conexion a MCP Servers
# ============================================================

async def _close_mcp_sessions() -> None:
    """Cierra sesiones MCP previas si existen (evita leaks en re-runs)."""
    for ctx_key, sess_key in [("_wigolo_ctx", "_wigolo_sess"), ("_treg_ctx", "_treg_sess")]:
        ctx = st.session_state.pop(ctx_key, None)
        st.session_state.pop(sess_key, None)
        if ctx is not None:
            try:
                await ctx.__aexit__(None, None, None)
            except Exception:
                pass  # ignora errores de limpieza — el proceso hijo ya murio


async def _connect_mcp() -> tuple[WigoloClient, TregClient | None] | None:
    """Conecta a Wigolo (obligatorio) y treg (opcional) y devuelve los clientes."""
    # Cierra sesiones previas primero
    await _close_mcp_sessions()

    wigolo_ctx = wigolo_session()

    try:
        wigolo_sess = await wigolo_ctx.__aenter__()
        st.session_state.mcp_status["wigolo"] = "connected"
    except Exception as exc:
        st.session_state.mcp_status["wigolo"] = f"error: {exc}"
        return None

    treg_ctx = None
    treg_sess = None
    if config.treg.enabled:
        treg_ctx = treg_session()
        try:
            treg_sess = await treg_ctx.__aenter__()
            st.session_state.mcp_status["treg"] = "connected"
        except Exception as exc:
            st.session_state.mcp_status["treg"] = f"error: {exc}"
            treg_ctx = None
    else:
        st.session_state.mcp_status["treg"] = "not_configured"

    wigolo = WigoloClient(wigolo_sess)
    treg = TregClient(treg_sess) if treg_sess else None

    if treg is not None:
        try:
            st.session_state.treg_balance = await treg.balance()
        except Exception:
            st.session_state.treg_balance = None

    # Guarda las sesiones para cerrarlas despues
    st.session_state._wigolo_ctx = wigolo_ctx
    st.session_state._treg_ctx = treg_ctx
    st.session_state._wigolo_sess = wigolo_sess
    st.session_state._treg_sess = treg_sess

    return wigolo, treg


def _run_async_connect() -> None:
    """Wrapper sincrono para conectar MCP desde Streamlit con event loop persistente."""
    if st.session_state.agent_ready:
        return

    loop = _get_loop()

    with st.spinner("Conectando a servidores MCP..."):
        try:
            result = loop.run_until_complete(_connect_mcp())
        except Exception as exc:
            st.error(f"Error conectando MCP: {exc}")
            return

    if result is None:
        st.error("No se pudo conectar a Wigolo. ¿Esta instalado? Ejecuta: npx wigolo doctor")
        return

    wigolo_client, treg_client = result

    if treg_client is None:
        if config.treg.enabled:
            st.warning(
                "treg no esta disponible. El agente funcionara solo con Wigolo — "
                "sin datos SEO medidos (keywords, backlinks, SERP)."
            )
        else:
            st.info(
                "treg no configurado (TREG_MCP_URL o TREG_MCP_COMMAND). "
                "El agente usara solo Wigolo."
            )

    agent = SEOAgent(wigolo_client, treg_client, confirm_sensitive=True)
    st.session_state.agent = agent
    st.session_state.agent_ready = True


# ============================================================
# Panel de Capacidades — datos
# ============================================================

CAPABILITY_CATEGORIES: list[dict] = [
    {
        "icon": "🚦",
        "title": "Velocidad y Rendimiento",
        "examples": [
            "Analiza la velocidad de mi web",
            "Compara mobile vs desktop de example.com",
            "¿Cómo le va a nike.com en Core Web Vitals?",
            "Dame recomendaciones para mejorar el rendimiento de mi sitio",
            "¿Qué tan rápido carga databiq.com?",
        ],
    },
    {
        "icon": "🔍",
        "title": "Auditoría SEO",
        "examples": [
            "Haz una auditoría on-page completa de nike.com",
            "Valida los sitemaps de mi sitio",
            "Analiza el schema markup de example.com",
            "¿Mi web tiene errores de indexación?",
            "Revisa los meta tags y headings de mi web",
            "Analiza la estructura de internal linking de example.com",
        ],
    },
    {
        "icon": "🔑",
        "title": "Keywords y SERP",
        "examples": [
            "Investiga 'zapatos running Colombia'",
            "¿Quién rankea para 'business intelligence'?",
            "¿'beneficios SEO' tiene AI Overview?",
            "Dame keywords de baja dificultad para mi nicho",
            "¿Qué SERP features aparecen para 'data science'?",
        ],
    },
    {
        "icon": "📊",
        "title": "Competencia y Mercado",
        "examples": [
            "¿Quiénes son competidores orgánicos de databiq.com?",
            "Analiza el tráfico estimado de nike.com",
            "Compara el perfil de backlinks de dos dominios",
            "Investiga el mercado de BI en Colombia 2026",
            "Tendencias de SEO para ecommerce este año",
        ],
    },
    {
        "icon": "🔗",
        "title": "Link Building",
        "examples": [
            "Encuentra sitios similares a databiq.com para guest posting",
            "Analiza el perfil de backlinks de mi competidor",
            "Busca oportunidades de link building para mi web",
            "¿Qué dominios de referencia tiene example.com?",
        ],
    },
    {
        "icon": "📈",
        "title": "Contenido",
        "examples": [
            "Analiza la estructura de contenido de nike.com",
            "¿Qué temas cubre mi competidor que yo no?",
            "Compara mi contenido con el de example.com",
            "¿Qué tan optimizado está el contenido de mi blog?",
        ],
    },
    {
        "icon": "🤖",
        "title": "GEO — Visibilidad en IA",
        "examples": [
            "¿Mi marca es citada por ChatGPT y Perplexity?",
            "Valida el llms.txt de mi sitio",
            "Audita mi página para visibilidad en IA",
            "Compara mi marca vs competidores en plataformas de IA",
            "¿Stripe es citado por Google AI Overviews?",
            "¿Qué tan visible es mi contenido para DeepSeek y Gemini?",
            "Audita nike.com para GEO y dime su score",
            "Compara Anthropic vs OpenAI en IA — Share of Voice",
        ],
    },
]


def _render_capability_panel() -> None:
    """Panel '¿Qué puedo preguntar?' con tarjetas de capacidad × ejemplo."""
    MAX_VISIBLE = 3
    with st.expander("💡 ¿Qué puedo preguntar?", expanded=False):
        for i in range(0, len(CAPABILITY_CATEGORIES), 2):
            cols = st.columns(2)
            for col_idx in range(2):
                cat_idx = i + col_idx
                if cat_idx >= len(CAPABILITY_CATEGORIES):
                    break
                cat = CAPABILITY_CATEGORIES[cat_idx]
                with cols[col_idx]:
                    st.markdown(f"**{cat['icon']} {cat['title']}**")
                    for ex_idx, ex in enumerate(cat["examples"]):
                        if ex_idx == MAX_VISIBLE:
                            with st.expander(f"Ver {len(cat['examples']) - MAX_VISIBLE} más..."):
                                for ex2 in cat["examples"][MAX_VISIBLE:]:
                                    if st.button(ex2, use_container_width=True, key=f"cap_{cat_idx}_{hash(ex2) % 10_000_000}"):
                                        st.session_state._pending_prompt = ex2
                                        st.rerun()
                            break
                        if st.button(ex, use_container_width=True, key=f"cap_{cat_idx}_{ex_idx}"):
                            st.session_state._pending_prompt = ex
                            st.rerun()


# ============================================================
# Sidebar
# ============================================================

def _render_sidebar() -> None:
    """Sidebar profesional con identidad visual, estado y controles."""
    with st.sidebar:
        # ── Header ──
        st.markdown("""
        <div style='display:flex;align-items:center;gap:10px;margin-bottom:12px'>
            <div style='
                background:linear-gradient(135deg,#0066FF,#00D4FF);
                width:36px;height:36px;border-radius:10px;
                display:flex;align-items:center;justify-content:center;
                font-size:20px;color:white;font-weight:bold;
            '>S</div>
            <div>
                <div style='font-weight:700;font-size:1.1rem;line-height:1.2'>Wiseo</div>
                <div style='font-size:0.7rem;color:#888;'>v0.10 &middot; DeepSeek + Wigolo + treg</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # ── Navegacion ──
        col1, col2, col3 = st.columns(3)
        with col1:
            st.page_link("streamlit_app.py", label="💬 Chat", use_container_width=True)
        with col2:
            st.page_link("pages/dashboard.py", label="📊 Dashboard", use_container_width=True)
        with col3:
            st.page_link("pages/informe.py", label="📄 Informe", use_container_width=True)

        st.divider()

        # ── Estado de conexión ──
        st.markdown("##### 🔌 Conexiones")

        w_status = st.session_state.mcp_status.get("wigolo", "disconnected")
        t_status = st.session_state.mcp_status.get("treg", "disconnected")

        def _status_tag(name: str, status: str, ok_color: str, ko_color: str) -> None:
            ok = status == "connected"
            bg = ok_color if ok else ko_color
            icon = "●" if ok else "○"
            label = "Conectado" if ok else (
                "Sin configurar" if status == "not_configured" else "No disponible"
            )
            st.markdown(
                f"<div style='display:flex;align-items:center;gap:8px;margin:4px 0'>"
                f"  <span style='color:{bg};font-size:12px'>{icon}</span>"
                f"  <span style='font-size:0.85rem;font-weight:500'>{name}</span>"
                f"  <span style='margin-left:auto;font-size:0.7rem;color:{bg};"
                f"        background:{bg}20;padding:1px 8px;border-radius:8px;'>{label}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )

        _status_tag("Wigolo", w_status, "#00CC66", "#FF4B4B")
        _status_tag("treg", t_status, "#00CC66", "#FFA500")

        balance = st.session_state.get("treg_balance") or {}
        balance_usd = balance.get("balance_usd") if isinstance(balance, dict) else None
        if t_status == "connected" and isinstance(balance_usd, (int, float)):
            st.markdown(
                f"<div style='font-size:0.75rem;color:#888;margin-left:16px'>"
                f"Saldo treg: ${balance_usd:.2f} &middot; tope "
                f"${config.treg.max_cost_usd:.2f}/consulta</div>",
                unsafe_allow_html=True,
            )

        st.divider()

        # ── Datos del negocio para cuantificacion economica ──
        with st.expander("💰 Datos del negocio (impacto $)", expanded=False):
            st.caption(
                "Opcional. Con estos datos el Excel/PDF estima la oportunidad "
                "económica mensual/anual con supuestos conservadores visibles."
            )
            st.number_input(
                "Sesiones orgánicas / mes",
                min_value=0.0,
                step=100.0,
                key="biz_sessions",
            )
            st.number_input(
                "Tasa de conversión (%)",
                min_value=0.0,
                max_value=100.0,
                step=0.1,
                key="biz_conversion",
            )
            st.number_input(
                "Ticket promedio / valor por conversión (USD)",
                min_value=0.0,
                step=10.0,
                key="biz_aov",
            )

        st.divider()

        # ── Acciones ──
        st.markdown("##### ⚙️ Acciones")
        if st.button("🗑️  Limpiar conversación", use_container_width=True, type="secondary"):
            if st.session_state.agent:
                st.session_state.agent.reset()
            st.session_state.messages = []
            st.session_state.last_report = ""
            st.session_state.last_query = ""
            st.session_state.last_report_meta = {"tools_log": []}
            st.session_state.pop("approval_log_start", None)
            st.session_state.pop("current_prompt", None)
            st.rerun()

        # ── Información ──
        with st.expander("ℹ️  Acerca de"):
            st.markdown(f"""
            <div style='font-size:0.8rem;line-height:1.6'>
                <b>Wiseo</b> — v0.10.1<br>
                Agente virtual SEO con lenguaje natural.<br><br>
                <b>Stack:</b>
                <ul style='margin:0;padding-left:16px'>
                    <li>🧠 DeepSeek V4 Flash</li>
                    <li>🔍 Wigolo (web intelligence)</li>
                    <li>📊 treg (datos SEO medidos, opcional)</li>
                    <li>🎨 Streamlit</li>
                </ul>
                <br><br>
                <span style='color:#888;font-size:0.7rem'>
                    Sesión iniciada: {datetime.now().strftime("%H:%M")}
                </span>
            </div>
            """, unsafe_allow_html=True)


# ============================================================
# Chat Interface
# ============================================================

def _summarize_tool_args(raw: str, max_len: int = 80) -> str:
    """Resumen legible de los argumentos de una tool para el chat."""
    if not raw:
        return ""
    try:
        args = json.loads(raw)
    except Exception:
        text = str(raw)
    else:
        if isinstance(args, dict):
            parts: list[str] = []
            for value in args.values():
                if isinstance(value, (list, tuple)):
                    parts.append(", ".join(str(v) for v in value[:5]))
                elif isinstance(value, dict):
                    parts.append(
                        ", ".join(f"{k}={v}" for k, v in list(value.items())[:3])
                    )
                else:
                    parts.append(str(value))
            text = " · ".join(p for p in parts if p)
        else:
            text = str(args)
    return text if len(text) <= max_len else text[: max_len - 1] + "…"


def _render_approval_panel(pending: list[dict]) -> bool | None:
    """Muestra las tool calls pendientes y devuelve la decision del usuario."""
    with st.chat_message("assistant"):
        st.warning(
            "El agente quiere ejecutar herramientas que gastan crédito treg o "
            "escriben en tu base de datos local. Revisa los parámetros antes de continuar."
        )
        for call in pending:
            badge = (
                "⚠️ sensible (costo / escritura)"
                if call["sensitive"]
                else "✅ gratuita"
            )
            st.markdown(f"**{call['name']}** · {badge}")
            st.code(call.get("arguments") or "{}", language="json")
        col_approve, col_reject = st.columns(2)
        approved = col_approve.button(
            "✅ Aprobar y continuar",
            key="approve_pending_tools",
            use_container_width=True,
            type="primary",
        )
        rejected = col_reject.button(
            "❌ Rechazar",
            key="reject_pending_tools",
            use_container_width=True,
        )
    if approved:
        return True
    if rejected:
        return False
    return None


def _render_turn_result(response: str, prompt: str, log_start: int) -> None:
    """Persiste y renderiza la respuesta del agente (chat, informe, descargas)."""
    tools_log = (
        st.session_state.agent.tool_calls_log[log_start:]
        if st.session_state.agent is not None
        else []
    )
    business_context = {
        "monthly_organic_sessions": st.session_state.get("biz_sessions", 0.0),
        "conversion_rate_pct": st.session_state.get("biz_conversion", 0.0),
        "avg_order_value": st.session_state.get("biz_aov", 0.0),
    }
    if response and not response.startswith("❌"):
        response = append_cost_section(response, tools_log)

    # ── Guardar ultimo informe para la pagina /informe ──
    st.session_state.last_report = response
    st.session_state.last_query = prompt
    st.session_state.messages.append(
        {"role": "assistant", "content": response}
    )
    st.session_state.last_report_meta = {
        "tools_log": tools_log,
        "business_context": business_context,
    }

    # ── Informe completo directamente en el chat ──
    if response and not response.startswith("❌"):
        st.markdown(response)

        snippet_review = build_snippet_review(response, tools_log)
        if snippet_review.get("snippets"):
            counts = snippet_review["summary"]
            needs_review = bool(
                counts["invalid"]
                or counts["review"]
                or counts["with_placeholders"]
            )
            with st.expander(
                "🧩 Revisión automática de snippets",
                expanded=needs_review,
            ):
                st.caption(
                    f"{counts['total']} snippets · {counts['invalid']} inválidos · "
                    f"{counts['review']} con advertencias · "
                    f"{counts['with_placeholders']} con placeholders"
                )
                for warning in snippet_review.get("warnings") or []:
                    st.warning(warning)
                st.dataframe(
                    snippet_review["snippets"],
                    use_container_width=True,
                    hide_index=True,
                )

        impact = build_impact_model(tools_log, business_context)
        with st.expander(
            "💰 Cuantificación económica (estimación)",
            expanded=bool(impact.get("available")),
        ):
            if impact.get("available"):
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
                    st.dataframe(
                        impact["levers"],
                        use_container_width=True,
                        hide_index=True,
                    )
            else:
                st.caption(
                    "Pendiente de datos del negocio en la barra lateral. Falta: "
                    + ", ".join(impact.get("missing") or [])
                )

        meta = build_report_metadata(tools_log)
        st.caption(
            f"Costo treg de esta consulta: ${meta['costo_usd']:.6f} USD · "
            f"{meta['total_tools']} herramientas ejecutadas"
        )

    # ── Botones de descarga ──
    if response and not response.startswith("❌"):
        col_xlsx, col_pdf = st.columns(2)
        with col_xlsx:
            xlsx = export_to_excel(
                response,
                prompt,
                tools_log=tools_log,
                business_context=business_context,
            )
            st.download_button(
                "📥 Excel",
                xlsx,
                file_name=f"seo_{datetime.now():%Y%m%d_%H%M}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        with col_pdf:
            pdf = export_to_pdf(
                response,
                prompt,
                tools_log=tools_log,
                business_context=business_context,
            )
            st.download_button(
                "📕 PDF",
                pdf,
                file_name=f"seo_{datetime.now():%Y%m%d_%H%M}.pdf",
                mime="application/pdf",
                use_container_width=True,
            )


def _run_agent_turn(prompt: str) -> None:
    """Ejecuta un turno completo del agente y renderiza el resultado."""
    agent = st.session_state.agent
    log_start = len(agent.tool_calls_log) if agent else 0
    st.session_state.current_prompt = prompt

    with st.chat_message("assistant"):
        try:
            response = _get_loop().run_until_complete(
                _stream_agent_response(prompt)
            )
        except Exception as exc:
            response = f"❌ Error: {exc}"
            logger.exception("Agent error")

        if agent is not None and agent.pending_approval:
            st.session_state.approval_log_start = log_start
            st.rerun()

        _render_turn_result(response, prompt, log_start)


def _resolve_pending_turn(approved: bool) -> None:
    """Aplica la decision del usuario y reanuda el turno pausado."""
    agent = st.session_state.agent
    prompt = st.session_state.get("current_prompt", "")
    log_start = st.session_state.pop("approval_log_start", 0)

    with st.chat_message("assistant"):
        try:
            response = _get_loop().run_until_complete(
                _stream_agent_resume(approved)
            )
        except Exception as exc:
            response = f"❌ Error: {exc}"
            logger.exception("Agent error")

        if agent is not None and agent.pending_approval:
            st.session_state.approval_log_start = log_start
            st.rerun()

        _render_turn_result(response, prompt, log_start)


def _render_chat() -> None:
    """Renderiza el historial del chat y maneja nueva entrada del usuario."""

    # Mostrar historial
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Panel de capacidades (visible hasta el primer mensaje)
    if not st.session_state.messages:
        _render_capability_panel()

    # Si hay tools sensibles esperando confirmacion, mostrar el panel y salir
    agent = st.session_state.get("agent")
    pending_approval = agent.pending_approval if agent is not None else None
    if pending_approval:
        decision = _render_approval_panel(pending_approval)
        if decision is not None:
            _resolve_pending_turn(decision)
        return

    # Input del usuario
    prompt = st.chat_input(
        "Pregunta algo sobre SEO...",
        key="chat_input",
    )

    # Procesar prompt pendiente (de los suggestion buttons)
    pending = st.session_state.pop("_pending_prompt", None)
    if pending:
        prompt = pending

    if not prompt:
        return

    # Mostrar mensaje del usuario
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    _run_agent_turn(prompt)


async def _consume_agent_stream(stream: AsyncIterator[str]) -> str:
    """Muestra tools y texto en streaming mientras el agente trabaja."""
    agent: SEOAgent = st.session_state.agent
    seen = len(agent.tool_calls_log)

    with st.status("🔍 Analizando...", expanded=True) as status:
        tool_area = st.empty()
        placeholder = st.empty()
        full_response = ""

        async for chunk in stream:
            # Mostrar nuevas tool calls ejecutadas con sus argumentos
            new_tools = agent.tool_calls_log[seen:]
            if new_tools:
                with tool_area.container():
                    for tc in new_tools:
                        tool_call_status(
                            tc["name"],
                            _summarize_tool_args(tc.get("arguments", "")),
                            "error" if tc.get("denied") else "done",
                        )
                seen += len(new_tools)

            full_response += chunk
            placeholder.markdown(full_response[-1500:] + "▌")

        paused = agent.pending_approval is not None
        status.update(
            label=(
                "⏸️ Esperando confirmación del usuario"
                if paused
                else "✅ Análisis completo"
            ),
            state="complete",
            expanded=False,
        )
        placeholder.empty()
        return full_response


async def _stream_agent_response(prompt: str) -> str:
    """Ejecuta el agente mostrando tools en tiempo real y texto en streaming."""
    agent: SEOAgent = st.session_state.agent
    return await _consume_agent_stream(agent.run_streaming(prompt))


async def _stream_agent_resume(approved: bool) -> str:
    """Reanuda el agente tras la decision del usuario sobre tools sensibles."""
    agent: SEOAgent = st.session_state.agent
    return await _consume_agent_stream(agent.resolve_pending(approved))


# ============================================================
# Main
# ============================================================

def main() -> None:
    """Entry point principal de la app Streamlit."""

    _render_sidebar()

    st.title("🔍 Wiseo")
    st.caption(
        "Tu agente virtual de SEO — potenciado por DeepSeek, Wigolo y treg"
    )

    # Conectar MCP al iniciar
    if not st.session_state.agent_ready:
        _run_async_connect()
        if st.session_state.agent_ready:
            st.rerun()
        return

    _render_chat()


if __name__ == "__main__":
    main()
