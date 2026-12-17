"""Configuracion central del SEO Agent — lee de .env y expone settings tipados."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_env() -> None:
    """Carga .env desde la raiz del proyecto. No falla si no existe."""
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path)


_load_env()


@dataclass(frozen=True)
class LLMConfig:
    """Configuracion del LLM orquestador (DeepSeek)."""
    model: str = field(default_factory=lambda: os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash"))
    api_key: str = field(default_factory=lambda: os.getenv("DEEPSEEK_API_KEY", ""))
    base_url: str = "https://api.deepseek.com"
    temperature: float = 0.3
    max_tokens: int = field(
        default_factory=lambda: int(os.getenv("DEEPSEEK_MAX_TOKENS", "8192"))
    )


@dataclass(frozen=True)
class WigoloConfig:
    """Configuracion del MCP de Wigolo (local-first, sin API key)."""

    command: str = field(default_factory=lambda: os.getenv("WIGOLO_MCP_COMMAND", "npx"))
    args: list[str] = field(
        default_factory=lambda: (os.getenv("WIGOLO_MCP_ARGS") or "-y wigolo").split()
    )


@dataclass(frozen=True)
class TregConfig:
    """Configuracion del MCP de treg (datos SEO medidos, pay-per-call)."""

    mcp_url: str = field(default_factory=lambda: os.getenv("TREG_MCP_URL", ""))
    token: str = field(default_factory=lambda: os.getenv("TREG_TOKEN", ""))
    command: str = field(default_factory=lambda: os.getenv("TREG_MCP_COMMAND", ""))
    args: list[str] = field(
        default_factory=lambda: (os.getenv("TREG_MCP_ARGS") or "").split()
    )
    max_cost_usd: float = field(
        default_factory=lambda: float(os.getenv("TREG_MAX_COST_USD", "0.05"))
    )

    @property
    def enabled(self) -> bool:
        """True si hay conexion HTTP o comando stdio configurado."""
        return bool(self.mcp_url or self.command)


@dataclass(frozen=True)
class PageSpeedConfig:
    """Configuracion de Google PageSpeed Insights API."""

    api_key: str = field(
        default_factory=lambda: os.getenv("GOOGLE_PAGESPEED_API_KEY", "")
    )
    base_url: str = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"


@dataclass(frozen=True)
class StorageConfig:
    """Persistencia local SQLite (rank tracking, snapshots de auditoria)."""

    db_path: str = field(
        default_factory=lambda: os.getenv(
            "WISEO_DB_PATH", str(PROJECT_ROOT / "data" / "wiseo.db")
        )
    )


@dataclass(frozen=True)
class Config:
    """Configuracion completa del SEO Agent."""

    llm: LLMConfig = field(default_factory=LLMConfig)
    wigolo: WigoloConfig = field(default_factory=WigoloConfig)
    treg: TregConfig = field(default_factory=TregConfig)
    pagespeed: PageSpeedConfig = field(default_factory=PageSpeedConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    project_root: Path = PROJECT_ROOT


# Singleton inmutable — importar desde cualquier modulo
config = Config()
