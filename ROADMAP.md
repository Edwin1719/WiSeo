# 🗺️ ROADMAP — Wiseo (SEO Agent)

> **Versión actual:** v0.10.1 · **Alcance de este documento:** solo trabajo pendiente
> **Stack:** Streamlit + DeepSeek V4 Flash + Wigolo + treg (MCP, pay-per-call) + Google PageSpeed Insights + SQLite
> **Tests:** 119 casos en `tests/` (0 dependencias de red)
> **Última revisión:** 2026-12-19

Las capacidades ya implementadas (v0.5–v0.10) están documentadas en `README.md` y `CHANGELOG.md` y **no se repiten aquí**: datos SEO medidos con treg, GEO medido (5 motores de IA) con presupuesto parcial y exclusión de motores fallidos, rank tracking/drift y auditoría on-page con SQLite, SEO local (local pack, Maps, reseñas, NAP), informe MVP vendible (resumen ejecutivo, benchmark competitivo, plan P0/P1/P2, snippets validados, costo treg y cuantificación económica) e informe Excel/PDF con metodología, fuentes y costo.

**Base que ya existe y debe reutilizarse (no reconstruir):**

- Tools treg: `treg_keywords`, `treg_keyword_ideas`, `treg_domain_overview`, `treg_serp`, `treg_backlinks_summary`, `treg_backlinks_profile`, `treg_ai_citations`, `treg_ai_overview`, `treg_share_of_voice`, `treg_local_pack`.
- Tools locales/SQLite: `seo_track_keywords`, `seo_rank_history`, `seo_onpage_audit` (score, 52 checks, hreflang, JSON-LD, drift), `seo_local_audit`.
- Base gratuita intacta: Wigolo (`search`, `fetch`, `extract`, `crawl`, `research`, `find_similar`), `geo_*`, `seo_ai_overview`, `seo_validate_sitemaps` (guarda `robots_raw` además del resumen), `pagespeed_analyze`.
- Entregable implementado: `report_builder.py` (resumen ejecutivo, benchmark, plan de acción, costo, hojas `Snippets`/`Costos`/`SERP`), `snippet_guard.py` (validación JSON-LD/robots/XML y placeholders) y `business_impact.py` (cuantificación económica conservadora con tope de uplift 25%).
- Exportación: `export_to_excel` / `export_to_pdf` con hojas/secciones de metodología, fuentes, costo, resumen ejecutivo, cuantificación económica y revisión de snippets; `build_report_metadata`.
- Guardrails y calidad (v0.10.1): confirmación del usuario para tools sensibles (`treg_*`, `seo_track_keywords`, `seo_onpage_audit`, `seo_local_audit`), tope de rondas de tools (`max_tool_rounds=10`), resultados de tools delimitados como datos no confiables, CI con `ruff` + `pytest` y 119 tests.

---

## 🎯 Visión

Plataforma unificada de análisis **SEO + GEO + AEO** desde lenguaje natural, con costo controlado (núcleo gratuito con Wigolo/PageSpeed/DeepSeek; datos medidos vía treg con tope por consulta) y sin SAAS de $50-100/mes.

---

## 🧭 Principios de diseño

1. **Costo controlado** — Wigolo/DeepSeek/PageSpeed son gratis; treg solo para datos medidos con tope por consulta (`TREG_MAX_COST_USD`, default $0.05). Nunca romper el flujo si treg falla o se agota.
2. **Lenguaje natural primero** — todo accesible desde el chat del agente.
3. **No duplicar ni tocar lo que funciona** — si Wigolo o una tool existente ya lo cubre, se reutiliza; las tools gratuitas/estimadas (`geo_*`, `wigolo_*`) no se reemplazan por versiones pagas.
4. **Exportable y auditable** — resultados con metodología, fuentes y costo.
5. **Testing** — cada feature nueva incluye tests pytest con mocks (0 red).
6. **Atribución** — las ideas adaptadas de terceros se citan (ver Referencias).

---

## 📦 Roadmap por fases (pendiente)

### Fase 1 — SEO técnico (prioridad alta)

| ID | Feature | Esfuerzo | Costo | Origen |
|---|---|---|---|---|
| 1.1 | Generación de sitemaps XML | 1.5h | $0 | claude-seo |
| 1.2 | Validación hreflang / SEO internacional | 2h | $0 | claude-seo |
| 1.3 | Auditoría de imágenes | 2h | $0 | claude-seo |
| 1.4 | Mapa de enlazado interno y páginas huérfanas | 3h | $0 | claude-seo |

**1.1 Generación de sitemaps XML** — a partir del crawl (Wigolo `crawl`) generar sitemap de URLs, validarlo y ofrecerlo descargable. Complementa el validador ya existente (`seo_validate_sitemaps`).

**1.2 Validación hreflang** — `seo_onpage_audit` ya extrae los pares `hreflang`/`href`; falta validar reciprocidad, `x-default`, idiomas faltantes y URLs inexistentes.

**1.3 Auditoría de imágenes** — `seo_onpage_audit` solo reporta el conteo de imágenes; falta alt text presente/descriptivo, nombres de archivo, formatos modernos (WebP/AVIF), dimensiones y peso.

**1.4 Enlazado interno y huérfanas** — crawl BFS → grafo de enlaces internos, oportunidades de enlazado y páginas sin enlaces entrantes (hoy solo se reporta `internal_links_count` en la auditoría on-page).

---

### Fase 2 — Contenido e intención (prioridad media-alta)

| ID | Feature | Esfuerzo | Costo | Origen |
|---|---|---|---|---|
| 2.1 | Analizador semántico TF-IDF | 5-6h | $0 | Propio |
| 2.2 | Clasificador de intención de búsqueda | 3h | $0 | Propio |
| 2.3 | Detector de canibalización de keywords | 4h | $0 | Propio |
| 2.4 | Content brief + clustering SERP | 4h | $0 | claude-seo |
| 2.5 | E-E-A-T heurístico | 3h | $0 | claude-seo |

**2.1 TF-IDF** — texto principal vía `wigolo_fetch`/`extract` y TF-IDF contra el top 10 del SERP (`treg_serp`), términos faltantes y densidad de keywords. La legibilidad Flesch-Kincaid ya la entrega `seo_onpage_audit`, no repetirla. Dependencias: `scikit-learn` (ya instalado).

**2.2 Clasificador de intención** — SERP dominante (blogs, productos, categorías, video), features (snippet, PAA, knowledge panel, shopping), intención y tipo de contenido recomendado. Dependencias: `treg_serp` + Wigolo + DeepSeek.

**2.3 Canibalización** — agrupar URLs por tema, detectar solapamiento, recomendar consolidación/redirección. Dependencias: Wigolo `crawl`/`search` + similitud semántica.

**2.4 Content brief** — brief accionable (keywords objetivo, outline, entidades, enlaces internos sugeridos) derivado de `treg_serp` + `treg_keywords` + `wigolo_search`/`fetch` + clustering semántico.

**2.5 E-E-A-T heurístico** — autoría visible, credenciales, fechas de publicación/actualización, fuentes citadas, páginas about/contacto y señales de confianza. Alimenta el score GEO y AEO. Dependencias: `wigolo_extract`.

---

### Fase 3 — Schema, salida y reportes (prioridad alta)

| ID | Feature | Esfuerzo | Costo | Origen |
|---|---|---|---|---|
| 3.1 | Validador por tipo y generador de Schema.org | 3h | $0 | claude-seo |
| 3.2 | Contrato JSON normalizado del "Action Plan" | 1.5h | $0 | claude-seo |

**3.1 Schema.org** — `seo_onpage_audit` lista tipos JSON-LD e inválidos y `snippet_guard.py` ya valida sintaxis, URLs contra `robots.txt`, `SearchAction` bloqueados, XML y placeholders. Falta validar propiedades requeridas/obligatorias por tipo (`FAQPage`, `HowTo`, `Article`, `Organization`, `Product`, `BreadcrumbList`) y ofrecer un generador asistido de snippets válidos.

**3.2 Action Plan (contrato de salida)** — `report_builder.py` ya extrae el plan P0/P1/P2 del informe a una hoja estructurada y el prompt exige responsable/KPI/verificación. Falta un esquema JSON normalizado y validado en el orquestador (`issue`, `impacto`, `por qué importa`, `cómo arreglarlo`, `cómo verificar que funcionó`). *Cambio transversal, primero de la lista.*

---

### Fase 4 — Monitoreo (prioridad media)

| ID | Feature | Esfuerzo | Costo | Origen |
|---|---|---|---|---|
| 4.1 | Dashboard histórico de rank tracking | 4h | $0 | Propio |
| 4.2 | Alertas de cambios en SERP | 4h | ~$0.02/consulta | Propio |

**4.1 Dashboard histórico** — el backend SQLite ya existe (`seo_track_keywords` guarda snapshots y `seo_rank_history` devuelve serie + delta); falta visualización en `pages/dashboard.py` (gráfico Plotly por keyword) y alerta cuando el cambio sea ≥5 posiciones.

**4.2 Alertas SERP** — comparar el top 10 actual (`treg_serp`) contra el anterior: nuevos competidores, salidas y cambios de snippet. Reutiliza SQLite/`rank_snapshots` (añadir tabla de resultados si se requiere), sin duplicar persistencia.

---

### Fase 5 — Producto y automatización (prioridad media-baja)

| ID | Feature | Esfuerzo | Costo | Origen |
|---|---|---|---|---|
| 5.1 | Persistencia de sesiones y proyectos | 3h | $0 | Propio |
| 5.2 | Comparativa multi-dominio | 4h | ~$0.03/dominio | Propio |
| 5.3 | Plugin de navegador | 6-8h | $0 | Propio |
| 5.4 | Dashboard GEO | 3h | $0 | Propio |
| 5.5 | Paquete descargable para operador no técnico | 8-12h | $0 | Propio |

**5.1 Persistencia de sesiones** — SQLite ya persiste snapshots de ranking y auditorías; falta historial de conversaciones, keywords investigadas, caché por dominio y configuración de proyectos entre sesiones.

**5.2 Comparativa multi-dominio** — 3-5 dominios lado a lado: keywords compartidas/exclusivas, backlinks (`treg_backlinks_summary`/`treg_backlinks_profile`), solapamiento y fortalezas relativas. Dependencias: `treg_domain_overview` + `treg_keywords` + `treg_backlinks_profile`.

**5.3 Plugin de navegador** — extensión que envía la URL actual al agente y muestra un resumen; requiere API ligera (FastAPI) sobre el backend de Streamlit.

**5.4 Dashboard GEO** — pestaña con citas medidas por plataforma (`treg_ai_citations`), Share of Voice (`treg_share_of_voice`), score GEO estimado (`geo_content_audit`) y evolución temporal (guardar snapshots GEO en SQLite; hoy hay herramientas pero no histórico ni dashboard).

**5.5 Paquete descargable para operador no técnico** — objetivo comercial: vender Wiseo como aplicación instalable para personas con poca base técnica después de validarlo como servicio de asesoría. Alcance: instalador/lanzador Windows (PyInstaller/Inno Setup), comando `doctor`, asistente de primera ejecución para API keys (DeepSeek, PageSpeed, treg opcional), playbooks guiados por botones (auditoría completa, seguimiento mensual, auditoría local), pin de versión de Wigolo (`npx wigolo@x.y.z` en vez de `-y wigolo`), exclusión de `.env` y `data/` en el paquete, licencia comercial/EULA (el repo está en MIT y permitiría redistribución) y guía del operador. Depende de 5.1 para persistencia por proyecto si se vende como herramienta multi-cliente.

---

### Fase 6 — AEO: Answer Engine Optimization (prioridad alta)

> **Contexto:** AEO optimiza contenido para answer engines y asistentes (AI Overviews, ChatGPT Search, Perplexity, Gemini, Copilot, DeepSeek). Complementa la medición GEO con **answerability**. Sin headless browser.

| ID | Feature | Esfuerzo | Costo | Origen |
|---|---|---|---|---|
| 6.1 | Auditoría del acceso de crawlers IA en `robots.txt` | 1h | $0 | claude-seo |
| 6.2 | Agent readiness (subset: Markdown/HTML limpio + alternates) | 2h | $0 | claude-seo |
| 6.3 | AEO Content Audit (answerability score) | 3-4h | $0 | Propio |
| 6.4 | Benchmark AEO vs competidores | 3h | $0 | claude-seo |
| 6.5 | Score combinado SEO + GEO + AEO | 2h | $0 | Propio |

**6.1 Crawlers IA en `robots.txt`** — detectar bloqueos involuntarios a `GPTBot`, `OAI-SearchBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended` y `DeepSeek`. Reutiliza el parser de `seo_validate_sitemaps` (que ya conserva `robots_raw`) y la validación de URLs de `snippet_guard.py`; falta una tool específica que evalúe reglas por bot, `Content-Signal` y cobertura de `OAI-SearchBot`.

**6.2 Agent readiness (subset)** — versión Markdown accesible, HTML limpio sin gating JS crítico, `llms.txt` presente (ya validado por `geo_llms_txt`) y sitemaps para agentes. *Fuera de alcance: WebMCP y Lighthouse Agentic Browsing.*

**6.3 AEO Content Audit** — score 0-100 con señales: resumen/definición al inicio, estructura Q&A (H2 preguntas), FAQ schema (o ausencia), pasos numerados, listas y tablas, claridad de párrafos, frescura y datos citables. Dependencias: `wigolo_extract` + `wigolo_fetch` + validación Python.

**6.4 Benchmark AEO** — comparar answerability de la propia página contra 3-5 competidores del SERP (`treg_serp`) y detectar preguntas que la competencia responde y el sitio no.

**6.5 Score combinado** — una sola respuesta con desglose SEO / GEO / AEO y recomendación unificada priorizada.

---

### Fase 7 — GEO avanzado (prioridad media)

| ID | Feature | Esfuerzo | Costo | Origen |
|---|---|---|---|---|
| 7.1 | Ampliar auditoría de contenido GEO de 5 a 14 señales | 4h | $0 | Propio |

**7.1** — `geo_content_audit` (Wigolo) mantiene las 5 señales actuales: structured data, estadísticas y fuentes, headings, frescura y profundidad. Señales pendientes (9): densidad de entidades, citabilidad refinada de fuentes, legibilidad, FAQ/HowTo schema, E-E-A-T de autoría, multimedia, enlazado interno, frases citables y completitud semántica. *Nota: la medición de citas/SoV en motores reales ya existe con `treg_ai_citations`/`treg_share_of_voice`; esta fase es solo la auditoría de contenido.*

---

### Fase 8 — Refactorización profesional del código (prioridad media, diferida)

**Objetivo:** reducir deuda técnica, eliminar duplicación y código muerto, y dejar una base más corta, directa y mantenible **sin perder ninguna funcionalidad, tool, calidad de medición ni eficiencia**. Prioridad de **compactar en los módulos existentes**, no de fragmentar en archivos pequeños.

**Decisión (2026-12-19):** diferida. El código funciona (119 tests verdes) y la duplicación literal es baja (2 helpers repetidos, en tests); los tests mockean LLM/MCP/HTTP, así que un refactor masivo hoy tiene riesgo alto y beneficio principalmente estético. Se ejecutará por partes cuando un feature toque esas zonas o se añadan varias tools (regla boy-scout), empezando por el registro único de tools si se agregan tools nuevas.

| ID | Feature | Esfuerzo | Costo | Origen |
|---|---|---|---|---|
| 8.1 | Refactorización integral y limpieza de deuda técnica | 8-10h | $0 | Propio |

**8.1 Alcance de la refactorización:**

- **Inventario de código muerto y duplicado:** ejecutar `ruff`, `vulture`/detección de imports, funciones, constantes, ramas y tools no usadas; eliminar restos obsoletos de OpenSEO/DataForSEO y helpers repetidos.
- **Consolidar utilidades:** unificar parseo/serialización de resultados, `_join_cell`/fechas/JSON, metadata de reportes, manejo de errores y formatos de tool results entre `orchestrator.py`, `local_tools.py`, `treg_tools.py`, `report_builder.py`, `components.py` y `streamlit_app.py`.
- **Compactar sin fragmentar:** reducir duplicación estructural (builder de schemas, registro único de tool = schema + handler + `SENSITIVE_TOOLS` + label, helpers puros compartidos como `_norm`/`_parse_args`/`_to_float`, `collect_evidence(tools_log)` compartido entre métricas/benchmark/impacto) manteniendo los módulos actuales; crear módulos nuevos solo si hay una responsabilidad claramente separada. Las funciones largas (`export_to_pdf`, `build_report_sheets`) se descomponen con helpers locales en el mismo archivo.
- **Estandarizar contratos:** mismo patrón de éxito/error/limitación para todas las tools; mantener intactos `platforms_failed`, presupuesto parcial, `robots_raw`, snippets y cuantificación económica.
- **Criterios de aceptación:** `pytest` con los 119 tests vigentes verdes; mismas 27 tools y mismos resultados funcionales; sin cambios en llamadas/costos a treg, DeepSeek, Wigolo o PageSpeed; reducción medible de líneas duplicadas/LOC; `ruff` sin errores nuevos; README/CHANGELOG actualizados. Si se tocan schemas de tools, snapshot previo de `ALL_TOOLS` (JSON exacto) y comparación después.
- **Restricción:** refactor estructural únicamente. No tocar la lógica de Wigolo, PageSpeed, `geo_*`, presupuestos ni comportamiento de las tools existentes.

---

### Fase 9 — Backlog técnico (baja prioridad)

| ID | Archivo | Hallazgo | Esfuerzo |
|---|---|---|---|
| M2 | `clients.py` | `WigoloClient.agent()` existe sin tool definition | ~5 min |
| M4 | `components.py` | `delta_color` en `metric_card`: 6 líneas → 1 ternario | ~1 min |
| L3 | `orchestrator.py` | `ToolResult.role` nunca se lee | ~1 min |
| L4 | `orchestrator.py` | `str(search_result).lower()` frágil en `_check_ai_overview` | ~3 min |
| L5 | `orchestrator.py` | Key `"title"` devuelve URL en `pagespeed_analyze` | ~1 min |
| M5 | `src/utils/store.py` | Sin retención: `rank_snapshots` y `audit_snapshots` crecen indefinidamente; añadir `Store.prune()` y política (p. ej. 180/365 días) | ~1h |

---

## 📊 Resumen de esfuerzo (trabajo pendiente)

| Fase | Tema | Esfuerzo |
|---|---|---|
| 1 | SEO técnico | ~8.5h |
| 2 | Contenido e intención | ~19.5h |
| 3 | Schema y contrato de salida | ~4.5h |
| 4 | Monitoreo (pendientes) | ~8h |
| 5 | Producto y automatización | ~24-30h |
| 6 | AEO | ~11-12h |
| 7 | GEO avanzado | ~4h |
| 8 | Refactorización profesional | ~8-10h |
| 9 | Backlog técnico | ~0.2h |

**Total:** ~88–97h de desarrollo pendiente · **Costo de herramientas:** núcleo $0; treg opcional pay-per-call (~$0.0002–0.02/llamada, tope $0.05/consulta).

---

## 🧭 Orden de ejecución recomendado (sprints)

> Regla: primero lo barato que mejora todo (contrato de salida) y lo alineado con el diferencial del producto (AEO/GEO), después profundidad técnica y monitoreo.

| Sprint | Contenido | Resultado |
|---|---|---|
| **A (inmediato)** | 3.2 Action Plan · 6.1 robots IA · 6.3 AEO audit · 3.1 Schema | Producto "responde como auditor": plan priorizado + AEO + schema |
| **B** | 1.1 sitemap gen · 1.2 hreflang · 1.3 imágenes · 1.4 enlazado interno | SEO técnico completo sobre la base on-page actual |
| **C** | 4.1 dashboard rank · 4.2 alertas SERP · 5.4 dashboard GEO | Monitoreo recurrente y visualización histórica |
| **D** | 2.1 TF-IDF · 2.2 intención · 2.5 E-E-A-T | Análisis de contenido competitivo |
| **E** | 5.1 persistencia sesiones/proyectos · 5.2 multi-dominio · 6.2 agent readiness | Producto persistente y comparativo |
| **F** | 2.3 canibalización · 2.4 content brief · 6.4 benchmark AEO · 6.5 score combinado · 7.1 14 señales | Cobertura avanzada de contenido y GEO |
| **G** | 5.3 plugin navegador · 9 backlog técnico | Extensión y pulido final |
| **H (estabilización)** | 8.1 Refactorización profesional | Código más corto, sin duplicación, mismas capacidades y 119 tests verdes (diferida hasta necesidad real) |
| **I (comercialización)** | 5.5 Paquete descargable para operador no técnico | Edición instalable y licenciable para vender a mercado |

---

## 🚫 Fuera de alcance

| Capacidad | Por qué no se replica |
|---|---|
| Lighthouse Agentic Browsing / WebMCP | Requiere Chromium headless propio y ejecución JS; fuera del stack actual |
| Runtime y 20 agentes de Claude Code | Plataforma ajena (plugin de Claude Code); lo replicable son ideas, no código |
| Auditorías de 10-15 min con 17 agentes paralelos | Modelo de producto distinto (crawl profundo) frente a consulta conversacional |

> Local SEO (local pack, Maps, reseñas, NAP) y backlinks **ya están cubiertos** por treg (`treg_local_pack`, `seo_local_audit`, `treg_backlinks_*`).

---

## 📚 Referencias

- **claude-seo** — plugin SEO para Claude Code, MIT: https://github.com/AgriciDaniel/claude-seo
- **FLOW** — framework de prompts SEO, CC BY 4.0: https://github.com/AgriciDaniel/flow
- **treg** — catálogo de tools/API pay-per-call vía MCP: https://treg.to/docs
- Las capacidades de las fases 1.1–1.4, 2.4, 2.5, 3.x, 6.x y 7.1 adaptan **ideas y checklists** de `claude-seo` a DeepSeek + Wigolo + treg + Streamlit. No se copian archivos de skills sin atribución.

---

## 👤 Sobre este documento

Este ROADMAP contiene **solo trabajo pendiente**. Lo implementado se documenta en `README.md`, `CHANGELOG.md` y `docs/capability_matrix.md`. Al completar un item: eliminarlo de aquí, registrarlo en CHANGELOG/README con su evidencia y actualizar la tabla de esfuerzo.
