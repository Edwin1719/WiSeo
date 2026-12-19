# 🔍 Wiseo

**by Edwin Quintero Alzate — DATABiQ**

**Agente virtual de SEO + GEO inteligente** — consulta en lenguaje natural y obtén análisis profesionales de cualquier sitio web: estructura on-page, velocidad, Core Web Vitals, sitemaps, visibilidad en motores de IA, competidores y más. Sin depender de Semrush, Ahrefs ni suscripciones costosas.

**Versión actual:** v0.10.1 · **27 tools** (Wigolo + treg + PageSpeed + geo/seo locales) · **119 tests**

![](https://github.com/Edwin1719/WiSeo/blob/main/docs/Wiseo.jpeg)

---

## 🧠 El problema que resuelve

El SEO profesional tradicional requiere:
- **Múltiples herramientas** (Semrush, Ahrefs, PageSpeed, Sitebulb...) cada una con su propia suscripción
- **Curva de aprendizaje** alta para interpretar datos de fuentes distintas
- **Trabajo manual** para cruzar información de velocidad, contenido, backlinks y sitemaps
- **Costos elevados** que empiezan en $100+/mes

**Wiseo unifica todo en una sola conversación**, con costos de ~$0.27 por cada 1M de tokens de DeepSeek (centavos por análisis completo). **Ahora con SEO + GEO + AEO** — analiza si tu marca es citada por ChatGPT, Perplexity, Gemini, Google AI Overviews, Copilot y DeepSeek, y entrega un informe accionable con evidencia, costo y cuantificación económica.

---

## ⚙️ Cómo lo resuelve

```
  Tu pregunta  →  DeepSeek V4  →  ¿Herramienta necesaria?  →  Wigolo / PageSpeed / treg
       ↑                         │                                   │
       └─────────────────────────┴────── respuesta final ◀───────────┘
```

DeepSeek V4 (Flash o Pro) orquesta la conversación, decide qué herramientas necesita y sintetiza los resultados en respuestas claras y accionables.

| Componente | Qué hace | Costo |
|---|---|---|
| **🧠 DeepSeek V4 Flash/Pro** | Orquestador — razona, decide, sintetiza | ~$0.27/M tokens |
| **🔍 Wigolo MCP** | Búsqueda web, extracción de contenido, crawl de sitios, research | **$0** (ilimitado) |
| **🚦 Google PageSpeed Insights** | Velocidad, Core Web Vitals, diagnóstico de rendimiento | **$0** (25k/día) |
| **📊 treg MCP** *(opcional)* | Keywords, backlinks, SERPs, tráfico, citas GEO, SEO local y auditoría on-page (medidos) | prepago ~$0.0002–0.02/llamada, con tope por consulta |

---

## ✨ Capacidades actuales

### 🚦 PageSpeed Insights
- Score de rendimiento (0-100) en mobile y desktop
- Métricas: LCP, CLS, INP, TTFB, FCP, Speed Index
- Recomendaciones automáticas de mejora

### 🕸️ Validador de Sitemaps y robots.txt
- Parseo de directivas robots.txt (User-agent, Disallow, Allow, Sitemap)
- Validación de sitemaps XML (índice y hojas)
- Detección de conflictos entre Disallow y URLs incluidas en sitemap

### 🔍 Investigación web (Wigolo)
- Búsqueda multi-motor con reranking semántico
- Extracción de contenido, headings, schema markup, metadatos
- Crawl multi-página (BFS, DFS, sitemap)
- Investigación profunda de temas y tendencias
- 🔗 **Prospector de similares**: descubre páginas web temáticamente similares para link building, análisis competitivo y guest posting ($0)

### 🤖 Detección de AI Overviews
- Verifica si una keyword activa respuestas generadas por IA en buscadores
- Identifica fuentes citadas en los AI Overviews
- Recomienda optimización para aparecer en resultados de IA


### 🤖 GEO — Generative Engine Optimization *(nuevo)*
- **Validador llms.txt**: detecta y valida llms.txt para crawlers de IA (ChatGPT, Perplexity, Gemini)
- **Detector de citas en IA**: verifica si tu marca es citada en 6 plataformas (Google AI Overviews, ChatGPT Search, Perplexity, Gemini, Copilot, DeepSeek)
- **Auditoria de contenido GEO**: score 0-100 con 5 senales (structured data, estadisticas, headings, frescura, profundidad)
- **Share of Voice**: ranking competitivo de visibilidad en IA vs competidores
- **Sin costo adicional**: funciona con Wigolo + DeepSeek; los datos medidos de treg son opcionales

### 📊 Dashboard de KPIs
- Keywords investigadas, dominios analizados, SERPs consultados
- Tools ejecutadas y análisis PageSpeed realizados
- Se actualiza automáticamente con cada consulta

### 📈 Datos SEO medidos con treg *(opcional, pay-per-call)*
- Volumen de búsqueda, dificultad y CPC (`treg_keywords`, `treg_keyword_ideas`)
- Tráfico y keywords de competidores (`treg_domain_overview`)
- Resultados SERP en vivo (`treg_serp`)
- Perfil y dominios de backlinks (`treg_backlinks_summary`, `treg_backlinks_profile`)
- **GEO medido** (opcional): citas reales en 5 motores de IA (`treg_ai_citations`), AI Overview real de Google (`treg_ai_overview`) y Share of Voice medido (`treg_share_of_voice`). Las tools `geo_*` con Wigolo siguen intactas como estimación gratuita
- **Calidad de medición GEO**: si un motor falla o devuelve respuesta vacía se reporta en `platforms_failed` y se excluye del denominador; Citation Score y SoV se calculan solo sobre `platforms_measured` (AI Overview `not_served` sí cuenta como medición válida)
- Sin Docker ni API keys propias: solo conexión MCP a treg y saldo prepago
- Presupuesto máximo por consulta (`TREG_MAX_COST_USD`, default $0.05); si se agota o treg no está disponible, el agente sigue funcionando solo con Wigolo. En las tools GEO (`treg_ai_citations`, `treg_share_of_voice`), si el presupuesto no cubre los 5 motores se miden los que quepan y los omitidos se reportan en `platforms_skipped` (`partial: true`), en vez de bloquear toda la medición

### 🗄️ Persistencia local y monitoreo (SQLite)
- `seo_track_keywords`: registra keywords y guarda la posición del dominio en el SERP actual (vía treg) para hasta 10 keywords
- `seo_rank_history`: evolución de posiciones por keyword y delta primera→última (gratis, sin APIs)
- `seo_onpage_audit`: auditoría on-page real (**score 0-100 + 52 checks** vía DataForSEO/treg), extracción de `hreflang` y JSON-LD del HTML, snapshot guardado y **drift** contra la auditoría previa
- Base de datos en `data/wiseo.db` (configurable con `WISEO_DB_PATH`); se crea sola y está en `.gitignore`

### 📍 SEO local *(treg)*
- `treg_local_pack`: ranking en el local pack de Google para una keyword local (posición, rating, reseñas, teléfono, dirección)
- `seo_local_audit`: combina local pack + ficha de Google Maps (place_id, rating, total de reseñas) + últimas 5 reseñas analizadas (promedio, positivas/negativas, respuestas del dueño) + **consistencia NAP** (nombre, teléfono, dirección) contra el sitio web
- Costo treg aprox. $0.003 por auditoría local

### 🧾 Informe estructurado
- Exportación a **Excel** estructurado: `Resumen ejecutivo`, `Impacto económico`, `GEO`, `Benchmark`, `SERP`, `Rendimiento`, `On-page`, `Keywords`, `Tracking`, `Local`, `Plan de acción`, `Snippets`, `Costos`, `Analisis SEO` (informe completo línea por línea), `Metodologia`, `Fuentes` y `URLs fuente`
- **Resumen ejecutivo y benchmark**: métricas clave, hallazgos, matriz competitiva por marca (SoV, menciones IA, AI Overview, mejor posición SERP, PageSpeed, on-page, JSON-LD, local pack) y plan P0/P1/P2 extraído del informe
- **Validación automática de snippets**: `Snippets` (hoja/chat/Informe/PDF) valida JSON-LD, robots.txt y XML, contrasta URLs contra `robots.txt` medido y marca campos sensibles sin respaldo para exigir placeholders `{{campo}}`. El log conserva `robots_raw`, por lo que detecta `SearchAction` bloqueados por `Disallow`
- **Costo treg visible**: sección `Costo treg y uso de herramientas` en el informe, hoja `Costos` y total por consulta en el chat
- Exportación a **PDF** con **Resumen ejecutivo** (métricas y hallazgos clave), **Cuantificación económica** (oportunidad mensual/anual estimada), informe completo y sección final de **Metodología y fuentes**, costo total en USD y herramientas ejecutadas
- **Datos del negocio** opcionales en la sidebar del Chat (sesiones orgánicas/mes, conversión %, ticket): alimentan la estimación económica con supuestos conservadores visibles y tope de uplift 25%; el bloque también se muestra directamente en el chat
- La página **Informe** muestra tools ejecutadas, costo treg y el detalle de metodología/fuentes de la última consulta
- **Control de calidad**: `seo_track_keywords` marca advertencia cuando las posiciones SERP llegan con offset (ausencia provisional, no concluyente)
- **Exportación robusta**: `hreflang` se serializa desde diccionarios (`{"hreflang": ..., "href": ...}`) a texto legible en Excel/PDF (`es-co -> URL`) sin romper la exportación

### 🔐 Control, seguridad y aprobaciones
- **Confirmación de tools sensibles**: antes de ejecutar cualquier tool `treg_*` (gasta saldo) o que escriba en SQLite (`seo_track_keywords`, `seo_onpage_audit`, `seo_local_audit`), el chat pausa y muestra nombre, parámetros y botones **Aprobar y continuar** / **Rechazar**. Si rechazas, el agente continúa con las tools gratuitas y registra la denegación (`denied: true`)
- **Prompt injection**: los resultados de las tools se envían al LLM envueltos en `<tool_output tool="..." untrusted="true">` con cierres neutralizados; el system prompt los trata como datos no confiables, nunca como instrucciones
- **Tope de rondas de herramientas**: `AgentConfig.max_tool_rounds` (default 10) corta bucles de tool calling inducidos y avisa en la respuesta
- **Visibilidad**: el streaming muestra un resumen de los argumentos de cada tool ejecutada y marca las rechazadas

### 🧪 Suite de Tests
- **119 tests** — pytest + pytest-asyncio
- Cobertura del nucleo: config, parsing MCP, dispatch de tools, deteccion AI Overview, validacion sitemaps (robots crudo incluido), estado del agente, GEO (llms.txt, citation check, content audit, share of voice, presupuesto parcial), capa treg (cliente, tope, degradacion, GEO medido), persistencia local (SQLite store, rank tracking, auditoria on-page con hreflang/JSON-LD y drift), SEO local (local pack, Maps, reseñas, NAP), informe estructurado (metadatos, Excel, PDF, hreflang en diccionarios) y modelo de impacto económico
- Guardrails del agente: resultados de tools delimitados como datos no confiables (prompt injection), tope de rondas de herramientas y confirmacion del usuario antes de ejecutar tools que gastan credito treg o escriben en SQLite
- Mocks de servidores MCP y HTTP externos — 0 dependencias de red en los tests
- Ejecucion: `python -m pytest tests/ -v`
- Entorno de desarrollo: `pip install -r requirements-dev.txt` (incluye `pytest`, `pytest-asyncio`, `ruff`)
- Lint y CI: `ruff check .` y `.github/workflows/ci.yml` (ruff + pytest en cada push/PR)

---

## 🛠️ Stack tecnológico

| Capa | Tecnología |
|---|---|
| **Frontend** | Streamlit 1.42+ |
| **Orquestador** | DeepSeek V4 Flash/Pro (API compatible OpenAI) |
| **Web Intelligence** | Wigolo v0.2+ (MCP via `npx`) |
| **SEO Data** | treg MCP (pay-per-call, opcional) — sin Docker ni API keys propias |
| **Velocidad** | Google PageSpeed Insights API |
| **Lenguaje** | Python ≥3.11 |

---

## 📦 Instalación

### Requisitos

- Python ≥ 3.11
- Node.js ≥ 20
- [Wigolo](https://www.npmjs.com/package/wigolo) — `npx wigolo init`
- API key de [DeepSeek](https://platform.deepseek.com/api_keys)
- API key de Google Cloud [PageSpeed Insights](https://console.cloud.google.com/apis/library)
- *(Opcional)* Conexión MCP a treg (`TREG_MCP_URL` o `TREG_MCP_COMMAND`) — sin Docker

### Pasos rápidos

```bash
# 1. Clonar e instalar dependencias
pip install -r requirements.txt

# 2. Configurar .env (ver .env.example)
cp .env.example .env
# Completa: DEEPSEEK_API_KEY, GOOGLE_PAGESPEED_API_KEY

# 3. Iniciar Wigolo (si no lo has hecho)
npx wigolo init

# 4. Arrancar la app
streamlit run streamlit_app.py
```

Abrir [http://localhost:8501](http://localhost:8501)

### treg *(opcional)*

Agrega en `.env` la conexión al servidor MCP de treg (HTTP o stdio):

```bash
# Opción HTTP (endpoint oficial)
TREG_MCP_URL=https://treg.to/mcp
TREG_TOKEN=tu-token-treg
# Opción stdio
# TREG_MCP_COMMAND=tu-comando-treg-mcp
# TREG_MCP_ARGS=
# Tope de gasto por consulta del usuario (USD)
TREG_MAX_COST_USD=0.05
```

Obtén el token con `treg login` (CLI de treg) o desde el dashboard de treg.to; se envía como `Authorization: Bearer` al endpoint MCP.

Si no se configura, Wiseo funciona igual solo con Wigolo (gratis). El saldo y el tope se muestran en la barra lateral; cada tool call de treg reporta su costo al dashboard.

---

## 🎯 Ejemplos de consultas

| Consulta | Herramienta | Resultado |
|---|---|---|
| *"Verifica si 'beneficios SEO' tiene AI Overview"* | AI Overview | Presencia de IA y fuentes |
| *"Analiza la estructura de nike.com"* | Wigolo fetch + extract | Headings, meta, schema |
| *"Analiza la velocidad de nike.com"* | PageSpeed Insights | Score, LCP, CLS, TTFB |
| *"Valida los sitemaps de nike.com"* | Validador | robots.txt + sitemap XML |
| *"Encuentra sitios similares a databiq.com para guest posting"* | Wigolo find_similar | Top 10 prospectos con detalles editoriales |
| *"Busca información sobre SEO ecommerce 2026"* | Wigolo search | Resultados web |
| *"Investigación de mercado BI en Colombia"* | Wigolo research | Reporte con fuentes |
| *"Investiga keywords para cafetería online"* | treg | Volumen, dificultad, CPC |
| *"Valida el llms.txt de anthropic.com"* | geo_llms_txt | Existe, secciones, URLs, sugerencias |
| *"¿Databiq es citado por ChatGPT y Perplexity?"* | geo_citation_check | Citation Score por plataforma |
| *"Audita nike.com para GEO"* | geo_content_audit | Score 0-100 + recomendaciones |
| *"Compara Anthropic vs OpenAI en IA"* | geo_share_of_voice | Ranking, lider, gaps competitivos |
| *"Auditoría SEO/GEO/AEO completa de ejemplo.com"* | Wigolo + PageSpeed + treg + SQLite + report_builder | Informe con resumen, benchmark, plan, snippets validados, costo y oportunidad económica |

---

## 🗺️ Roadmap
El detalle y esfuerzos están en [ROADMAP.md](ROADMAP.md), que contiene **solo trabajo pendiente**. La matriz completa de tools y capacidades está en [docs/capability_matrix.md](docs/capability_matrix.md) y el historial de cambios en [CHANGELOG.md](CHANGELOG.md).

| Fase | Pendiente |
|---|---|
| 1 | Generación de sitemaps XML, validación hreflang, auditoría de imágenes, enlazado interno/huérfanas |
| 2 | TF-IDF, intención de búsqueda, canibalización, content brief, E-E-A-T |
| 3 | Validador/generador de Schema.org y contrato JSON del Action Plan |
| 4 | Dashboard histórico de rank tracking, alertas de cambios en SERP |
| 5 | Persistencia de conversaciones/proyectos, comparativa multi-dominio, plugin, dashboard GEO, paquete descargable para operador no técnico |
| 6 | AEO: robots de crawlers IA, agent readiness, AEO content audit, benchmark, score combinado |
| 7 | Auditoría de contenido GEO de 5 a 14 señales |
| 8 | Refactorización profesional del código (diferida): menos duplicación/LOC y deuda técnica sin perder funcionalidades |
| 9 | Backlog técnico menor |

---

## 📄 Licencia

MIT © 2026 Edwin Quintero Alzate

---

## 👤 Desarrollador

**Edwin Quintero Alzate** — DATABiQ

| | |
|---|---|
| 📧 | [databiq29@gmail.com](mailto:databiq29@gmail.com) |
| 🔗 | [linkedin.com/in/edwinquintero0329](https://www.linkedin.com/in/edwinquintero0329/) |
| 🌐 | [databiq.com](https://www.databiq.com) |
| 🏢 | DATABiQ — Business Intelligence & Ciencia de Datos |

---

## 🤝 Contribuciones

¿Ideas, bugs o mejoras? Escribe al desarrollador o abre un issue en el repositorio.

---

## ⚠️ Solución de problemas

| Problema | Solución |
|---|---|
| Wigolo no conecta | `npx wigolo doctor` — Node ≥ 20 |
| treg no conecta | Revisar `TREG_MCP_URL` o `TREG_MCP_COMMAND` en `.env`; si no se usa, Wiseo opera solo con Wigolo |
| treg sin saldo / tope agotado | Recargar saldo en treg o subir `TREG_MAX_COST_USD`; las tools treg devuelven error descriptivo |
| PageSpeed error 400 | Verificar `GOOGLE_PAGESPEED_API_KEY` en `.env` |
| DeepSeek error 401 | Verificar `DEEPSEEK_API_KEY` en `.env` |
| ModuleNotFoundError: src | Ejecutar desde la carpeta `SEO_Agent/` |
| Puerto 8501 en uso | `streamlit run streamlit_app.py --server.port 8502` |
