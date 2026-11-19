"""Contract and persistence checks for the local website adapter."""

import json
import threading
from pathlib import Path

import pytest
from pydantic import ValidationError

from prism.contracts.evidence import EvidenceItem, EvidenceSourceType
from prism.contracts.product import ProductIdea
from prism.contracts.report import StressTestReport
from prism.memory.evidence_store import EvidenceStore
from prism.web import AnalysisRequest, Workspace


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    (tmp_path / "resources").mkdir()
    (tmp_path / "resources/website_examples.json").write_text(
        (root / "resources/website_examples.json").read_text()
    )
    monkeypatch.setenv("PRISM_DB_PATH", str(tmp_path / "pool.db"))
    app = Workspace(root=tmp_path)
    yield app
    app.executor.shutdown(wait=True)


def test_exact_repository_examples(workspace):
    examples = workspace.example_list()
    assert {p["id"] for p in examples} == {
        "prod_pet_feeder",
        "prod_smart_backpack",
        "prod_laundry_app",
    }
    assert all(not p["saved_available"] for p in examples)
    assert not workspace.pool()["available"]
    assert workspace.benchmarks()["selected"] is None


def test_frontend_keeps_examples_in_one_library_and_labels_them_correctly():
    root = Path(__file__).resolve().parents[2]
    app_source = (root / "frontend/js/app.js").read_text()
    ui_source = (root / "frontend/js/ui.js").read_text()
    results_source = (root / "frontend/js/results.js").read_text()

    assert app_source.count("state.examples.map(exampleTile)") == 1
    assert "Or explore an example" not in app_source
    assert "Explore Example Product Stories" not in app_source
    assert "prod_laundry_app: 'Campus Laundry App'" in ui_source
    assert "Air Quality Monitor" not in ui_source
    assert "Assumptions (8)" not in results_source
    assert "Avg. F1" not in results_source
    assert "100% Pass" not in results_source
    assert "Serper / verified" not in results_source


def test_request_validates_mode_and_product(workspace):
    with pytest.raises(ValidationError):
        AnalysisRequest(provider="mock")
    with pytest.raises(ValidationError):
        AnalysisRequest(example_id="prod_pet_feeder", provider="mock", web_search="serper")
    with pytest.raises(ValueError, match="Unknown example"):
        workspace.start(AnalysisRequest(example_id="missing", provider="mock"))


def test_capabilities_never_return_credentials(workspace, monkeypatch):
    monkeypatch.setenv("SERPER_API_KEY", "server-secret-value")
    monkeypatch.setenv("UF_NAVIGATOR_API_KEY", "model-secret-value")
    data = workspace.config()
    assert data["providers"]["serper"] is True
    assert data["default_search"] == "serper"
    assert "secret-value" not in json.dumps(data)
    assert len(data["csrf_token"]) >= 32


def test_missing_provider_is_not_silently_mocked(workspace, monkeypatch):
    monkeypatch.delenv("UF_NAVIGATOR_API_KEY", raising=False)
    with pytest.raises(ValueError, match="UF_NAVIGATOR_API_KEY"):
        workspace.start(AnalysisRequest(example_id="prod_pet_feeder"))
    assert workspace.history() == []


def test_pool_query_and_snapshot_preserve_original(workspace):
    item = EvidenceItem(
        id="catalog_test",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://example.com/review/1",
        title_or_context="Battery failure",
        content="Battery failure prevented delivery.",
        relevance_score=0.8,
    )
    with EvidenceStore(workspace.pool_path) as store:
        store.add_item(item)
    before = workspace.pool_path.read_bytes()
    data = workspace.pool("battery failure")
    assert data["total"] == 1
    assert data["verified"] == 0
    assert data["items"][0]["id"] == item.id
    assert data["sources"] == [{"host": "example.com", "count": 1}]
    assert workspace.pool('" OR 1=1 --')["items"] == []
    snapshot = workspace.snapshot_pool()
    snapshot.clear()
    snapshot.close()
    assert workspace.pool("battery")["total"] == 1
    assert workspace.pool_path.read_bytes() == before


def test_offline_execution_persists_valid_report_and_history(workspace):
    job = workspace.start(AnalysisRequest(example_id="prod_pet_feeder", provider="mock"))
    workspace.executor.shutdown(wait=True)
    done = workspace.get_job(job["id"])
    assert done["status"] == "completed"
    assert done["result"]["evaluation_mode"] == "fixture_smoke"
    assert done["result"]["trace"].get("web_sources", []) == []
    report = StressTestReport.model_validate(done["result"]["report"])
    assert report.product_id == "prod_pet_feeder"
    assert len(report.failure_trajectories) > 0
    assert any(e["stage"] == "test_plans" for e in done["events"])
    assert "result" not in workspace.history()[0]
    restored = Workspace(workspace.root, workspace.data_dir)
    try:
        assert restored.get_job(job["id"])["result"] == done["result"]
    finally:
        restored.executor.shutdown()


@pytest.mark.parametrize(
    ("product_id", "name", "description", "context"),
    [
        (
            "prod_ev_charger",
            "Apartment EV Load Balancer",
            "A retrofit controller that schedules several apartment EV chargers without exceeding the building electrical limit.",
            "Shared garages with old panels, intermittent Wi-Fi, freezing winters, and overnight charging demand.",
        ),
        (
            "prod_repair_triage",
            "Multilingual Tenant Repair Triage",
            "A messaging service that classifies tenant maintenance requests, translates them, and routes urgent issues to property staff.",
            "Tenants use mixed languages and photos; staffing is limited after hours and emergency escalation must remain reliable.",
        ),
        (
            "prod_surplus_market",
            "Neighborhood Surplus Food Marketplace",
            "A two-sided marketplace where small grocers list discounted food bundles for pickup before closing time.",
            "Inventory changes quickly, pickup windows are short, and merchants may not update sold-out bundles during rush periods.",
        ),
    ],
)
def test_offline_smoke_accepts_diverse_custom_ideas(
    workspace, product_id, name, description, context
):
    product = ProductIdea(
        id=product_id,
        name=name,
        one_liner=description,
        description=description,
        operational_context=context,
    )
    job = workspace.start(AnalysisRequest(product=product, provider="mock"))
    workspace.executor.shutdown(wait=True)

    done = workspace.get_job(job["id"])
    report = StressTestReport.model_validate(done["result"]["report"])
    assert done["status"] == "completed"
    assert report.product_id == product_id
    assert report.assumptions_evaluated
    assert report.failure_trajectories


def test_busy_run_is_rejected_and_interrupted_run_is_explicit(workspace, monkeypatch):
    entered, release = threading.Event(), threading.Event()

    def hold(*args):
        entered.set()
        release.wait(5)

    monkeypatch.setattr(workspace, "_run", hold)
    job = workspace.start(AnalysisRequest(example_id="prod_pet_feeder", provider="mock"))
    try:
        assert entered.wait(1)
        with pytest.raises(RuntimeError, match="already running"):
            workspace.start(AnalysisRequest(example_id="prod_laundry_app", provider="mock"))
        restored = Workspace(workspace.root, workspace.data_dir)
        try:
            assert restored.get_job(job["id"])["status"] == "interrupted"
        finally:
            restored.executor.shutdown()
    finally:
        release.set()


def test_saved_reports_and_scores_are_not_fabricated(workspace):
    # Produce an actual deterministic pipeline result, then exercise the saved artifact adapter.
    job = workspace.start(AnalysisRequest(example_id="prod_pet_feeder", provider="mock"))
    workspace.executor.shutdown(wait=True)
    done = workspace.get_job(job["id"])
    trace = done["result"]["trace"]
    path = workspace.root / "benchmarks/results"
    path.mkdir(parents=True)
    score = {
        "system_name": "Measured fixture",
        "grounding_rate": 0.125,
        "real_failure_recall": None,
        "trace": trace,
    }
    payload = {
        "timestamp": "2026-11-17T00:00:00Z",
        "provider": "mock",
        "evaluation_mode": "fixture_smoke",
        "analysis_status": "complete",
        "products_evaluated": [
            {
                "product_id": "prod_pet_feeder",
                "product_name": "Smart Automatic Pet Feeder",
                "prism": score,
                "baseline": score,
            }
        ],
    }
    (path / "benchmark_scorecard_test.json").write_text(json.dumps(payload))
    saved = workspace.saved_example("prod_pet_feeder")
    assert saved["report"] == done["result"]["report"]
    assert saved["evaluation_mode"] == "fixture_smoke"
    benchmark = workspace.benchmarks()["selected"]["products"][0]
    assert benchmark["prism"]["grounding_rate"] == 0.125
    assert benchmark["prism"]["real_failure_recall"] is None
    assert "trace" not in benchmark["prism"]
    with pytest.raises(KeyError):
        workspace.benchmarks("../../.env")
