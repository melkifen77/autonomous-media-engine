"""OpenAI text generation provider.

Wraps the OpenAI Chat Completions API (async) using the official `openai`
Python SDK. Falls back gracefully if the SDK is not installed or the API key
is not configured.

Environment variable: OPENAI_API_KEY
Config field:         settings.openai_api_key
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


class OpenAIProvider(BaseProvider):
    """Async wrapper around OpenAI Chat Completions."""

    DEFAULT_MODEL = "gpt-4o-mini"

    def __init__(self, api_key: str, default_model: str = DEFAULT_MODEL) -> None:
        self._api_key = api_key
        self._default_model = default_model

    @property
    def name(self) -> str:
        return "openai"

    def is_available(self) -> bool:
        return bool(self._api_key)

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        if not self.is_available():
            raise ProviderNotConfiguredError(
                "OpenAI provider is not configured. Set OPENAI_API_KEY in your environment."
            )

        try:
            from openai import AsyncOpenAI  # noqa: PLC0415
        except ImportError as exc:
            raise ProviderUnavailableError(
                "openai package is not installed. Run: pip install openai"
            ) from exc

        model = request.model_override or self._default_model
        client = AsyncOpenAI(api_key=self._api_key)

        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})

        try:
            response = await client.chat.completions.create(
                model=model,
                messages=messages,  # type: ignore[arg-type]
                max_tokens=request.max_tokens,
                temperature=request.temperature,
            )
        except Exception as exc:
            logger.error("OpenAI generation failed: %s", exc)
            raise ProviderUnavailableError(f"OpenAI call failed: {exc}") from exc

        choice = response.choices[0]
        return GenerationResult(
            content=choice.message.content or "",
            provider=self.name,
            model=response.model,
            input_tokens=response.usage.prompt_tokens if response.usage else 0,
            output_tokens=response.usage.completion_tokens if response.usage else 0,
        )
