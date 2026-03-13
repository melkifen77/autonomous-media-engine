"""Anthropic (Claude) text generation provider.

Wraps the Anthropic Messages API (async) using the official `anthropic`
Python SDK. Falls back gracefully if the SDK is not installed or the API key
is not configured.

Environment variable: ANTHROPIC_API_KEY
Config field:         settings.anthropic_api_key
"""

from __future__ import annotations

import logging

from app.providers.base import (
    BaseProvider,
    GenerationRequest,
    GenerationResult,
    ProviderNotConfiguredError,
    ProviderUnavailableError,
)

logger = logging.getLogger(__name__)


class AnthropicProvider(BaseProvider):
    """Async wrapper around Anthropic Claude Messages API."""

    DEFAULT_MODEL = "claude-3-5-haiku-20241022"

    def __init__(self, api_key: str, default_model: str = DEFAULT_MODEL) -> None:
        self._api_key = api_key
        self._default_model = default_model

    @property
    def name(self) -> str:
        return "anthropic"

    def is_available(self) -> bool:
        return bool(self._api_key)

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        if not self.is_available():
            raise ProviderNotConfiguredError(
                "Anthropic provider is not configured. Set ANTHROPIC_API_KEY in your environment."
            )

        try:
            import anthropic  # noqa: PLC0415
        except ImportError as exc:
            raise ProviderUnavailableError(
                "anthropic package is not installed. Run: pip install anthropic"
            ) from exc

        model = request.model_override or self._default_model
        client = anthropic.AsyncAnthropic(api_key=self._api_key)

        kwargs: dict = {
            "model": model,
            "max_tokens": request.max_tokens,
            "messages": [{"role": "user", "content": request.prompt}],
        }
        if request.system_prompt:
            kwargs["system"] = request.system_prompt

        try:
            response = await client.messages.create(**kwargs)
        except Exception as exc:
            logger.error("Anthropic generation failed: %s", exc)
            raise ProviderUnavailableError(f"Anthropic call failed: {exc}") from exc

        content_block = response.content[0] if response.content else None
        text = content_block.text if content_block and hasattr(content_block, "text") else ""

        return GenerationResult(
            content=text,
            provider=self.name,
            model=response.model,
            input_tokens=response.usage.input_tokens if response.usage else 0,
            output_tokens=response.usage.output_tokens if response.usage else 0,
        )
