"""An external dependency failure must leave a usable, honestly labeled report."""

from __future__ import annotations

import json

import httpx
import pytest

from benchmarks.run_evals import RiskBatch, RiskDraft, RiskStepDraft, run_benchmark_product
from prism.assumption_engine.extractor import AssumptionExtractionBatch, RawAssumptionItem
from prism.contracts.assumption import AssumptionCategory
from prism.contracts.product import FeatureSpec, ProductIdea
from prism.memory.evidence_store import EvidenceStore
from prism.providers.base import BaseLLMProvider
from prism.tools.mock_search import MockSearchTool


class ScriptedProvider(BaseLLMProvider):
    def __init__(self, respond):
        self.respond = respond
        self.calls = []

    def generate_structured(self, prompt, response_model, **kwargs):
        self.calls.append(response_model)
        return self.respond(response_model)

    def generate_text(self, prompt, **kwargs):
        raise AssertionError("Unexpected text call")

    async def generate_structured_async(self, prompt, response_model, **kwargs):
        return self.generate_structured(prompt, response_model, **kwargs)

    async def generate_text_async(self, prompt, **kwargs):
        return self.generate_text(prompt, **kwargs)


def product():
    return ProductIdea(
        id="feeder",
        name="Pet Feeder",
        one_liner="Dispenses meals on schedule",
        description="A timed dry food dispenser.",
        features=(
            FeatureSpec(
                id="motor",
                name="Dispense motor",
                description="Dispenses food",
                critical_dependencies=("mains power",),
            ),
        ),
    )


def test_total_model_outage_still_returns_report_and_experiment():
    def unavailable(model):
        raise httpx.ReadTimeout("Temporary model outage")

    provider = ScriptedProvider(unavailable)
    with EvidenceStore() as store:
        card = run_benchmark_product(product(), provider, store, MockSearchTool([]))
    trace = card.prism_scores.trace
    assert trace["status"] == "partial"
    assert card.baseline_scores.trace["status"] == "unavailable"
    report = trace["audited_report"]
    assert report["failure_trajectories"]
    assert report["risks_to_validate"][0]["recommended_experiment"]
    assert "Execution limitations" in report["executive_summary"]
    assert "hypothes" in report["failure_trajectories"][0]["title"].lower()
    assert card.prism_scores.grounding_rate == 0.0
    assert len(provider.calls) == 2  # Initial extraction and optional baseline only.
    json.dumps(card.to_dict())


def test_completed_scenario_survives_later_timeout_and_baseline_failure():
    generations = 0

    def respond(model):
        nonlocal generations
        if model is AssumptionExtractionBatch:
            return AssumptionExtractionBatch(
                assumptions=[
                    RawAssumptionItem(
                        category=AssumptionCategory.USER_BEHAVIOR,
                        statement="Owners refill food before leaving for extended trips",
                    ),
                    RawAssumptionItem(
                        category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
                        statement="The motor operates continuously during a power outage",
                    ),
                ]
            )
        if model is RiskBatch:
            generations += 1
            if generations > 1:
                raise httpx.ReadTimeout("Later request failed")
            return RiskBatch(
                risks=[
                    RiskDraft(
                        statement="Previously generated scenario",
                        category=AssumptionCategory.USER_BEHAVIOR,
                        steps=[
                            RiskStepDraft(
                                actor="Owner",
                                event="Owner forgets refill",
                                consequence="Meal missed",
                                impact="Manual feeding needed",
                            )
                        ],
                    )
                ]
            )
        raise AssertionError(model)

    with EvidenceStore() as store:
        card = run_benchmark_product(
            product(), ScriptedProvider(respond), store, MockSearchTool([])
        )
    report = card.prism_scores.trace["audited_report"]
    titles = [trajectory["title"] for trajectory in report["failure_trajectories"]]
    assert "Previously generated scenario" in titles
    assert any("hypothesis" in title.lower() for title in titles)
    assert card.baseline_scores.trace["status"] == "unavailable"
    assert len(report["risks_to_validate"]) == len(titles)
    assert any(
        "ReadTimeout" in issue["reason"] for issue in card.prism_scores.trace["recovery_issues"]
    )


@pytest.mark.parametrize("output_format", ["json", "markdown", "table"])
def test_cli_outage_saves_reports_and_continues_products(
    tmp_path, monkeypatch, capsys, output_format
):
    import benchmarks.run_evals as runner
    from prism.providers.navigator import NavigatorProvider

    profiles = [
        product().model_dump(mode="json"),
        product()
        .model_copy(update={"id": "second_feeder", "name": "Second Feeder"})
        .model_dump(mode="json"),
    ]
    source = tmp_path / "products.json"
    source.write_text(json.dumps({"benchmark_products": profiles}))
    output = tmp_path / "results"
    requests = []

    def unavailable(request):
        requests.append(request)
        if len(requests) == 3:
            checkpoint = json.loads((output / "benchmark_checkpoint.json").read_text())
            assert len(checkpoint["products_evaluated"]) == 1
            assert checkpoint["status"] == "partial"
            assert len(list((output / "reports").glob("*.json"))) == 1
        return httpx.Response(503)

    class UnavailableNavigator(NavigatorProvider):
        def __init__(self):
            super().__init__(
                api_key="test",
                client=httpx.Client(transport=httpx.MockTransport(unavailable)),
                max_network_retries=0,
            )

    monkeypatch.setattr(runner, "NavigatorProvider", UnavailableNavigator)
    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    code = runner.main(
        [
            "--provider",
            "navigator",
            "--web-search",
            "brave",
            "--products-path",
            str(source),
            "--output-dir",
            str(output),
            "--format",
            output_format,
        ]
    )
    assert code == 0
    stdout = capsys.readouterr().out
    if output_format == "json":
        payload = json.loads(stdout)
        assert payload["analysis_status"] == "partial"
        assert len(payload["products_evaluated"]) == 2
    else:
        assert "Execution limitations" in stdout
        assert "hypothes" in stdout.lower()
        assert "Dispenses meals" in stdout
    assert len(requests) == 4  # No generation requests after extraction outage.
    reports = list((output / "reports").glob("*.json"))
    assert len(reports) == 2
    for path in reports:
        report = json.loads(path.read_text())
        assert report["failure_trajectories"]
        assert report["risks_to_validate"][0]["recommended_experiment"]
        assert "not configured" in report["executive_summary"]
    checkpoint = json.loads((output / "benchmark_checkpoint.json").read_text())
    assert checkpoint["status"] == "complete"  # Run finished; analysis remains partial.
    assert checkpoint["analysis_status"] == "partial"
