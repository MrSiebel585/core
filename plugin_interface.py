from abc import ABC, abstractmethod

class OffensivePlugin(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique plugin identifier."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Short description of what the plugin does."""
        pass

    @abstractmethod
    def run(self, args) -> dict:
        """Execution logic for the plugin."""
        pass
