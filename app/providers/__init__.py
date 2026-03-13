"""Provider routing layer for the Autonomous Media Engine.

Import the ProviderRouter from this package:

    from app.providers import provider_router
    text_provider = provider_router.get_text_provider()
"""

from app.providers.router import ProviderRouter

provider_router = ProviderRouter()

__all__ = ["ProviderRouter", "provider_router"]
