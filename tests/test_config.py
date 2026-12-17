"""Tests para src.utils.config — defaults y estructura."""

from __future__ import annotations

import os

from src.utils.config import (
    LLMConfig,
    PageSpeedConfig,
    TregConfig,
    WigoloConfig,
    config,
)


class TestConfigStructure:
    """El singleton Config expone todas las secciones esperadas."""

    def test_has_llm(self):
        assert hasattr(config, "llm")

    def test_has_wigolo(self):
        assert hasattr(config, "wigolo")

    def test_has_treg(self):
        assert hasattr(config, "treg")

    def test_has_pagespeed(self):
        assert hasattr(config, "pagespeed")

    def test_has_project_root(self):
        assert config.project_root is not None
        assert config.project_root.exists()


class TestLLMConfigDefaults:
    """Valores por defecto cuando no hay variables de entorno."""

    def test_default_model(self):
        original = os.environ.pop("DEEPSEEK_MODEL", None)
        try:
            cfg = LLMConfig()
            assert cfg.model == "deepseek-v4-flash"
        finally:
            if original is not None:
                os.environ["DEEPSEEK_MODEL"] = original

    def test_default_base_url(self):
        cfg = LLMConfig()
        assert cfg.base_url == "https://api.deepseek.com"

    def test_default_temperature(self):
        cfg = LLMConfig()
        assert cfg.temperature == 0.3

    def test_default_max_tokens(self):
        original = os.environ.pop("DEEPSEEK_MAX_TOKENS", None)
        try:
            cfg = LLMConfig()
            assert cfg.max_tokens == 8192
        finally:
            if original is not None:
                os.environ["DEEPSEEK_MAX_TOKENS"] = original

    def test_max_tokens_env_override(self):
        original = os.environ.get("DEEPSEEK_MAX_TOKENS")
        os.environ["DEEPSEEK_MAX_TOKENS"] = "12000"
        try:
            cfg = LLMConfig()
            assert cfg.max_tokens == 12000
        finally:
            if original is None:
                os.environ.pop("DEEPSEEK_MAX_TOKENS", None)
            else:
                os.environ["DEEPSEEK_MAX_TOKENS"] = original

    def test_default_api_key_empty(self):
        original = os.environ.pop("DEEPSEEK_API_KEY", None)
        try:
            cfg = LLMConfig()
            assert cfg.api_key == ""
        finally:
            if original is not None:
                os.environ["DEEPSEEK_API_KEY"] = original


class TestWigoloConfigDefaults:
    def test_default_command(self):
        cfg = WigoloConfig()
        assert cfg.command == "npx"

    def test_default_args(self):
        cfg = WigoloConfig()
        assert cfg.args == ["-y", "wigolo"]


class TestTregConfigDefaults:
    def test_default_mcp_url_empty(self):
        original = os.environ.pop("TREG_MCP_URL", None)
        try:
            cfg = TregConfig()
            assert cfg.mcp_url == ""
        finally:
            if original is not None:
                os.environ["TREG_MCP_URL"] = original

    def test_default_token_empty(self):
        original = os.environ.pop("TREG_TOKEN", None)
        try:
            cfg = TregConfig()
            assert cfg.token == ""
        finally:
            if original is not None:
                os.environ["TREG_TOKEN"] = original

    def test_default_max_cost(self):
        original = os.environ.pop("TREG_MAX_COST_USD", None)
        try:
            cfg = TregConfig()
            assert cfg.max_cost_usd == 0.05
        finally:
            if original is not None:
                os.environ["TREG_MAX_COST_USD"] = original

    def test_enabled_false_without_config(self):
        cfg = TregConfig(mcp_url="", command="")
        assert cfg.enabled is False

    def test_enabled_with_url(self):
        cfg = TregConfig(mcp_url="http://localhost:9999/mcp", command="")
        assert cfg.enabled is True


class TestPageSpeedConfigDefaults:
    def test_default_base_url(self):
        cfg = PageSpeedConfig()
        assert (
            cfg.base_url
            == "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
        )

    def test_default_api_key_empty(self):
        original = os.environ.pop("GOOGLE_PAGESPEED_API_KEY", None)
        try:
            cfg = PageSpeedConfig()
            assert cfg.api_key == ""
        finally:
            if original is not None:
                os.environ["GOOGLE_PAGESPEED_API_KEY"] = original
