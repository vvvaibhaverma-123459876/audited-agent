"""Tool registry for the audited agent."""
from .base import BaseTool, ToolResult
from .calculator import CalculatorTool
from .python_repl import PythonReplTool
from .wikipedia import WikipediaTool
from .search import DuckDuckGoSearchTool

__all__ = [
    "BaseTool",
    "ToolResult",
    "CalculatorTool",
    "PythonReplTool",
    "WikipediaTool",
    "DuckDuckGoSearchTool",
]

DEFAULT_TOOLS: list[BaseTool] = [
    CalculatorTool(),
    PythonReplTool(),
    WikipediaTool(),
    DuckDuckGoSearchTool(),
]
