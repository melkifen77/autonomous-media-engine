"""Abstract base provider interface.

All text, video, and image providers implement this contract so that
callers (agents, API endpoints, experiment engines) are decoupled from
any specific vendor.

Usage pattern:
    router = ProviderRouter()
    provider = router.get_text_provider()
    if provider.is_available():
        result = await provider.generate(prompt="...")
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class ProviderNotConfiguredError(Exception):
    """Raised when a provider is requested but its API key / URL is not set."""


class ProviderUnavailableError(Exception):
    """Raised when a provider call fails after retries."""


@dataclass
class GenerationRequest:
    """Standardised input for any generation call."""

    prompt: str
    system_prompt: str = ""
    max_tokens: int = 1024
    temperature: float = 0.7

    # Video / image specific
    aspect_ratio: str = "9:16"     # TikTok / Reels default
    duration_seconds: float = 30.0

    # Provider hints (ignored if provider doesn't support them)
    model_override: str = ""
    extra: dict = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.extra is None:
            self.extra = {}


@dataclass
class GenerationResult:
    """Standardised output from any generation call."""

    content: str          # text output, URL, or JSON spec
    provider: str         # which provider produced this
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    extra: dict = None    # type: ignore[assignment]

    def __post_init__(self):
        if self.extra is None:
            self.extra = {}


class BaseProvider(ABC):
    """Abstract base class that all providers must implement."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable provider name (e.g. 'openai', 'anthropic')."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the provider is configured and can accept requests."""

    @abstractmethod
    async def generate(self, request: GenerationRequest) -> GenerationResult:
        """Execute a generation request and return a standardised result.

        Raises:
            ProviderNotConfiguredError: if is_available() is False.
            ProviderUnavailableError:   if the provider call fails.
        """
