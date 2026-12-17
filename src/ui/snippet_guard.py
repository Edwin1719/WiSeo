"""Validacion determinista de snippets propuestos en el informe.

Objetivo: ningun snippet (JSON-LD, JSON, robots.txt, XML) debe presentarse
como "listo para aplicar" con datos inventados. El modulo extrae los bloques
de codigo del informe, valida su sintaxis, contrasta URLs contra las reglas
de robots.txt medidas y marca los campos sensibles (telefono, direccion,
horarios, coordenadas, precios, logos, redes) que no aparecen respaldados
por resultados de herramientas.
"""

from __future__ import annotations

import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import urlparse

PLACEHOLDER_RE = re.compile(r"\{\{[^{}]+\}\}")
URL_RE = re.compile(r"https?://[^\s\"'<>\\]+")
SCRIPT_RE = re.compile(
    r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.I | re.S,
)
FENCE_RE = re.compile(r"```([a-zA-Z0-9_-]*)[ \t]*\n(.*?)```", re.S)

HIGH_RISK_KEYS = {
    "telephone",
    "streetaddress",
    "postalcode",
    "latitude",
    "longitude",
    "opens",
    "closes",
    "price",
    "pricevaliduntil",
    "merchantreturndays",
    "hasmap",
    "sameas",
    "logo",
    "image",
}
HIGH_RISK_PATH_PARTS = ("logo", "image", "sameas", "hasmap")
URL_VALUE_KEYS = {"url", "item", "contenturl", "embedurl", "thumbnailurl", "target"}


def _norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text.lower()).strip()


def _parse_args(raw: Any) -> dict[str, Any]:
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _host_from_value(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = value.strip()
    if not re.match(r"^https?://", candidate, re.I):
        candidate = "//" + candidate
    try:
        host = urlparse(candidate).hostname
    except Exception:
        return None
    return _norm(host).removeprefix("www.") or None


def _collect_context(tools_log: list[dict[str, Any]] | None) -> dict[str, Any]:
    hosts: set[str] = set()
    disallow: list[str] = []
    allow: list[str] = []
    has_robots = False
    corpus_parts: list[str] = []

    def _add_host(value: Any) -> None:
        host = _host_from_value(value)
        if host:
            hosts.add(host)

    for tc in tools_log or []:
        if not isinstance(tc, dict):
            continue
        args = _parse_args(tc.get("arguments"))
        result = tc.get("result")
        corpus_parts.append(str(tc.get("arguments") or ""))
        try:
            corpus_parts.append(json.dumps(result, ensure_ascii=False, default=str))
        except Exception:
            corpus_parts.append(str(result))
        for key in ("url", "website", "domain", "site", "base_url"):
            _add_host(args.get(key))
        if isinstance(result, dict):
            for key in ("url", "website", "domain", "final_url"):
                _add_host(result.get(key))
            if tc.get("name") == "seo_validate_sitemaps":
                robots = result.get("robots_txt")
                if isinstance(robots, dict):
                    if robots.get("status") == "ok":
                        has_robots = True
                    for key, value in robots.items():
                        key_low = str(key).lower()
                        if key_low == "disallow" and value and value != "/":
                            disallow.append(str(value))
                        elif key_low == "allow" and value:
                            allow.append(str(value))
                        elif key_low == "sitemap" and value:
                            _add_host(value)
                elif isinstance(robots, str):
                    has_robots = True
                    for line in robots.splitlines():
                        line = line.strip()
                        if ":" not in line:
                            continue
                        key, _, value = line.partition(":")
                        key_low = key.strip().lower()
                        if key_low == "disallow" and value.strip() and value.strip() != "/":
                            disallow.append(value.strip())
                        elif key_low == "allow" and value.strip():
                            allow.append(value.strip())
                for key in ("robots_raw", "robots_lines", "robots_rules"):
                    raw = result.get(key)
                    if isinstance(raw, str):
                        has_robots = True
                        for line in raw.splitlines():
                            line = line.strip()
                            if not line or line.startswith("#") or ":" not in line:
                                continue
                            k, _, v = line.partition(":")
                            if k.strip().lower() == "disallow" and v.strip() and v.strip() != "/":
                                disallow.append(v.strip())
                            elif k.strip().lower() == "allow" and v.strip():
                                allow.append(v.strip())
        for source in tc.get("sources") or []:
            _add_host(source)
            corpus_parts.append(str(source))

    return {
        "hosts": hosts,
        "disallow": disallow,
        "allow": allow,
        "has_robots": has_robots,
        "corpus": _norm(" ".join(corpus_parts)),
        "corpus_digits": re.sub(r"\D", "", " ".join(corpus_parts)),
    }


def _heading_before(text: str, pos: int) -> str:
    before = text[:pos]
    for line in reversed(before.splitlines()):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            return re.sub(r"^#+\s*", "", stripped)[:120]
        if re.match(r"^\*\*.*\*\*$", stripped):
            return stripped.strip("*")[:120]
        if re.match(r"^[A-Z]?\d+[\-\.]?[\s\.]", stripped) and len(stripped) < 120:
            return stripped[:120]
    return ""


def _kind_for(lang: str, content: str) -> str | None:
    lang = (lang or "").lower()
    stripped = content.lstrip()
    if lang in ("json", "jsonld", "json-ld"):
        return "JSON-LD" if '"@context"' in content and '"@type"' in content else "JSON"
    if lang in ("html", "htm") or stripped.lower().startswith("<script"):
        return "HTML/JSON-LD"
    if lang in ("robots", "robotstxt") or re.search(
        r"(?im)^\s*(user-agent|disallow|allow)\s*:", content
    ):
        return "robots.txt"
    if lang in ("xml", "sitemap") or stripped.startswith(("<urlset", "<?xml", "<url>")):
        return "XML"
    if stripped.startswith("{") or stripped.startswith("["):
        return "JSON"
    return None


def _mask_fences(text: str) -> str:
    chars = list(text)
    for match in FENCE_RE.finditer(text):
        for idx in range(match.start(), match.end()):
            if chars[idx] != "\n":
                chars[idx] = " "
    return "".join(chars)


def extract_snippets(report: str) -> list[dict[str, Any]]:
    snippets: list[dict[str, Any]] = []
    for match in FENCE_RE.finditer(report):
        lang = match.group(1) or ""
        content = match.group(2).rstrip()
        kind = _kind_for(lang, content)
        if not kind:
            continue
        snippets.append(
            {
                "seccion": _heading_before(report, match.start()),
                "tipo": kind,
                "contenido": content,
            }
        )

    masked = _mask_fences(report)
    for match in SCRIPT_RE.finditer(masked):
        snippets.append(
            {
                "seccion": _heading_before(report, match.start()),
                "tipo": "HTML/JSON-LD",
                "contenido": match.group(0).strip(),
            }
        )

    # Sitemaps XML sin cercar (bloques <url>...</url> o <urlset>...</urlset>).
    for match in re.finditer(
        r"(<urlset\b.*?</urlset>|<url>.*?</url>)", masked, re.I | re.S
    ):
        snippets.append(
            {
                "seccion": _heading_before(report, match.start()),
                "tipo": "XML",
                "contenido": match.group(0).strip(),
            }
        )

    # Bloques robots.txt sin cercar (lineas consecutivas de directivas).
    lines = masked.splitlines(keepends=True)
    offset = 0
    current: list[str] = []
    start = 0
    for line in lines:
        stripped = line.strip()
        is_directive = bool(
            re.match(
                r"^(user-agent|disallow|allow|sitemap|crawl-delay|content-signal)\s*:",
                stripped,
                re.I,
            )
        )
        if is_directive:
            if not current:
                start = offset
            current.append(line)
        elif stripped.startswith("#") and current:
            current.append(line)
        else:
            if len(current) >= 2 and any(
                re.match(r"(?i)^\s*user-agent\s*:", item) for item in current
            ):
                snippets.append(
                    {
                        "seccion": _heading_before(report, start),
                        "tipo": "robots.txt",
                        "contenido": "".join(current).strip(),
                    }
                )
            current = []
        offset += len(line)
    if len(current) >= 2 and any(
        re.match(r"(?i)^\s*user-agent\s*:", item) for item in current
    ):
        snippets.append(
            {
                "seccion": _heading_before(report, start),
                "tipo": "robots.txt",
                "contenido": "".join(current).strip(),
            }
        )
    return snippets


def _iter_leaves(obj: Any, path: tuple[str, ...] = ()):
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from _iter_leaves(value, path + (str(key),))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            yield from _iter_leaves(value, path + (str(index),))
    else:
        yield path, obj


def _robots_matches(path: str, pattern: str) -> bool:
    pattern = pattern.strip()
    if not pattern:
        return False
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = re.escape(body).replace(r"\*", ".*")
    if anchored:
        return re.match("^" + regex + "$", path) is not None
    return re.match("^" + regex, path) is not None


def _extract_urls(value: Any) -> list[str]:
    urls: list[str] = []
    for _path, leaf in _iter_leaves(value):
        if isinstance(leaf, str):
            for url in URL_RE.findall(leaf):
                clean = url.rstrip(".,;)]}")
                if clean not in urls:
                    urls.append(clean)
    return urls


def _url_is_measured(url: str, context: dict[str, Any]) -> bool:
    if _norm(url) in context["corpus"]:
        return True
    if _norm(url).rstrip("/") in context["corpus"]:
        return True
    parsed = urlparse(url)
    host = _norm(parsed.hostname or "").removeprefix("www.")
    if host in context["hosts"] and parsed.path in ("", "/") and not parsed.query:
        return True
    return False


def _validate_robots(content: str) -> list[str]:
    warnings: list[str] = []
    agents: list[str] = []
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("user-agent:"):
            agent = stripped.partition(":")[2].strip().lower()
            if agent in agents:
                warnings.append(
                    f"Grupo User-agent duplicado en el snippet: '{agent}'. "
                    "Combina las reglas en un solo grupo."
                )
            agents.append(agent)
        if stripped.lower().startswith("content-signal:"):
            warnings.append(
                "Content-Signal no es una directiva estandar de robots.txt; "
                "varios crawlers la ignoran. Verifica su alcance por grupo."
            )
    return warnings


def _validate_xml(content: str) -> tuple[bool, list[str]]:
    warnings: list[str] = []
    try:
        root = ET.fromstring(content)
    except Exception as exc:
        return False, [f"XML invalido: {exc}"]
    lastmods = [el.text or "" for el in root.iter() if el.tag.split("}")[-1] == "lastmod"]
    if lastmods and any(not value.strip() for value in lastmods):
        warnings.append("Sitemap con <lastmod> vacio: Google ignora la senal de frescura.")
    priorities = [el.text or "" for el in root.iter() if el.tag.split("}")[-1] == "priority"]
    if len(priorities) > 1 and len(set(priorities)) == 1:
        warnings.append("Sitemap con <priority> uniforme en todas las URLs: no aporta senal.")
    return True, warnings


def _validate_json_ld_values(
    obj: Any, context: dict[str, Any]
) -> tuple[list[str], list[str], list[str]]:
    warnings: list[str] = []
    placeholders: list[str] = []
    unmeasured_urls: list[str] = []
    corpus = context["corpus"]
    corpus_digits = context["corpus_digits"]
    hosts: set[str] = context["hosts"]

    for path, value in _iter_leaves(obj):
        if value is None or isinstance(value, bool):
            continue
        if not isinstance(value, str):
            value = str(value)
        path_low = ".".join(path).lower()
        key = path[-1].lower() if path else ""
        if PLACEHOLDER_RE.search(value):
            placeholders.append(".".join(path))
            continue
        if not value.strip():
            continue

        if key in HIGH_RISK_KEYS or any(part in path_low for part in HIGH_RISK_PATH_PARTS):
            measured = True
            if key == "telephone":
                digits = re.sub(r"\D", "", value)
                measured = bool(digits) and digits in corpus_digits
            else:
                # Cualquier hoja sensible o bajo logo/image/sameAs/hasMap debe
                # estar respaldada por un resultado medido.
                measured = _norm(value) in corpus
            if not measured:
                warnings.append(
                    f"Campo sensible sin respaldo medido: {'.'.join(path)} = "
                    f"'{value[:80]}'. Usa un placeholder {{{{...}}}} o verificalo."
                )

    urls = _extract_urls(obj)
    for url in urls:
        parsed = urlparse(url)
        host = _norm(parsed.hostname or "").removeprefix("www.")
        if not host:
            warnings.append(f"URL invalida en snippet: {url}")
            continue
        path_q = parsed.path or "/"
        if parsed.query:
            path_q += "?" + parsed.query
        if host in hosts and context["has_robots"]:
            for pattern in context["disallow"]:
                if _robots_matches(path_q, pattern):
                    warnings.append(
                        f"URL bloqueada por robots.txt: {url} coincide con Disallow: {pattern}"
                    )
                    break
        # URLs del sitio que no aparecen respaldadas por una medicion.
        if host in hosts and not _url_is_measured(url, context):
            if url not in unmeasured_urls:
                unmeasured_urls.append(url)

    if unmeasured_urls:
        warnings.append(
            "URLs del sitio sin respaldo en mediciones (verificar antes de publicar): "
            + ", ".join(unmeasured_urls[:5])
        )
    return warnings, placeholders, unmeasured_urls


def _validate_snippet(snippet: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    kind = snippet["tipo"]
    content = snippet["contenido"]
    warnings: list[str] = []
    placeholders: list[str] = []
    valid: bool | None = None
    urls: list[str] = []
    blocked: list[str] = []

    if kind in ("JSON", "JSON-LD"):
        try:
            obj = json.loads(content)
            valid = True
        except Exception as exc:
            valid = False
            warnings.append(f"JSON invalido: {exc}")
            obj = None
        if obj is not None:
            w, p, _ = _validate_json_ld_values(obj, context)
            warnings.extend(w)
            placeholders.extend(p)
            urls = _extract_urls(obj)
    elif kind == "HTML/JSON-LD":
        scripts = SCRIPT_RE.findall(content)
        if not scripts:
            # Puede ser un bloque HTML sin script; validar URLs generales.
            urls = _extract_urls(content)
            placeholders = PLACEHOLDER_RE.findall(content)
        else:
            valid = True
            for script in scripts:
                try:
                    obj = json.loads(script)
                except Exception as exc:
                    valid = False
                    warnings.append(f"JSON-LD invalido: {exc}")
                    continue
                w, p, _ = _validate_json_ld_values(obj, context)
                warnings.extend(w)
                placeholders.extend(p)
                urls.extend(_extract_urls(obj))
            urls = list(dict.fromkeys(urls))
    elif kind == "robots.txt":
        warnings.extend(_validate_robots(content))
        placeholders = PLACEHOLDER_RE.findall(content)
        urls = URL_RE.findall(content)
    elif kind == "XML":
        valid, w = _validate_xml(content)
        warnings.extend(w)
        placeholders = PLACEHOLDER_RE.findall(content)
        urls = URL_RE.findall(content)
    else:
        urls = URL_RE.findall(content)
        placeholders = PLACEHOLDER_RE.findall(content)

    # Detectar conflicto SearchAction contra Disallow (tambien en JSON-LD
    # generado por JS o dentro de HTML).
    for url in urls:
        parsed = urlparse(url)
        host = _norm(parsed.hostname or "").removeprefix("www.")
        path_q = (parsed.path or "/") + (("?" + parsed.query) if parsed.query else "")
        if host in context["hosts"] and context["has_robots"]:
            for pattern in context["disallow"]:
                if _robots_matches(path_q, pattern):
                    blocked.append(url)
                    msg = f"URL bloqueada por robots.txt: {url} (Disallow: {pattern})"
                    if msg not in warnings:
                        warnings.append(msg)
                    break

    placeholders = list(dict.fromkeys(placeholders))
    status = "invalid" if (valid is False or blocked) else ("review" if warnings else "ok")
    return {
        "Sección": snippet["seccion"],
        "Tipo": kind,
        "Estado": status,
        "Válido": valid,
        "URLs": "; ".join(dict.fromkeys(urls))[:800],
        "URLs bloqueadas": "; ".join(dict.fromkeys(blocked))[:400],
        "Placeholders": "; ".join(placeholders)[:500],
        "Advertencias": " | ".join(dict.fromkeys(warnings))[:1200],
        "Vista previa": content[:1200],
    }


def build_snippet_review(
    report: str, tools_log: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Valida los snippets del informe y devuelve una revision apta para UI/export."""
    context = _collect_context(tools_log)
    snippets = extract_snippets(report or "")
    reviewed = [_validate_snippet(snippet, context) for snippet in snippets]

    invalid = sum(1 for item in reviewed if item["Estado"] == "invalid")
    with_warnings = sum(1 for item in reviewed if item["Estado"] == "review")
    placeholders = sum(1 for item in reviewed if item["Placeholders"])
    blocked = sum(1 for item in reviewed if item["URLs bloqueadas"])
    no_robots = (
        bool(reviewed)
        and not context["has_robots"]
        and any(
            _host_from_value(host) in context["hosts"]
            for item in reviewed
            for host in (item["URLs"] or "").split("; ")
            if host.startswith("http")
        )
    )
    summary_warnings: list[str] = []
    if no_robots:
        summary_warnings.append(
            "No se midio robots.txt en esta consulta; la validacion de URLs "
            "contra Disallow es limitada."
        )
    if invalid:
        summary_warnings.append(f"{invalid} snippet(s) invalido(s) o con URLs bloqueadas.")
    if with_warnings:
        summary_warnings.append(f"{with_warnings} snippet(s) requieren revision antes de aplicar.")
    if placeholders:
        summary_warnings.append(
            f"{placeholders} snippet(s) contienen placeholders: completar con datos reales."
        )

    return {
        "snippets": reviewed,
        "summary": {
            "total": len(reviewed),
            "invalid": invalid,
            "review": with_warnings,
            "ok": len(reviewed) - invalid - with_warnings,
            "with_placeholders": placeholders,
            "with_blocked_urls": blocked,
            "robots_checked": context["has_robots"],
        },
        "warnings": summary_warnings,
    }
