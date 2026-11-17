"""Bounded live search with fetched excerpts and inspectable source provenance."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import os
import re
import socket
import time
from collections.abc import Callable
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from threading import RLock
from typing import Any, Self
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx

from prism.contracts.budget import RunBudget
from prism.contracts.evidence import EvidenceDirection, EvidenceItem, EvidenceSourceType
from prism.contracts.passage import ContentCache
from prism.tools.base import BaseTool

logger = logging.getLogger(__name__)


def _load_env_fallback() -> None:
    """Load environment variables from project root .env if present."""
    root = Path(__file__).resolve().parents[3]
    for candidate in (root / ".env", Path.cwd() / ".env"):
        if candidate.is_file():
            try:
                with open(candidate, encoding="utf-8") as f:
                    for line in f:
                        stripped = line.strip()
                        if not stripped or stripped.startswith("#") or "=" not in stripped:
                            continue
                        key, _, val = stripped.partition("=")
                        key = key.strip()
                        val = val.strip().strip("'\"")
                        if key and key not in os.environ:
                            os.environ[key] = val
                break
            except OSError:
                pass


class WebSearchError(RuntimeError):
    """Search was unavailable or the configured request budget was exhausted."""


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title: list[str] = []
        self.in_title = False
        self.ignored = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg", "template"}:
            self.ignored += 1
        if tag == "title":
            self.in_title = True
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "section"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg", "template"}:
            self.ignored = max(0, self.ignored - 1)
        if tag == "title":
            self.in_title = False
        if tag in {"p", "div", "li", "section"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title.append(data)
        elif not self.ignored:
            self.parts.append(data)

    @property
    def text(self) -> str:
        return "\n".join(
            text for line in "".join(self.parts).splitlines() if (text := " ".join(line.split()))
        )


class _SearchParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hits: list[tuple[str, str]] = []
        self.href: str | None = None
        self.title: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "a" and "result__a" in (attributes.get("class") or "").split():
            self.href = attributes.get("href")
            self.title = []

    def handle_data(self, data: str) -> None:
        if self.href:
            self.title.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.href:
            url = urljoin("https://html.duckduckgo.com", self.href)
            if urlsplit(url).hostname in {"duckduckgo.com", "html.duckduckgo.com"}:
                url = parse_qs(urlsplit(url).query).get("uddg", [url])[0]
            self.hits.append((url, " ".join(self.title).strip()))
            self.href = None


def _public_address(host: str, port: int) -> str:
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError("Source URL must resolve only to public internet addresses")
    return str(addresses[0][4][0])


class WebSearchTool(BaseTool):
    """Search DuckDuckGo HTML or Brave and read actual pages, never fabricate citations.

    Fetched pages are neutral source candidates. Fetch success does not establish
    factual accuracy, relevance to an assumption, or semantic claim support.
    Instances have a bounded lifetime and should be used as context managers.
    """

    id = "web_search"
    name = "Live Web Search"
    description = "Searches the live web and fetches source pages with URLs and excerpts."
    category = "retrieval"

    def __init__(
        self,
        backend: str = "duckduckgo",
        *,
        api_key: str | None = None,
        timeout: float = 10.0,
        max_queries: int = 6,
        max_pages: int = 12,
        max_bytes: int = 1_000_000,
        client: httpx.Client | None = None,
        resolver: Callable[[str, int], str] = _public_address,
        budget: RunBudget | None = None,
        content_cache: ContentCache | None = None,
    ) -> None:
        if backend not in {"duckduckgo", "brave", "serper"}:
            raise ValueError("Search backend must be duckduckgo, brave, or serper")
        if min(max_queries, max_pages, max_bytes) < 1 or timeout <= 0:
            raise ValueError("Search limits and timeout must be positive")
        self.backend = backend
        if api_key is None:
            _load_env_fallback()
        if backend == "brave":
            self._api_key = api_key or os.getenv("BRAVE_SEARCH_API_KEY") or ""
            if not self._api_key:
                raise ValueError("BRAVE_SEARCH_API_KEY is required for Brave search")
        elif backend == "serper":
            self._api_key = api_key or os.getenv("SERPER_API_KEY") or ""
            if not self._api_key:
                raise ValueError("SERPER_API_KEY is required for Serper search")
        else:
            self._api_key = (
                api_key or os.getenv("SERPER_API_KEY") or os.getenv("BRAVE_SEARCH_API_KEY") or ""
            )
        self._client = client or httpx.Client(timeout=timeout, trust_env=False)
        self._owns_client = client is None
        self._resolver = resolver
        self.timeout = timeout
        self.max_queries = max_queries
        self.max_pages = max_pages
        self.max_bytes = max_bytes
        self.budget = budget
        self.content_cache = content_cache or ContentCache()
        self._lock = RLock()
        self.call_history: list[dict[str, Any]] = []
        self.sources: dict[str, dict[str, Any]] = {}
        self.errors: list[dict[str, str]] = []
        self.evidence_pool: list[EvidenceItem] = []
        self._cache: dict[str, list[EvidenceItem]] = {}
        self._pages_attempted = 0

    def _read(
        self, url: str, *, source: bool = False, headers: dict[str, str] | None = None
    ) -> tuple[str, str, str]:
        for _ in range(5):
            target = httpx.URL(url).copy_with(fragment=None)
            request_headers = {"User-Agent": "PRISM/0.1 (product risk research)", **(headers or {})}
            extensions: dict[str, Any] = {}
            if source:
                if target.scheme not in {"http", "https"} or not target.host or target.userinfo:
                    raise ValueError(
                        "Only public HTTP(S) source URLs without credentials are allowed"
                    )
                port = target.port or (443 if target.scheme == "https" else 80)
                if port not in {80, 443}:
                    raise ValueError("Source URL uses a disallowed port")
                address = self._resolver(target.host, port)
                if not ipaddress.ip_address(address).is_global:
                    raise ValueError("Source address is not public")
                # Pin the checked address; preserve TLS hostname and HTTP virtual host.
                request_headers["Host"] = target.netloc.decode("ascii")
                extensions["sni_hostname"] = target.host
                request_url = target.copy_with(host=address)
            else:
                request_url = target
            with self._client.stream(
                "GET",
                request_url,
                headers=request_headers,
                timeout=self.timeout,
                follow_redirects=False,
                extensions=extensions,
            ) as response:
                if response.is_redirect:
                    if not source:
                        raise WebSearchError(
                            "Search endpoint redirected; retry later or switch backends"
                        )
                    url = urljoin(str(target), response.headers.get("location", ""))
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").lower()
                if source and not any(
                    t in content_type for t in ("text/html", "text/plain", "application/xhtml+xml")
                ):
                    raise ValueError("Source is not a readable HTML/text page")
                chunks: list[bytes] = []
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise ValueError("Page exceeded the response size limit")
                    chunks.append(chunk)
                return (
                    str(target),
                    b"".join(chunks).decode(response.encoding or "utf-8", errors="replace"),
                    content_type,
                )
        raise ValueError("Source exceeded the redirect limit")

    def _search_brave(self, query: str, count: int) -> list[tuple[str, str]]:
        url = httpx.URL(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": query, "count": count},
        )
        _, body, _ = self._read(str(url), headers={"X-Subscription-Token": self._api_key})
        results = json.loads(body).get("web", {}).get("results", [])
        return [(r["url"], r.get("title", r["url"])) for r in results if r.get("url")]

    def _search_serper(self, query: str, count: int) -> list[tuple[str, str]]:
        url = "https://google.serper.dev/search"
        headers = {
            "X-API-KEY": self._api_key,
            "Content-Type": "application/json",
            "User-Agent": "PRISM/0.1 (product risk research)",
        }
        payload = json.dumps({"q": query, "num": count})
        response = self._client.post(
            url,
            headers=headers,
            content=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        results = data.get("organic", [])
        return [(r["link"], r.get("title", r["link"])) for r in results if r.get("link")]

    def _search(self, query: str, count: int) -> list[tuple[str, str]]:
        if self.backend == "serper":
            return self._search_serper(query, count)
        if self.backend == "brave":
            return self._search_brave(query, count)

        # DuckDuckGo HTML search with automatic fallback to Serper or Brave if challenged
        url = httpx.URL("https://html.duckduckgo.com/html/", params={"q": query})
        try:
            _, body, _ = self._read(str(url))
            if any(
                marker in body.lower()
                for marker in ("anomaly.js", "bots use duckduckgo", "challenge-form")
            ):
                raise WebSearchError(
                    "DuckDuckGo blocked automated search; retry later or use --web-search serper"
                )
            parser = _SearchParser()
            parser.feed(body)
            if not parser.hits and "no results" not in body.lower():
                raise WebSearchError("Search returned an unrecognized page, not search results")
            return parser.hits[:count]
        except (WebSearchError, httpx.HTTPError) as err:
            serper_key = os.getenv("SERPER_API_KEY")
            brave_key = os.getenv("BRAVE_SEARCH_API_KEY")
            if self.backend == "serper" or serper_key:
                fallback_key = self._api_key or serper_key or ""
                if fallback_key:
                    logger.warning(
                        "DuckDuckGo search encountered error (%s); automatically falling back to Serper",
                        err,
                    )
                    self.call_history[-1]["fallback_backend"] = "serper"
                    self._api_key = fallback_key
                    return self._search_serper(query, count)
            if self._api_key or brave_key:
                logger.warning(
                    "DuckDuckGo search encountered error (%s); automatically falling back to Brave",
                    err,
                )
                self.call_history[-1]["fallback_backend"] = "brave"
                self._api_key = self._api_key or (brave_key or "")
                return self._search_brave(query, count)
            raise

    def search_available(self) -> bool:
        with self._lock:
            return len(self.call_history) < self.max_queries and (
                self.budget is None or self.budget.can_search()
            )

    def fetch_available(self) -> bool:
        with self._lock:
            return self._pages_attempted < self.max_pages and (
                self.budget is None or self.budget.can_fetch_page()
            )

    def inspect_candidates(
        self, query: str, count: int = 8, is_reformulation: bool = False
    ) -> list[tuple[str, str]]:
        try:
            return self._inspect_candidates(query, count, is_reformulation)
        except (httpx.HTTPError, ValueError, WebSearchError) as exc:
            self.errors.append(
                {
                    "query": query,
                    "stage": "search",
                    "backend": self.backend,
                    "error": str(exc) if isinstance(exc, WebSearchError) else type(exc).__name__,
                }
            )
            raise

    def fetch_page_content(self, url: str) -> tuple[str, str, str, str]:
        key = str(httpx.URL(url).copy_with(fragment=None))
        with self._lock:
            if not hasattr(self, "_page_results"):
                self._page_results: dict[str, tuple[float, tuple[str, str, str, str]]] = {}
            cached = self._page_results.get(key)
            if cached and time.monotonic() - cached[0] < 300:
                return cached[1]
            try:
                result = self._fetch_page_content(url)
                self._page_results[key] = (time.monotonic(), result)
                self._page_results[result[0]] = (time.monotonic(), result)
                return result
            except (httpx.HTTPError, ValueError, OSError, WebSearchError) as exc:
                self.errors.append({"url": url, "stage": "fetch", "error": type(exc).__name__})
                raise

    def _inspect_candidates(
        self, query: str, count: int = 8, is_reformulation: bool = False
    ) -> list[tuple[str, str]]:
        """Inspect and return candidate search hits (URL, title) without fetching page bodies."""
        clean_q = " ".join(query.split())
        if not clean_q or len(clean_q) > 600:
            raise ValueError("Search query must contain 1 to 600 characters")
        with self._lock:
            if self.budget and not self.budget.can_search():
                raise WebSearchError("Web search query budget exhausted")
            if len(self.call_history) >= self.max_queries:
                raise WebSearchError("Web search query budget exhausted")
            self.call_history.append(
                {"query": clean_q, "num_results": count, "backend": self.backend}
            )
            if self.budget:
                self.budget.record_search(is_reformulation=is_reformulation, candidates_found=0)

        hits = self._search(clean_q, count)
        with self._lock:
            if self.budget and hits:
                self.budget.usage.candidates_inspected += len(hits)
        return hits

    def _fetch_page_content(self, url: str) -> tuple[str, str, str, str]:
        """Fetch, parse, and hash a public page body, returning (final_url, title, text, content_hash)."""
        with self._lock:
            if self.budget and not self.budget.can_fetch_page():
                raise WebSearchError("Web page fetch budget exhausted")
            if self._pages_attempted >= self.max_pages:
                raise WebSearchError("Web page fetch budget exhausted")
            self._pages_attempted += 1
            if self.budget:
                self.budget.record_page_fetch()

        final_url, body, content_type = self._read(url, source=True)
        parser = _PageParser()
        if "html" in content_type:
            parser.feed(body)
            text = parser.text
        else:
            text = "\n".join(" ".join(line.split()) for line in body.splitlines())

        if len(text) < 100 or any(
            x in text[:1000].lower()
            for x in (
                "verify you are human",
                "just a moment...",
                "enable javascript and cookies",
            )
        ):
            raise ValueError("Source contains insufficient readable text or an access challenge")

        title = " ".join(parser.title).strip() or final_url
        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        self.content_cache.set(final_url, content_hash, text)
        return final_url, title, text, content_hash

    def execute(self, query: str = "", num_results: int = 3, **kwargs: Any) -> list[EvidenceItem]:
        query = " ".join(query.split())
        if not query or len(query) > 600:
            raise ValueError("Search query must contain 1 to 600 characters")
        count = max(1, min(int(num_results), 5))
        with self._lock:
            if query in self._cache and len(self._cache[query]) >= count:
                return self._cache[query][:count]
            if self.budget and not self.budget.can_search():
                self.errors.append({"query": query, "error": "Web search query budget exhausted"})
                raise WebSearchError("Web search query budget exhausted")
            if len(self.call_history) >= self.max_queries:
                self.errors.append({"query": query, "error": "Web search query budget exhausted"})
                raise WebSearchError("Web search query budget exhausted")
            self.call_history.append(
                {"query": query, "num_results": count, "backend": self.backend}
            )
            if self.budget:
                self.budget.record_search(candidates_found=0)

        try:
            hits = self._search(query, min(count * 2, 10))
            with self._lock:
                if self.budget and hits:
                    self.budget.usage.candidates_inspected += len(hits)
        except (httpx.HTTPError, ValueError, WebSearchError) as exc:
            detail = str(exc) if isinstance(exc, WebSearchError) else type(exc).__name__
            with self._lock:
                self.errors.append({"query": query, "error": detail})
            raise WebSearchError(
                f"{self.backend} search failed ({type(exc).__name__}); see retrieval trace"
            ) from None

        items: list[EvidenceItem] = []
        seen: set[str] = set()
        for url, title in hits:
            if len(items) >= count:
                break
            with self._lock:
                if self.budget and not self.budget.can_fetch_page():
                    self.errors.append({"query": query, "error": "Web page fetch budget exhausted"})
                    break
                if self._pages_attempted >= self.max_pages:
                    self.errors.append({"query": query, "error": "Web page fetch budget exhausted"})
                    break
                if url in seen:
                    continue
                seen.add(url)

            try:
                final_url, page_title, text, content_hash = self.fetch_page_content(url)
                terms = set(re.findall(r"\w{4,}", query.lower())) or set(
                    re.findall(r"\w+", query.lower())
                )
                paragraphs = [
                    line for line in text.splitlines() if len(line) >= 100
                ] or text.splitlines()
                best = max(
                    paragraphs, key=lambda p: len(terms.intersection(re.findall(r"\w+", p.lower())))
                )
                excerpt = best[:2400] if len(best) >= 100 else text[:2400]
                item_id = (
                    "web_"
                    + hashlib.sha256((final_url + content_hash + excerpt).encode()).hexdigest()[:20]
                )
                if any(item.id == item_id for item in items):
                    continue
                item = EvidenceItem(
                    id=item_id,
                    source_type=EvidenceSourceType.WEB_SEARCH,
                    source_reference=final_url,
                    title_or_context=page_title or title or final_url,
                    content=excerpt,
                    relevance_score=0.5,
                    direction=EvidenceDirection.NEUTRAL,
                )
                with self._lock:
                    self.sources[item_id] = {
                        "evidence_id": item_id,
                        "query": query,
                        "requested_url": url,
                        "url": final_url,
                        "title": item.title_or_context,
                        "excerpt": excerpt,
                        "fetched_at": datetime.now(UTC).isoformat(),
                        "text_sha256": content_hash,
                        "status": "fetched",
                        "claim_support": "unassessed",
                    }
                    items.append(item)
                    if not any(existing.id == item_id for existing in self.evidence_pool):
                        self.evidence_pool.append(item)
            except WebSearchError as exc:
                with self._lock:
                    self.errors.append({"query": query, "error": str(exc)})
                break
            except (httpx.HTTPError, ValueError, OSError) as exc:
                with self._lock:
                    self.errors.append({"url": url, "error": type(exc).__name__})

        with self._lock:
            self._cache[query] = items
        return items

    def record_selected_passage(self, passage: Any, query: str = "") -> EvidenceItem:
        """Register a selected passage into sources and evidence_pool for scorecard tracking."""
        item = passage.to_evidence_item() if hasattr(passage, "to_evidence_item") else passage
        with self._lock:
            fetched_at_str = (
                passage.fetched_at.isoformat()
                if hasattr(passage, "fetched_at") and hasattr(passage.fetched_at, "isoformat")
                else datetime.now(UTC).isoformat()
            )
            rel_val = (
                passage.evidence_relationship.value
                if hasattr(passage, "evidence_relationship")
                and hasattr(passage.evidence_relationship, "value")
                else "Direct"
            )
            self.sources[item.id] = {
                "evidence_id": item.id,
                "query": query,
                "requested_url": getattr(passage, "source_url", item.source_reference),
                "url": getattr(passage, "source_url", item.source_reference),
                "title": item.title_or_context,
                "excerpt": item.content,
                "fetched_at": fetched_at_str,
                "text_sha256": getattr(passage, "content_hash", ""),
                "status": "fetched",
                "claim_support": "unassessed",
                "evidence_relationship": rel_val,
            }
            if not any(existing.id == item.id for existing in self.evidence_pool):
                self.evidence_pool.append(item)
        return item

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
