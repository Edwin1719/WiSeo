# Changelog

## v0.10 (2026-12-17)

### Added
- 🧩 Validación automática de snippets (`src/ui/snippet_guard.py`): extrae JSON-LD/JSON/robots.txt/XML del informe, valida sintaxis, contrasta URLs contra `robots.txt` medido, detecta valores sensibles sin respaldo y exige placeholders explícitos; se muestra en chat, Informe, PDF y hoja `Snippets`
- 📊 Benchmark competitivo ampliado: SoV, menciones IA, AI Overview, mejor posición SERP, PageSpeed, on-page, JSON-LD y local pack por marca; nueva hoja `SERP`
- 💵 Costo treg determinista en el informe: sección `Costo treg y uso de herramientas`, hoja `Costos` y resumen por consulta en el chat
- 📈 Bloque de cuantificación económica visible directamente en el chat (además de Informe, Excel y PDF)

### Fixed
- Citation Score y Share of Voice excluyen motores con fallo o respuesta vacía (`platforms_failed`, `platforms_measured`, `partial`) en lugar de contarlos como "no citados"; AI Overview `not_served` sigue siendo una medición válida
- Prompt exige placeholders `{{campo}}` para cualquier dato no medido, bloques de código cercados y no proponer URLs bloqueadas por `Disallow`

## v0.9 (2026-12-17)

### Added
- 🧾 MVP vendible: `src/ui/report_builder.py` construye hojas estructuradas (Resumen ejecutivo, Impacto económico, GEO, Benchmark, Rendimiento, On-page, Keywords, Tracking, Local, Plan de acción, Informe completo, Metodología, Fuentes y URLs fuente)
- 💰 Cuantificación económica (`src/ui/business_impact.py`): con sesiones orgánicas/mes, tasa de conversión y ticket promedio (sidebar) estima sesiones e ingresos mensuales/anuales por palanca (rendimiento, GEO, on-page, local) con supuestos conservadores visibles y tope de uplift 25%; se muestra en el chat/Informe y en Excel/PDF
- Excel estructurado con resumen ejecutivo, hallazgos clave, benchmark de Share of Voice, tablas de resultados por área y plan priorizado extraído del informe
- PDF con sección de Resumen ejecutivo (métricas clave y hallazgos) y **Cuantificación económica** antes del informe completo
- `tools_log` guarda el resultado JSON de las tools reportables para alimentar el entregable
- Prompt exige URL exclusiva del último mensaje, evidencia/limitaciones, plan con responsable/KPI/verificación y fixes listos para aplicar
- `seo_track_keywords` advierte si el SERP devuelve posiciones con offset (p. ej. empieza en #3) y marca la ausencia como provisional

### Fixed
- Limpiar conversación ahora borra también el último informe y metadatos para evitar reutilizar auditorías previas

## v0.8 (2026-12-17)

### Added
- 📍 SEO local con treg: `treg_local_pack` (local pack de Google) y `seo_local_audit` (local pack + ficha Google Maps + 5 resenas recientes + consistencia NAP contra la web)
- 🧾 Informe estructurado: `build_report_metadata` (metodologia, herramientas, fuentes y costo), Excel con hojas `Metodologia`, `Fuentes` y `URLs fuente`, y PDF con seccion final de metodologia/fuentes/costo
- La pagina Informe muestra tools ejecutadas, costo treg y detalle de fuentes/metodologia
- `tool_calls_log` guarda URLs de fuentes extraidas de los resultados

### Changed
- `_call_many` mide parcialmente cuando el presupuesto restante no cubre los 5 motores GEO: ejecuta los motores por orden de prioridad que quepan y reporta `platforms_skipped`, `platforms_measured` y `partial: true`; `citation_score` y Share of Voice se calculan solo sobre motores medidos (antes se bloqueaba toda la medición)

### Fixed
- Informe completo: `max_tokens` sube de 4096 a 8192 (`DEEPSEEK_MAX_TOKENS` configurable) y el agente pide continuacion automatica cuando DeepSeek devuelve `finish_reason="length"`, evitando reportes cortados a mitad de seccion
- El informe final se muestra completo directamente en el chat (el estado de progreso se colapsa al terminar) y se guarda en el historial de sesion
- Excel: la hoja `Analisis SEO` ahora escribe una linea de informe por fila con ajuste de texto y anchos legibles (antes todo iba en una sola celda que parecia truncada)

### Unchanged
- `geo_*`, `geo.py`, Wigolo, PageSpeed y las tools de Fases 1-3 no se modifican

## v0.7 (2026-12-17)

### Added
- 🗄️ Persistencia SQLite (`src/utils/store.py`, `data/wiseo.db`): keywords rastreadas, snapshots de ranking y de auditoria on-page
- 📈 `seo_track_keywords`: posición actual de un dominio por keyword (via treg SERP) guardada con fecha
- 📉 `seo_rank_history`: evolución de posiciones y delta primera→última (sin costo de API)
- 🔎 `seo_onpage_audit`: auditoría on-page real (score 0-100 + 52 checks via `dataforseo.web.page.audit`), hreflang y JSON-LD extraidos del HTML, snapshot y drift contra la auditoria previa
- Fallback a `www.` cuando DataForSEO responde "Domain Not Found" en URLs sin www
- `WISEO_DB_PATH` para configurar la ruta de la base de datos

### Unchanged
- `geo_*`, `geo.py`, Wigolo, PageSpeed y las tools treg de Fase 1/2 no se modifican

## v0.6 (2026-12-17)

### Added
- 🤖 GEO medido con treg: `treg_ai_citations` (5 motores de IA reales), `treg_ai_overview` (AI Overview real) y `treg_share_of_voice` (Share of Voice medido)
- Ejecución en paralelo de motores con reserva de presupuesto (`_call_many`) y extracción compacta de respuesta, fuentes y excerpt
- Soporte de `TREG_TOKEN` (`Authorization: Bearer`) para el endpoint MCP `https://treg.to/mcp`
- Costo registrado por delta de gasto real (incluye tools multi-llamada)

### Unchanged
- `geo_*`, `geo.py`, Wigolo y PageSpeed no se modifican: las tools medidas son adicionales

## v0.5 (2026-12-17)

### Changed
- 📊 OpenSEO/DataForSEO reemplazado por **treg MCP** (pay-per-call, sin Docker ni API keys propias)
- 6 tools `treg_*` con costo declarado: keywords, ideas, domain overview, SERP, backlinks summary/profile
- Tope de gasto por consulta (`TREG_MAX_COST_USD`, default $0.05); degradación automática a Wigolo si treg falta o se agota
- Costo por tool registrado en `tool_calls_log`, visible en el Dashboard (`Costo treg (USD)`)
- Wigolo, PageSpeed y GEO (llms.txt, citations, content audit, share of voice) sin cambios de comportamiento

## v0.3 (2026-07-24)

### Added
- 🔗 `wigolo_find_similar` tool — prospector de link building y análisis competitivo
- 🧪 Suite de tests automatizados (40 tests pytest, 5.29s)
- 💡 Panel "¿Qué puedo preguntar?" en la UI con 29 ejemplos en 6 categorías
- 🎨 Sidebar dark theme profesional
- 📄 `docs/capability_matrix.md` — matriz completa de capacidades
- 📄 `.gitignore`, `LICENSE`, `CHANGELOG.md` — archivos de proyecto profesional

### Changed
- Navegación simplificada: logo primero, luego Chat/Dashboard
- Sidebar sin consultas rápidas duplicadas (reemplazadas por panel en chat)

## v0.2 (2026-07-23)

### Added
- 🚦 PageSpeed Insights API — score, LCP, CLS, INP, TTFB, FCP
- 🕸️ Validador de sitemaps y robots.txt con detección de conflictos
- 📊 Dashboard de KPIs en vivo desde tool_calls_log
- 🌍 Detección de AI Overviews / SGE
- 🗺️ README y ROADMAP completos

## v0.1 (2026-07-22)

### Added
- 🧠 Orquestador DeepSeek V4 Flash con tool-calling loop
- 🔍 Wigolo MCP integrado (search, fetch, extract, crawl, research)
- 📊 OpenSEO MCP (keywords, domain overview, SERPs, backlinks)
- 💬 Chat UI con Streamlit
- ⚙️ Config centralizada desde .env
