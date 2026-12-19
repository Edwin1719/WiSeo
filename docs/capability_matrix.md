# Matriz de Capacidades — Wiseo v0.10.1

> **Última revisión:** 2026-12-19 · **27 tools** · **119 tests**
> Stack: Streamlit + DeepSeek + Wigolo (gratis) + treg (medido, pay-per-call con tope) + PageSpeed Insights + SQLite + GEO/AEO

---

## Tools disponibles (27)

### Wigolo — investigación web gratuita (6)

| Tool | Qué datos produce |
|---|---|
| `wigolo_search` | Resultados de búsqueda web multi-motor con reranking |
| `wigolo_fetch` | Contenido completo de una URL en markdown |
| `wigolo_extract` | Headings, meta tags, JSON-LD, schema, tablas, metadata |
| `wigolo_crawl` | Mapa de URLs de un sitio (BFS/DFS/sitemap) |
| `wigolo_research` | Reporte sintetizado multi-fuente sobre un tema |
| `wigolo_find_similar` | Páginas web temáticamente similares (link building, competencia) |

### treg — datos SEO medidos, pay-per-call (10)

| Tool | Qué datos produce | Costo aprox. |
|---|---|---|
| `treg_keywords` | Volumen de búsqueda, dificultad, CPC, competencia | ~$0.0018/resultado |
| `treg_keyword_ideas` | Ideas de keywords relacionadas a una semilla | ~$0.001/resultado |
| `treg_domain_overview` | Tráfico orgánico, keywords, clics y presupuesto de anuncios | ~$0.001/fila |
| `treg_serp` | Top SERP actual con posiciones, URLs y snippets | por llamada |
| `treg_backlinks_summary` | Total de backlinks y dominios de referencia | por llamada |
| `treg_backlinks_profile` | Perfil de dominios de referencia con autoridad y enlaces | por llamada |
| `treg_ai_citations` | Citas reales de la marca en 5 motores de IA (ChatGPT, Perplexity, Gemini, Copilot, AI Overviews) | por motor |
| `treg_ai_overview` | AI Overview real de Google y fuentes citadas | por llamada |
| `treg_share_of_voice` | Share of Voice medido de la marca vs competidores en IA | por motor |
| `treg_local_pack` | Local pack de Google: posiciones, rating, reseñas, teléfono, dirección | por llamada |

### Persistencia local y SEO local — SQLite (4)

| Tool | Fuente | Qué datos produce |
|---|---|---|
| `seo_track_keywords` | treg + SQLite | Posición actual del dominio por keyword (hasta 10) y snapshot histórico |
| `seo_rank_history` | SQLite | Historial de posiciones por keyword y delta primera→última |
| `seo_onpage_audit` | treg + HTML + SQLite | Score on-page, 52 checks, `hreflang`, JSON-LD, snapshot y drift vs auditoría previa |
| `seo_local_audit` | treg + HTML + SQLite | Local pack + ficha Google Maps + reseñas recientes + consistencia NAP contra la web |

### PageSpeed y SEO técnico local (3)

| Tool | Fuente | Qué datos produce |
|---|---|---|
| `pagespeed_analyze` | Google API | Score, LCP, CLS, INP, TTFB, FCP, Speed Index |
| `seo_validate_sitemaps` | httpx (local) | robots.txt (incluye `robots_raw`), sitemaps XML, conflictos Disallow/SearchAction |
| `seo_ai_overview` | Wigolo + heurística | Indicios de AI Overview y fuentes para una keyword (estimación) |

### GEO — visibilidad en motores de IA gratuita (4)

| Tool | Fuente | Qué datos produce |
|---|---|---|
| `geo_llms_txt` | httpx + reglas | Validez de `llms.txt`: secciones, URLs, sugerencias |
| `geo_citation_check` | Wigolo | Estimación de citas de marca en 6 plataformas de IA (Citation Score) |
| `geo_content_audit` | Wigolo + reglas | Score GEO 0-100 con 5 señales (structured data, estadísticas/fuentes, headings, frescura, profundidad) y recomendaciones |
| `geo_share_of_voice` | Wigolo | Ranking de visibilidad estimada de marca vs competidores en IA |

**Tools sensibles (13):** las 10 `treg_*` (gastan crédito) y `seo_track_keywords`, `seo_onpage_audit`, `seo_local_audit` (gastan treg y/o escriben SQLite). En el chat requieren confirmación explícita del usuario antes de ejecutarse; si se rechazan, el agente continúa con las gratuitas y registra `denied: true`.

---

## Capacidades para el usuario final (12)

| # | Capacidad | Tools | Ejemplo de consulta |
|---|---|---|---|
| 1 | **Velocidad y Core Web Vitals** | `pagespeed_analyze` | *"Analiza la velocidad de nike.com en mobile vs desktop"* |
| 2 | **Auditoría on-page y drift** | `seo_onpage_audit`, `wigolo_extract`, `wigolo_fetch` | *"Haz una auditoría on-page completa de mi sitio y compárala con la anterior"* |
| 3 | **Indexación, robots y sitemaps** | `seo_validate_sitemaps`, `wigolo_crawl` | *"¿Hay conflictos entre robots.txt y mi sitemap?"* |
| 4 | **Keywords y SERP medidos** | `treg_keywords`, `treg_keyword_ideas`, `treg_serp` | *"Investiga 'zapatos running Colombia' con volumen y dificultad"* |
| 5 | **Competencia y backlinks** | `treg_domain_overview`, `treg_backlinks_summary`, `treg_backlinks_profile`, `wigolo_find_similar` | *"Analiza tráfico y backlinks de mi competidor"* |
| 6 | **Prospección de link building** | `wigolo_find_similar`, `wigolo_search`, `wigolo_fetch` | *"Encuentra sitios similares a databiq.com para guest posting"* |
| 7 | **Contenido y mercado** | `wigolo_extract`, `wigolo_fetch`, `wigolo_research`, `wigolo_search` | *"Investiga el mercado de BI en Colombia 2026"* |
| 8 | **GEO medido en motores de IA** | `treg_ai_citations`, `treg_ai_overview`, `treg_share_of_voice` | *"¿Mi marca es citada por ChatGPT y Perplexity? Compara vs competidores"* |
| 9 | **GEO gratuito y llms.txt** | `geo_llms_txt`, `geo_citation_check`, `geo_content_audit`, `geo_share_of_voice` | *"Valida el llms.txt de mi sitio y audita mi página para IA"* |
| 10 | **SEO local y NAP** | `treg_local_pack`, `seo_local_audit` | *"Audita mi ficha de Google Maps y la consistencia de mi NAP"* |
| 11 | **Tracking histórico de rankings** | `seo_track_keywords`, `seo_rank_history` | *"Rastrea mis 5 keywords principales y muéstrame el histórico"* |
| 12 | **Informe ejecutivo exportable** | `report_builder`, `snippet_guard`, `business_impact`, `components` | *"Auditoría SEO/GEO/AEO completa de ejemplo.com"* |

---

## Categorías de la UI (panel "¿Qué puedo preguntar?")

| # | Categoría | Tools principales |
|---|---|---|
| 1 | 🚦 Velocidad y Rendimiento | `pagespeed_analyze` |
| 2 | 🔍 Auditoría SEO | `seo_onpage_audit`, `seo_validate_sitemaps`, `wigolo_extract`, `wigolo_crawl` |
| 3 | 🔑 Keywords y SERP | `treg_keywords`, `treg_keyword_ideas`, `treg_serp`, `seo_ai_overview` |
| 4 | 📊 Competencia y Mercado | `treg_domain_overview`, `treg_backlinks_*`, `wigolo_find_similar`, `wigolo_research` |
| 5 | 🔗 Link Building | `wigolo_find_similar`, `treg_backlinks_*` |
| 6 | 📈 Contenido | `wigolo_extract`, `wigolo_fetch`, `wigolo_research` |
| 7 | 🤖 GEO — Visibilidad en IA | `treg_ai_citations`, `treg_share_of_voice`, `geo_llms_txt`, `geo_citation_check`, `geo_content_audit` |

---

## Medición, costos y calidad

- **Gratis vs medido:** `wigolo_*`, `pagespeed_analyze`, `seo_validate_sitemaps`, `seo_ai_overview` y `geo_*` (estimaciones) no tienen costo por llamada; treg solo se usa para datos medidos y cada llamada reporta su costo.
- **Tope de gasto:** `TREG_MAX_COST_USD` (default $0.05/consulta). En GEO medido, si el presupuesto no cubre todos los motores se ejecutan los que quepan y se reporta `platforms_skipped` / `partial: true`; los motores fallidos se excluyen del denominador (`platforms_failed`, `platforms_measured`).
- **Aprobaciones:** tools sensibles requieren confirmación en la UI (ver arriba).
- **Anti-alucinación:** `snippet_guard.py` valida JSON-LD/JSON/robots.txt/XML, contrasta URLs contra `robots.txt` medido y exige placeholders `{{campo}}` para campos sensibles sin respaldo.
- **Prompt injection:** resultados de tools delimitados como `<tool_output ... untrusted="true">`; tope de rondas `max_tool_rounds=10`.
- **Entregables:** Excel (17 hojas) y PDF con resumen ejecutivo, matriz competitiva, plan P0/P1/P2, revisión de snippets, cuantificación económica (supuestos visibles, uplift máximo 25%), metodología, fuentes y costo total en USD.
- **Calidad del código:** 119 tests sin red, `ruff check .` limpio, CI en `.github/workflows/ci.yml`.
