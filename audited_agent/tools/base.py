"""Base class for all agent tools."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class ToolResult:
    output: str
    error: str | None = None

    @property
    def success(self) -> bool:
        return self.error is None


class BaseTool(ABC):
    name: str
    description: str

    @abstractmethod
    def run(self, input: str) -> ToolResult:
        """Execute the tool with the given input string."""
        ...

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r})"
