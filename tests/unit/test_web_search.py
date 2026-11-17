"""Live retrieval boundaries tested against deterministic HTTP responses."""

from __future__ import annotations

import hashlib
from urllib.parse import quote

import httpx
import pytest

from prism.contracts.evidence import EvidenceDirection
from prism.tools import WebSearchError, WebSearchTool

PAGE = (
    "<html><title>Room key documentation</title><script>SECRET_IGNORE</script><p>"
    + (
        "Mobile room keys use Bluetooth. Offline availability depends on provisioning and device battery. "
        * 4
    )
    + "</p></html>"
)


def make_tool(handler, **kwargs):
    return WebSearchTool(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        resolver=lambda host, port: "93.184.216.34",
        **kwargs,
    )


def test_search_fetches_actual_page_and_preserves_provenance():
    requests = []

    def handler(request):
        requests.append(request)
        if request.url.host == "html.duckduckgo.com":
            url = quote("https://docs.example.org/keys?version=2", safe="")
            return httpx.Response(
                200,
                text=f'<a class="result__a" href="//duckduckgo.com/l/?uddg={url}">Room keys</a>',
            )
        assert request.url.host == "93.184.216.34"
        assert request.headers["host"] == "docs.example.org"
        assert request.extensions["sni_hostname"] == "docs.example.org"
        assert "x-subscription-token" not in request.headers
        return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)

    tool = make_tool(handler)
    items = tool.execute(query="mobile keys Bluetooth", num_results=1)
    assert len(items) == 1
    item = items[0]
    assert item.source_reference == "https://docs.example.org/keys?version=2"
    assert "SECRET_IGNORE" not in item.content
    assert "Bluetooth" in item.content
    assert item.direction == EvidenceDirection.NEUTRAL
    assert item.relevance_score == 0.5
    record = tool.sources[item.id]
    assert record["status"] == "fetched"
    assert record["claim_support"] == "unassessed"
    assert record["excerpt"] == item.content
    assert len(record["text_sha256"]) == len(hashlib.sha256().hexdigest())
    assert tool.execute(query="mobile keys Bluetooth", num_results=1) == items
    assert len(requests) == 2


def test_brave_auth_stays_on_search_endpoint():
    def handler(request):
        if request.url.host == "api.search.brave.com":
            assert request.headers["x-subscription-token"] == "test-search-key"
            return httpx.Response(
                200,
                json={
                    "web": {
                        "results": [{"url": "https://docs.example.org/keys", "title": "Room keys"}]
                    }
                },
            )
        assert "x-subscription-token" not in request.headers
        return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)

    tool = make_tool(handler, backend="brave", api_key="test-search-key")
    assert len(tool.execute(query="mobile room keys")) == 1


def test_serper_auth_and_search_endpoint():
    import json

    def handler(request):
        if request.url.host == "google.serper.dev":
            assert request.method == "POST"
            assert request.headers["x-api-key"] == "test-serper-key"
            payload = json.loads(request.content)
            assert "query" in payload["q"] or "room" in payload["q"]
            return httpx.Response(
                200,
                json={
                    "organic": [
                        {
                            "title": "Room keys failure report",
                            "link": "https://docs.example.org/keys",
                            "snippet": "Lock jammed",
                        }
                    ]
                },
            )
        assert "x-api-key" not in request.headers
        return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)

    tool = make_tool(handler, backend="serper", api_key="test-serper-key")
    items = tool.execute(query="mobile room keys")
    assert len(items) == 1
    assert items[0].source_reference == "https://docs.example.org/keys"


def test_challenge_is_an_error_not_zero_results():
    tool = make_tool(
        lambda request: httpx.Response(
            202, text='<form id="challenge-form">Bots use DuckDuckGo</form>'
        )
    )
    with pytest.raises(WebSearchError, match="search failed"):
        tool.execute(query="mobile keys")
    assert tool.errors and not tool.sources


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "http://user:secret@example.org/", "http://example.org:8080/"]
)
def test_unsafe_source_urls_are_rejected(url):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, text=f'<a class="result__a" href="{url}">Unsafe</a>')

    tool = make_tool(handler)
    assert tool.execute(query="mobile keys") == []
    assert len(requests) == 1
    assert tool.errors


def test_private_dns_addresses_are_rejected_before_fetch():
    def handler(request):
        return httpx.Response(
            200, text='<a class="result__a" href="https://internal.example.org/">Private</a>'
        )

    tool = WebSearchTool(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        resolver=lambda host, port: "127.0.0.1",
    )
    assert tool.execute(query="mobile keys") == []
    assert tool.errors


def test_redirect_is_validated_and_final_url_is_cited():
    def handler(request):
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(
                200, text='<a class="result__a" href="https://docs.example.org/old">Docs</a>'
            )
        if request.url.path == "/old":
            return httpx.Response(302, headers={"location": "/keys"})
        return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)

    tool = make_tool(handler)
    assert tool.execute(query="mobile keys")[0].source_reference == "https://docs.example.org/keys"


def test_redirect_to_private_host_is_not_followed():
    def handler(request):
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(
                200, text='<a class="result__a" href="https://docs.example.org/">Docs</a>'
            )
        return httpx.Response(302, headers={"location": "http://127.0.0.1/private"})

    tool = make_tool(handler)
    tool._resolver = lambda host, port: "127.0.0.1" if host == "127.0.0.1" else "93.184.216.34"
    assert tool.execute(query="mobile keys") == []
    assert tool.errors


@pytest.mark.parametrize(
    "content_type,body",
    [
        ("application/pdf", "PDF"),
        ("text/html", "<title>Empty</title>"),
        ("text/html", "Verify you are human " * 20),
    ],
)
def test_unreadable_sources_do_not_become_evidence(content_type, body):
    def handler(request):
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(
                200, text='<a class="result__a" href="https://docs.example.org/keys">Docs</a>'
            )
        return httpx.Response(200, headers={"content-type": content_type}, text=body)

    tool = make_tool(handler)
    assert tool.execute(query="mobile keys") == []
    assert not tool.sources


def test_query_and_page_limits_are_enforced():
    tool = make_tool(lambda request: httpx.Response(200, text="No results found"), max_queries=1)
    assert tool.execute(query="first query") == []
    with pytest.raises(WebSearchError, match="budget"):
        tool.execute(query="second query")
    with pytest.raises(ValueError):
        tool.execute(query=" ")


def test_source_body_size_limit():
    def handler(request):
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(
                200, text='<a class="result__a" href="https://docs.example.org/keys">Docs</a>'
            )
        return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE * 10)

    tool = make_tool(handler, max_bytes=500)
    assert tool.execute(query="mobile keys") == []
    assert tool.errors


def test_page_budget_caps_requests_and_records_exhaustion():
    page_requests = []

    def handler(request):
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(
                200,
                text="".join(
                    f'<a class="result__a" href="https://docs.example.org/page{i}">Docs</a>'
                    for i in range(3)
                ),
            )
        page_requests.append(request)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)

    tool = make_tool(handler, max_pages=1)
    assert len(tool.execute(query="mobile keys", num_results=3)) == 1
    assert len(page_requests) == 1
    assert any("budget exhausted" in error["error"] for error in tool.errors)


def test_rate_limit_is_preserved_as_search_failure():
    tool = make_tool(lambda request: httpx.Response(429))
    with pytest.raises(WebSearchError):
        tool.execute(query="mobile keys")
    assert not tool.sources
    assert tool.errors[0]["error"] == "HTTPStatusError"


def test_empty_title_falls_back_to_url():
    def handler(request):
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(
                200,
                text='<a class="result__a" href="https://docs.example.org/keys"></a>',
            )
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<html><body><p>"
            + ("Body paragraph with readable content. " * 5)
            + "</p></body></html>",
        )

    tool = make_tool(handler)
    items = tool.execute(query="mobile keys", num_results=1)
    assert len(items) == 1
    assert items[0].title_or_context == "https://docs.example.org/keys"
    assert not tool.errors


def test_short_words_query_extracts_best_excerpt():
    def handler(request):
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(
                200,
                text='<a class="result__a" href="https://docs.example.org/tracker">Tracker</a>',
            )
        text = (
            "<p>General introductory paragraph with more than one hundred characters here to qualify.</p>"
            "<p>The pet GPS tracker app failed to connect to the collar during the morning walk.</p>"
        )
        return httpx.Response(200, headers={"content-type": "text/html"}, text=text)

    tool = make_tool(handler)
    items = tool.execute(query="GPS app dog pet", num_results=1)
    assert len(items) == 1
    assert "pet GPS tracker app" in items[0].content


def test_context_manager_and_close():
    with WebSearchTool(backend="duckduckgo", max_queries=1) as tool:
        assert tool.backend == "duckduckgo"
