"""DuckDuckGo search tool using the public Instant Answer API."""
import urllib.request
import urllib.parse
import urllib.error
import json

from .base import BaseTool, ToolResult

_DDG_URL = "https://api.duckduckgo.com/"


class DuckDuckGoSearchTool(BaseTool):
    name = "search"
    description = (
        "Searches the web using DuckDuckGo and returns the top result summary. "
        "Input: a search query string, e.g. 'Python 3.12 release date'."
    )

    def __init__(self, timeout: int = 10):
        self.timeout = timeout

    def run(self, input: str) -> ToolResult:
        query = input.strip()
        params = urllib.parse.urlencode(
            {"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}
        )
        url = f"{_DDG_URL}?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "audited-agent/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read())
        except urllib.error.URLError as exc:
            return ToolResult(output="", error=f"Network error: {exc}")
        except Exception as exc:
            return ToolResult(output="", error=f"Search error: {exc}")

        abstract = data.get("AbstractText", "")
        abstract_source = data.get("AbstractSource", "")
        related = data.get("RelatedTopics", [])
        answer = data.get("Answer", "")

        parts: list[str] = []
        if answer:
            parts.append(f"Answer: {answer}")
        if abstract:
            source = f" (Source: {abstract_source})" if abstract_source else ""
            parts.append(f"Summary: {abstract}{source}")
        if not parts and related:
            # Fall back to first related topic
            for topic in related[:3]:
                if isinstance(topic, dict) and topic.get("Text"):
                    parts.append(topic["Text"])
                    break
        if not parts:
            parts.append(f"No direct answer found for: {query!r}. Try a more specific query.")

        return ToolResult(output="\n".join(parts))
