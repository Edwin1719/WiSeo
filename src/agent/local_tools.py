"""Tools locales: persistencia SQLite para rank tracking/drift y auditoria on-page.

No modifican Wigolo, PageSpeed ni GEO: solo añaden monitoreo en el tiempo.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse, urlsplit, urlunsplit

import httpx

from src.agent.treg_tools import TregToolset, _name_match, _norm
from src.utils.store import Store


# ============================================================
# Tool Registry — schemas expuestos al LLM
# ============================================================

LOCAL_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "seo_track_keywords",
            "description": (
                "Registra keywords en SQLite y consulta con treg la posicion actual de un "
                "dominio en el SERP de cada una (costo aprox. $0.0005-$0.015 por keyword). "
                "Guarda un snapshot con fecha para monitoreo. Usa seo_rank_history para ver "
                "la evolucion. Maximo 10 keywords por llamada."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "domain": {
                        "type": "string",
                        "description": "Dominio a monitorear (ej. 'databiq.com').",
                    },
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Keywords a rastrear (max. 10).",
                    },
                    "project": {
                        "type": "string",
                        "description": "Nombre de proyecto para agrupar (default: 'default').",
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
                "required": ["domain", "keywords"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "seo_rank_history",
            "description": (
                "Devuelve el historial de posiciones guardadas en SQLite y el delta "
                "(primera vs ultima posicion; positivo = mejoro) para las keywords "
                "rastreadas de un proyecto. Gratis: no consume APIs."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "project": {
                        "type": "string",
                        "description": "Proyecto a consultar (default: 'default').",
                    },
                    "days": {
                        "type": "integer",
                        "description": "Dias hacia atras a incluir (1-365). Default: 30.",
                    },
                    "keyword": {
                        "type": "string",
                        "description": "Filtrar por una keyword especifica (opcional).",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "seo_onpage_audit",
            "description": (
                "Auditoria on-page real de una URL: score 0-100 y 52 checks via DataForSEO "
                "(treg, ~$0.00015), mas hreflang y JSON-LD extraidos del HTML. Guarda un "
                "snapshot en SQLite y compara contra la auditoria previa (drift)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "URL completa a auditar (ej. 'https://databiq.com').",
                    },
                    "project": {
                        "type": "string",
                        "description": "Proyecto para el snapshot/drift (default: 'default').",
                    },
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "seo_local_audit",
            "description": (
                "Auditoria SEO local completa: posicion en local pack (Google), ficha de "
                "Google Maps (direccion, telefono, rating, total resenas), ultimas 5 "
                "resenas y consistencia NAP (nombre, telefono, direccion) contra la web. "
                "Costo treg aprox. $0.003. Para Colombia usa country='co', language='es'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "business": {
                        "type": "string",
                        "description": "Nombre del negocio (ej. 'DATABiQ').",
                    },
                    "keyword": {
                        "type": "string",
                        "description": "Termino local a rankear (ej. 'agencia BI en Bogota'). Si falta, se usa business + location.",
                    },
                    "location": {
                        "type": "string",
                        "description": "Ciudad/zona (ej. 'Bogota'). Opcional.",
                    },
                    "website": {
                        "type": "string",
                        "description": "URL del sitio a verificar en NAP. Opcional (si falta se usa la de Maps).",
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
                "required": ["business"],
            },
        },
    },
]


# ============================================================
# Parsing de extras del HTML (hreflang + JSON-LD)
# ============================================================

def _collect_jsonld_types(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        if "@type" in obj:
            value = obj["@type"]
            if isinstance(value, str):
                out.add(value)
            elif isinstance(value, list):
                out.update(str(v) for v in value)
        for value in obj.values():
            _collect_jsonld_types(value, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_jsonld_types(item, out)


def _parse_head_extras(html: str) -> dict[str, Any]:
    """Extrae hreflang y tipos JSON-LD de un HTML (gratis, sin APIs)."""
    hreflang: list[dict[str, str]] = []
    for tag in re.findall(r"<link\b[^>]*>", html, flags=re.I):
        if not re.search(r'rel\s*=\s*["\']?alternate', tag, flags=re.I):
            continue
        lang = re.search(r'hreflang\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        href = re.search(r'href\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        if lang and href and len(hreflang) < 25:
            hreflang.append({"hreflang": lang.group(1), "href": href.group(1)})

    types: set[str] = set()
    invalid = 0
    pattern = (
        r'<script\b[^>]*type\s*=\s*["\']application/ld\+json["\'][^>]*>'
        r"(.*?)</script>"
    )
    for block in re.findall(pattern, html, flags=re.I | re.S):
        try:
            _collect_jsonld_types(json.loads(block.strip()), types)
        except Exception:
            invalid += 1

    return {
        "hreflang": hreflang,
        "jsonld_types": sorted(types),
        "jsonld_invalid": invalid,
    }


async def _fetch_html(url: str) -> tuple[str | None, str | None]:
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url)
            return resp.text[:500_000], None
    except Exception as exc:
        return None, str(exc)


async def _fetch_head_extras(url: str) -> dict[str, Any]:
    html, error = await _fetch_html(url)
    if html is None:
        return {
            "hreflang": [],
            "jsonld_types": [],
            "jsonld_invalid": 0,
            "html_error": error,
        }
    return _parse_head_extras(html)


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text or "")


def _nap_check(
    business: str,
    phone: str | None,
    address: str | None,
    html: str,
) -> dict[str, Any]:
    """Compara nombre, telefono y direccion del negocio contra el HTML del sitio."""
    html_norm = _norm(html)
    html_digits = _digits(html)
    name_on_site = bool(business) and _norm(business) in html_norm

    phone_digits = _digits(phone or "")
    phone_on_site: bool | None = None
    if len(phone_digits) >= 7:
        tail = phone_digits[-9:] if len(phone_digits) >= 9 else phone_digits[-7:]
        phone_on_site = tail in html_digits

    address_on_site: bool | None = None
    if address:
        generic = {
            "calle",
            "carrera",
            "avenida",
            "av",
            "ofic",
            "oficina",
            "local",
            "piso",
            "de",
            "del",
            "la",
            "el",
            "y",
            "no",
        }
        tokens = [
            t
            for t in re.findall(r"[a-z0-9]+", _norm(address))
            if len(t) >= 2 and t not in generic
        ]
        if tokens:
            found = sum(1 for t in tokens if t in html_norm)
            address_on_site = found / len(tokens) >= 0.5

    evaluated = [
        v for v in (name_on_site, phone_on_site, address_on_site) if v is not None
    ]
    score = (
        round(sum(1 for v in evaluated if v) / len(evaluated) * 100)
        if evaluated
        else None
    )
    return {
        "name_on_site": name_on_site,
        "phone_on_site": phone_on_site,
        "address_on_site": address_on_site,
        "score": score,
    }


# ============================================================
# LocalToolset — handlers
# ============================================================

class LocalToolset:
    """Handlers locales con Store perezoso (no crea DB hasta usarse)."""

    def __init__(self, treg: TregToolset, store: Store | None = None) -> None:
        self._treg = treg
        self._store = store

    def _get_store(self) -> Store:
        if self._store is None:
            self._store = Store()
        return self._store

    @staticmethod
    def _normalize_domain(domain: str) -> str:
        value = (domain or "").strip().lower()
        if not value:
            return ""
        if "://" in value:
            value = urlparse(value).netloc
        value = value.split("/")[0]
        return value[4:] if value.startswith("www.") else value

    @staticmethod
    def _normalize_url(url: str) -> str:
        value = (url or "").strip()
        if not re.match(r"^https?://", value, re.I):
            value = "https://" + value
        parts = urlsplit(value)
        path = parts.path or "/"
        return urlunsplit(
            (parts.scheme.lower(), parts.netloc.lower(), path, parts.query, "")
        )

    async def track_keywords(
        self,
        domain: str,
        keywords: list[str],
        project: str = "default",
        country: str = "us",
        language: str = "en",
    ) -> dict[str, Any]:
        project = project or "default"
        target = self._normalize_domain(domain)
        clean: list[str] = []
        for kw in keywords or []:
            if isinstance(kw, str) and kw.strip() and kw.strip() not in clean:
                clean.append(kw.strip())
        clean = clean[:10]
        if not target or not clean:
            return {"error": "Debes indicar domain y al menos una keyword."}

        store = self._get_store()
        store.track_keywords(project, clean)
        checked_at = datetime.now(timezone.utc).isoformat()
        snapshots: dict[str, Any] = {}
        warnings: list[str] = []

        for kw in clean:
            out = await self._treg.serp(
                kw, country=country, language=language, limit=10
            )
            if isinstance(out, dict) and "error" in out:
                snapshots[kw] = {
                    "position": None,
                    "url": None,
                    "error": out["error"],
                }
                continue

            results = []
            if isinstance(out, dict):
                output = out.get("output")
                if isinstance(output, dict):
                    results = output.get("results") or []
                if not results:
                    results = out.get("results") or []

            raw_positions: list[int] = []
            for item in results:
                if not isinstance(item, dict):
                    continue
                raw_pos = item.get("position")
                if raw_pos is None:
                    raw_pos = item.get("position_absolute")
                try:
                    if raw_pos is not None:
                        raw_positions.append(int(raw_pos))
                except (TypeError, ValueError):
                    pass
            offset = min(raw_positions) if raw_positions else None

            position: int | None = None
            url: str | None = None
            for item in results:
                if not isinstance(item, dict):
                    continue
                item_domain = item.get("domain") or urlparse(
                    item.get("url") or ""
                ).netloc
                if self._normalize_domain(item_domain) != target:
                    continue
                raw_pos = item.get("position")
                if raw_pos is None:
                    raw_pos = item.get("position_absolute")
                try:
                    position = int(raw_pos) if raw_pos is not None else None
                except (TypeError, ValueError):
                    position = None
                url = item.get("url")
                break

            snapshot: dict[str, Any] = {"position": position, "url": url}
            if offset is not None and offset > 1:
                warning = (
                    f"'{kw}': el SERP devolvio posiciones desde #{offset} "
                    "(posible offset del proveedor); la ausencia de posicion "
                    "no es concluyente hasta re-medir."
                )
                warnings.append(warning)
                snapshot["warning"] = warning
                snapshot["provisional"] = position is None
            store.save_rank_snapshot(
                project, kw, target, position, url, checked_at=checked_at
            )
            snapshots[kw] = snapshot

        result: dict[str, Any] = {
            "project": project,
            "domain": target,
            "checked_at": checked_at,
            "snapshots": snapshots,
        }
        if warnings:
            result["warnings"] = warnings
        return result

    async def rank_history(
        self, project: str = "default", days: int = 30, keyword: str | None = None
    ) -> dict[str, Any]:
        project = project or "default"
        try:
            days = max(1, min(int(days), 365))
        except (TypeError, ValueError):
            days = 30
        history = self._get_store().rank_history(
            project, days=days, keyword=keyword
        )
        summary: dict[str, Any] = {}
        for kw, rows in history.items():
            positions = [r["position"] for r in rows if r["position"] is not None]
            first = positions[0] if positions else None
            last = positions[-1] if positions else None
            summary[kw] = {
                "first": first,
                "latest": last,
                "delta": (first - last) if first is not None and last is not None else None,
                "samples": len(rows),
            }
        return {
            "project": project,
            "days": days,
            "keywords": history,
            "summary": summary,
        }

    async def onpage_audit(
        self, url: str, project: str = "default"
    ) -> dict[str, Any]:
        if not (url or "").strip():
            return {"error": "Debes indicar una URL."}
        target = self._normalize_url(url)
        project = project or "default"

        audit = await self._treg.onpage_audit(target)
        if isinstance(audit, dict) and "error" in audit:
            parts = urlsplit(target)
            if (
                "domain not found" in str(audit.get("error", "")).lower()
                and parts.netloc
                and not parts.netloc.startswith("www.")
            ):
                retry_url = urlunsplit(
                    (
                        parts.scheme,
                        "www." + parts.netloc,
                        parts.path,
                        parts.query,
                        "",
                    )
                )
                retry = await self._treg.onpage_audit(retry_url)
                if isinstance(retry, dict) and "error" not in retry:
                    audit = retry
        if isinstance(audit, dict) and "error" in audit:
            return {"url": target, "error": audit["error"]}
        if not isinstance(audit, dict):
            return {"url": target, "error": "sin resultado de auditoria"}

        audit = dict(audit)
        audit.update(await _fetch_head_extras(audit.get("url") or target))

        store = self._get_store()
        previous = store.latest_audit(project, target)
        checked_at = datetime.now(timezone.utc).isoformat()
        store.save_audit_snapshot(project, target, audit, checked_at=checked_at)

        drift: dict[str, Any] = {}
        previous_checked_at = None
        if previous:
            previous_checked_at = previous["checked_at"]
            before_payload = previous["payload"]
            if not isinstance(before_payload, dict):
                before_payload = {}
            for key in (
                "onpage_score",
                "status_code",
                "title",
                "description",
                "canonical",
                "h1_count",
                "h2_count",
                "word_count",
                "checks_failed",
            ):
                before = before_payload.get(key)
                after = audit.get(key)
                if before != after:
                    drift[key] = {"before": before, "after": after}

        return {
            "project": project,
            "checked_at": checked_at,
            "stored": True,
            "previous_checked_at": previous_checked_at,
            "drift": drift,
            **audit,
        }

    async def local_audit(
        self,
        business: str,
        keyword: str | None = None,
        location: str = "",
        website: str = "",
        country: str = "us",
        language: str = "en",
    ) -> dict[str, Any]:
        business = (business or "").strip()
        if not business:
            return {"error": "Debes indicar business."}
        keyword = (keyword or "").strip() or f"{business} {location}".strip()
        search_query = f"{business} {location}".strip()

        local = await self._treg.local_pack(keyword, country, language)
        place_resp = await self._treg.maps_place(
            search_query, expected_name=business, country=country, language=language
        )
        place = place_resp.get("place") if isinstance(place_resp, dict) else None

        reviews: dict[str, Any] = {}
        if place and place.get("place_id"):
            reviews = await self._treg.maps_reviews(
                place["place_id"], limit=5, sort="newest"
            )

        local_position = None
        local_entry = None
        if isinstance(local, dict) and isinstance(local.get("results"), list):
            for row in local["results"]:
                if _name_match(business, row.get("name") or ""):
                    local_position = row.get("position")
                    local_entry = row
                    break

        site = (website or "").strip() or (place or {}).get("website") or ""
        nap: dict[str, Any] | None = None
        if site:
            html, error = await _fetch_html(site)
            if html is None:
                nap = {"website": site, "error": error}
            else:
                address_info = (place or {}).get("address_info") or {}
                nap = {"website": site}
                nap.update(
                    _nap_check(
                        business,
                        (place or {}).get("phone"),
                        (place or {}).get("address"),
                        html,
                    )
                )
                # city check as extra signal only if address_info has city
                city = address_info.get("city") if isinstance(address_info, dict) else None
                if city:
                    nap["city_on_site"] = _norm(city) in _norm(html)

        sources: list[str] = []
        if site:
            sources.append(site)
        place_id = (place or {}).get("place_id")
        if place_id:
            sources.append(
                f"https://www.google.com/maps/place/?q=place_id:{place_id}"
            )

        return {
            "business": business,
            "keyword": keyword,
            "location": location,
            "method": "measured",
            "local_pack": local,
            "local_pack_position": local_position,
            "local_pack_entry": local_entry,
            "maps_place": place,
            "maps_candidates": (
                place_resp.get("candidates", []) if isinstance(place_resp, dict) else []
            ),
            "reviews": reviews,
            "nap": nap,
            "sources": sources,
        }
