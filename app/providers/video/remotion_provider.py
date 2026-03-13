"""Remotion / Creatomate video generation provider.

Sends a structured video payload to a Remotion render farm or Creatomate API
and returns the rendered video URL.

Remotion:    Set REMOTION_API_URL to your render server (e.g. http://localhost:3333)
Creatomate: Set CREATOMATE_API_KEY to your Creatomate API key

Which backend is used depends on which env var is set. If both are set,
Remotion takes precedence.

This provider is a stub until real video generation is wired up.
The `generate()` method will raise ProviderNotConfiguredError unless
at least one of the required env vars is set.
"""

from __future__ import annotations

import json
import logging

from app.providers.base import (
    BaseProvider,
    GenerationRequest,
    GenerationResult,
    ProviderNotConfiguredError,
    ProviderUnavailableError,
)

logger = logging.getLogger(__name__)


class RemotionProvider(BaseProvider):
    """Video generation via Remotion render server or Creatomate API."""

    def __init__(
        self,
        remotion_api_url: str = "",
        creatomate_api_key: str = "",
    ) -> None:
        self._remotion_url = remotion_api_url.rstrip("/")
        self._creatomate_key = creatomate_api_key

    @property
    def name(self) -> str:
        if self._remotion_url:
            return "remotion"
        if self._creatomate_key:
            return "creatomate"
        return "video"

    def is_available(self) -> bool:
        return bool(self._remotion_url or self._creatomate_key)

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        if not self.is_available():
            raise ProviderNotConfiguredError(
                "Video provider is not configured. "
                "Set REMOTION_API_URL (for Remotion) or CREATOMATE_API_KEY (for Creatomate)."
            )

        if self._remotion_url:
            return await self._render_remotion(request)
        return await self._render_creatomate(request)

    async def _render_remotion(self, request: GenerationRequest) -> GenerationResult:
        """Submit a render job to a Remotion render server."""
        try:
            import httpx  # noqa: PLC0415
        except ImportError as exc:
            raise ProviderUnavailableError("httpx not installed") from exc

        payload = {
            "composition": "ShortFormVideo",
            "inputProps": {
                "prompt": request.prompt,
                "duration": request.duration_seconds,
                "aspectRatio": request.aspect_ratio,
                **request.extra,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=120) as client:
                resp = await client.post(
                    f"{self._remotion_url}/api/lambda/render",
                    json=payload,
                    headers={"Content-Type": "application/json"},
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.error("Remotion render failed: %s", exc)
            raise ProviderUnavailableError(f"Remotion call failed: {exc}") from exc

        return GenerationResult(
            content=data.get("outputFile", json.dumps(data)),
            provider="remotion",
        )

    async def _render_creatomate(self, request: GenerationRequest) -> GenerationResult:
        """Submit a render job to Creatomate."""
        try:
            import httpx  # noqa: PLC0415
        except ImportError as exc:
            raise ProviderUnavailableError("httpx not installed") from exc

        payload = {
            "template_id": request.extra.get("template_id", ""),
            "modifications": {
                "Text": request.prompt,
                **{k: v for k, v in request.extra.items() if k != "template_id"},
            },
        }

        try:
            async with httpx.AsyncClient(timeout=120) as client:
                resp = await client.post(
                    "https://api.creatomate.com/v1/renders",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self._creatomate_key}",
                        "Content-Type": "application/json",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.error("Creatomate render failed: %s", exc)
            raise ProviderUnavailableError(f"Creatomate call failed: {exc}") from exc

        renders = data if isinstance(data, list) else [data]
        url = renders[0].get("url", "") if renders else ""
        return GenerationResult(
            content=url or json.dumps(renders),
            provider="creatomate",
        )
