"""Wikipedia lookup tool using the public REST API."""
import urllib.request
import urllib.parse
import urllib.error
import json

from .base import BaseTool, ToolResult

_SEARCH_URL = "https://en.wikipedia.org/w/api.php"
_SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/{title}"


class WikipediaTool(BaseTool):
    name = "wikipedia"
    description = (
        "Looks up a topic on Wikipedia and returns a concise summary. "
        "Input: a search query or article title, e.g. 'Python programming language'."
    )

    def __init__(self, timeout: int = 10):
        self.timeout = timeout

    def _search(self, query: str) -> str | None:
        """Return the best matching article title for a query."""
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": 1,
                "format": "json",
            }
        )
        url = f"{_SEARCH_URL}?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "audited-agent/1.0"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read())
        results = data.get("query", {}).get("search", [])
        if results:
            return results[0]["title"]
        return None

    def _summary(self, title: str) -> str:
        encoded = urllib.parse.quote(title.replace(" ", "_"))
        url = _SUMMARY_URL.format(title=encoded)
        req = urllib.request.Request(url, headers={"User-Agent": "audited-agent/1.0"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read())
        extract = data.get("extract", "")
        # Trim to ~500 chars
        if len(extract) > 600:
            extract = extract[:597] + "..."
        return extract

    def run(self, input: str) -> ToolResult:
        query = input.strip()
        try:
            title = self._search(query)
            if not title:
                return ToolResult(output="", error=f"No Wikipedia article found for: {query!r}")
            summary = self._summary(title)
            return ToolResult(output=f"**{title}**\n{summary}")
        except urllib.error.URLError as exc:
            return ToolResult(output="", error=f"Network error: {exc}")
        except Exception as exc:
            return ToolResult(output="", error=f"Wikipedia error: {exc}")
