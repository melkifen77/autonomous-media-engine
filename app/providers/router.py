"""Provider Router.

Central registry that reads the application config and returns the
correct provider instance for each modality (text, video, image).

Usage:
    from app.providers import provider_router

    text_provider = provider_router.get_text_provider()
    if text_provider.is_available():
        result = await text_provider.generate(GenerationRequest(prompt="..."))

Provider selection is driven by:
    - settings.text_provider   → "openai" | "anthropic" | "none"
    - settings.video_provider  → "remotion" | "creatomate" | "none"
    - settings.image_provider  → "stability" | "none"

Fallback policy:
    If the configured provider is not available (missing key), the router
    returns a NullProvider that raises ProviderNotConfiguredError on generate().
    Callers should check is_available() before calling generate().
"""

from __future__ import annotations

import logging

from app.config import settings
from app.providers.base import (
    BaseProvider,
    GenerationRequest,
    GenerationResult,
    ProviderNotConfiguredError,
)

logger = logging.getLogger(__name__)


class NullProvider(BaseProvider):
    """Returned when no provider is configured. All calls fail gracefully."""

    def __init__(self, modality: str) -> None:
        self._modality = modality

    @property
    def name(self) -> str:
        return "none"

    def is_available(self) -> bool:
        return False

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        raise ProviderNotConfiguredError(
            f"No {self._modality} provider is configured. "
            f"Set {self._modality.upper()}_PROVIDER and the corresponding API key in your .env file."
        )


class ProviderRouter:
    """Reads settings and instantiates the correct provider for each modality."""

    def get_text_provider(self) -> BaseProvider:
        """Return the configured text generation provider."""
        provider_name = (settings.text_provider or "none").lower()

        if provider_name == "openai":
            from app.providers.text.openai_provider import OpenAIProvider  # noqa: PLC0415
            return OpenAIProvider(api_key=settings.openai_api_key)

        if provider_name == "anthropic":
            from app.providers.text.anthropic_provider import AnthropicProvider  # noqa: PLC0415
            return AnthropicProvider(api_key=settings.anthropic_api_key)

        # Auto-detect: try OpenAI first, then Anthropic
        if settings.openai_api_key:
            from app.providers.text.openai_provider import OpenAIProvider  # noqa: PLC0415
            logger.debug("Auto-selected OpenAI text provider")
            return OpenAIProvider(api_key=settings.openai_api_key)

        if settings.anthropic_api_key:
            from app.providers.text.anthropic_provider import AnthropicProvider  # noqa: PLC0415
            logger.debug("Auto-selected Anthropic text provider")
            return AnthropicProvider(api_key=settings.anthropic_api_key)

        return NullProvider("text")

    def get_video_provider(self) -> BaseProvider:
        """Return the configured video generation provider."""
        provider_name = (settings.video_provider or "none").lower()

        if provider_name in ("remotion", "creatomate") or (
            provider_name == "none"
            and (settings.remotion_api_url or settings.creatomate_api_key)
        ):
            from app.providers.video.remotion_provider import RemotionProvider  # noqa: PLC0415
            return RemotionProvider(
                remotion_api_url=settings.remotion_api_url,
                creatomate_api_key=settings.creatomate_api_key,
            )

        return NullProvider("video")

    def get_image_provider(self) -> BaseProvider:
        """Return the configured image generation provider.

        Currently only Stability AI is supported. More providers can be added
        by following the same pattern as text providers.
        """
        if settings.stability_api_key:
            # Stability AI provider would go here — return NullProvider until implemented
            logger.debug("Stability AI key detected but image provider not yet implemented")

        return NullProvider("image")

    def list_available(self) -> dict[str, str]:
        """Return a dict of modality → provider name for all available providers."""
        return {
            "text": self.get_text_provider().name,
            "video": self.get_video_provider().name,
            "image": self.get_image_provider().name,
        }
