"""Unit tests for PRISM tools system."""

from __future__ import annotations

import pytest

from prism.contracts.evidence import EvidenceSourceType
from prism.tools import MockSearchTool


def test_mock_search_tool_seeded_defaults():
    tool = MockSearchTool()
    results = tool.execute(query="laundry washer")
    assert len(results) >= 1
    assert any("washer" in item.content.lower() for item in results)
    assert tool.call_history[0]["query"] == "laundry washer"


def test_mock_search_tool_source_filter():
    tool = MockSearchTool()
    results = tool.execute(query="trust", source_type=EvidenceSourceType.RESEARCH_PAPER)
    assert len(results) == 1
    assert results[0].source_type == EvidenceSourceType.RESEARCH_PAPER
    assert "Human-Automation Trust" in results[0].source_reference


def test_mock_search_tool_empty_query_returns_top():
    tool = MockSearchTool()
    results = tool.execute(num_results=2)
    assert len(results) == 2


@pytest.mark.anyio
async def test_mock_search_tool_async_execution():
    tool = MockSearchTool()
    results = await tool.execute_async(query="backpack battery")
    assert len(results) >= 1
    assert any("battery" in item.content.lower() for item in results)
