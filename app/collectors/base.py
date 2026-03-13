from abc import ABC, abstractmethod

from app.models.signal import SignalSource
from app.schemas.signals import RawSignalCreate


class AbstractCollector(ABC):
    source: SignalSource

    @abstractmethod
    async def collect(self) -> list[RawSignalCreate]:
        """Fetch signals from the external source and return structured records."""
        ...
