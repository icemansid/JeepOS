from abc import ABC, abstractmethod

from src.obd.telemetry import VehicleTelemetry


class VehicleDataSource(ABC):
    """Common interface for vehicle telemetry sources."""

    @abstractmethod
    def connect(self) -> bool:
        """Initialize the data source."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Release data source resources."""
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """Return the current connection status."""
        pass

    @abstractmethod
    def read(self) -> VehicleTelemetry:
        """Return the latest vehicle telemetry."""
        pass
