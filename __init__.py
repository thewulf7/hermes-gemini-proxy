"""Gemini through a proxy or gateway that mirrors the native Gemini REST API.

Works with anything that serves ``{base}/v1beta/models/{model}:generateContent``: LiteLLM's
``/gemini`` pass-through, Cloudflare AI Gateway, Portkey, Kong/Envoy routes, or your own reverse proxy.

Hermes only routes ``generativelanguage.googleapis.com`` and Vertex hosts to its native Gemini client.
Pointed at a proxy root, it falls back to the OpenAI client, calls ``/chat/completions`` and gets a 404.
This profile owns its transport instead: ``create_client`` always returns the bundled ``google``
plugin's ``GeminiClient``, forced to ``generateContent`` (the Interactions API exists only on the AI
Studio host). Thinking config and token budgets delegate to the stock ``gemini`` profile.

Needs the bundled ``google`` model-provider plugin. No core edits.

Env:
    GEMINI_PROXY_BASE_URL   proxy root, e.g. http://localhost:4000/gemini (default)
    GEMINI_PROXY_API_KEY    key the proxy expects, sent as ``x-goog-api-key``
"""

from __future__ import annotations

import importlib
import logging
from typing import Any

import httpx

from providers import get_provider_profile, register_provider
from providers.base import ProviderProfile

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://localhost:4000/gemini"
_API_VERSION = "v1beta"


def _gemini_profile() -> Any:
    profile = get_provider_profile("gemini")
    if profile is None:
        raise RuntimeError("gemini-proxy needs the 'google' model-provider plugin (provider 'gemini')")
    return profile


def _google_module(name: str) -> Any:
    """A submodule of the google plugin, found through the loaded ``gemini`` profile's own package
    (user plugins get a hashed module name, so it cannot be imported by a fixed path)."""
    package = type(_gemini_profile()).__module__.rsplit(".", 1)[0]
    return importlib.import_module(f"{package}.{name}")


class GeminiProxyProfile(ProviderProfile):
    def build_extra_body(self, *, session_id: str | None = None, **context: Any) -> dict[str, Any]:
        return _gemini_profile().build_extra_body(session_id=session_id, **context)

    def create_client(self, **client_kwargs: Any) -> Any:
        allowed = {"api_key", "base_url", "default_headers", "timeout", "http_client"}
        kwargs = {k: v for k, v in client_kwargs.items() if k in allowed}
        kwargs["base_url"] = kwargs.get("base_url") or self.base_url
        if client_kwargs.get("auxiliary_chain"):
            return _google_module("native_adapter").GeminiNativeClient(**kwargs)
        return _google_module("client").GeminiClient(**kwargs)

    def implicit_max_output_tokens(self, *, model: str | None = None, base_url: str = "") -> int | None:
        return _gemini_profile().implicit_max_output_tokens(model=model, base_url=base_url)

    def fetch_models(self, *, api_key: str | None = None, base_url: str | None = None,
                     timeout: float = 8.0) -> list[str] | None:
        """Live model list from ``{base}/v1beta/models`` (native shape); None falls back to ``static_models``."""
        root = (base_url or self.base_url).rstrip("/")
        if root.rsplit("/", 1)[-1] != _API_VERSION:
            root = f"{root}/{_API_VERSION}"
        try:
            resp = httpx.get(f"{root}/models", headers={"x-goog-api-key": api_key or ""}, timeout=timeout)
            resp.raise_for_status()
            names = [str(m.get("name", "")).removeprefix("models/") for m in resp.json().get("models", [])]
        except (httpx.HTTPError, ValueError) as exc:
            logger.debug("gemini-proxy: model discovery failed: %s", exc)
            return None
        names = [n for n in names if n and "embedding" not in n]
        return names or None


gemini_proxy = GeminiProxyProfile(
    name="gemini-proxy", aliases=("gemini-gateway", "gemini-native-proxy"),
    api_mode="chat_completions", display_name="Gemini via proxy (native)",
    description="Native Gemini generateContent through a proxy or gateway",
    env_vars=("GEMINI_PROXY_API_KEY",), base_url=DEFAULT_BASE_URL, auth_type="api_key",
    supports_vision=True, forwards_max_tokens=True, strict_client=True,
    base_url_env_var="GEMINI_PROXY_BASE_URL",
    static_models=("gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"),
)

register_provider(gemini_proxy)
