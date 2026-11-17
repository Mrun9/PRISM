"""BDD step definitions for Human-in-the-Loop (HITL) assumption curation and execution."""

from __future__ import annotations

import tempfile
from pathlib import Path

from pytest_bdd import given, scenarios, then, when

from prism.contracts.assumption import AssumptionCategory, AssumptionPriority
from prism.contracts.product import ProductIdea
from prism.contracts.session import AssumptionAction, SessionStatus
from prism.memory.evidence_store import EvidenceStore
from prism.orchestrator.session import PrismSessionManager, SessionStore
from prism.providers.mock import MockLLMProvider
from prism.tools.mock_search import MockSearchTool

scenarios("../features/human_in_the_loop.feature")


@given(
    "a product submitted to the PRISM session manager",
    target_fixture="hitl_context",
)
def given_hitl_context():
    product = ProductIdea(
        id="prod_pet_feeder_hitl_bdd",
        name="Smart Pet Feeder BDD",
        one_liner="Automated WiFi pet feeder with anti-jam optical sensors.",
        description="Dispenses dry kibble on a schedule and sends push notifications on jam.",
    )
    temp_dir = tempfile.TemporaryDirectory()
    db_path = Path(temp_dir.name) / "test_hitl.db"
    store = SessionStore(db_path=db_path)
    provider = MockLLMProvider()
    evidence_store = EvidenceStore(db_path=Path(temp_dir.name) / "evidence.db")
    search_tool = MockSearchTool()
    manager = PrismSessionManager(
        store=store,
        provider=provider,
        evidence_store=evidence_store,
        search_tool=search_tool,
    )
    return {
        "product": product,
        "manager": manager,
        "temp_dir": temp_dir,
        "session": None,
        "initial_count": 0,
        "edited_assumption_id": None,
        "deleted_assumption_id": None,
        "custom_statement": "Users will clean grease from optical sensors weekly.",
        "targeted_focus": "extreme sub-zero winter temperatures freezing the food chute",
    }


@when("the session is created with auto-extraction enabled")
def when_session_created_auto_extract(hitl_context):
    manager: PrismSessionManager = hitl_context["manager"]
    product: ProductIdea = hitl_context["product"]
    session = manager.create_session(product, auto_extract=True)
    hitl_context["session"] = session
    hitl_context["initial_count"] = len(session.assumptions)


@then("the session pauses in draft status with candidate assumptions")
def then_session_pauses_in_draft(hitl_context):
    session = hitl_context["session"]
    assert session.status == SessionStatus.DRAFT_ASSUMPTIONS
    assert len(session.assumptions) >= 2


@when("the human reviews and edits an existing assumption statement and priority")
def when_human_edits_assumption(hitl_context):
    manager: PrismSessionManager = hitl_context["manager"]
    session = hitl_context["session"]
    target_asm = session.assumptions[0]
    hitl_context["edited_assumption_id"] = target_asm.id

    updated = manager.update_assumption(
        session_id=session.session_id,
        assumption_id=target_asm.id,
        statement="Refined: " + target_asm.statement,
        priority=AssumptionPriority.CRITICAL,
    )
    hitl_context["session"] = updated


@when("the human deletes an irrelevant assumption from the list")
def when_human_deletes_assumption(hitl_context):
    manager: PrismSessionManager = hitl_context["manager"]
    session = hitl_context["session"]
    target_asm = session.assumptions[1]
    hitl_context["deleted_assumption_id"] = target_asm.id

    updated = manager.delete_assumption(
        session_id=session.session_id,
        assumption_id=target_asm.id,
        reason="Irrelevant to hardware jamming failure modes",
    )
    hitl_context["session"] = updated


@when("the human adds a custom user-defined assumption")
def when_human_adds_custom_assumption(hitl_context):
    manager: PrismSessionManager = hitl_context["manager"]
    session = hitl_context["session"]

    updated = manager.add_assumption(
        session_id=session.session_id,
        statement=hitl_context["custom_statement"],
        category=AssumptionCategory.USER_BEHAVIOR,
        priority=AssumptionPriority.HIGH,
    )
    hitl_context["session"] = updated


@when("the human requests targeted AI generation focused on a specific concern")
def when_human_requests_targeted_generation(hitl_context):
    manager: PrismSessionManager = hitl_context["manager"]
    session = hitl_context["session"]

    updated = manager.generate_targeted_assumptions(
        session_id=session.session_id,
        focus_topic=hitl_context["targeted_focus"],
        count=2,
    )
    hitl_context["session"] = updated


@then("the session contains the curated and expanded assumptions list with a complete audit trail")
def then_session_curated_and_audited(hitl_context):
    session = hitl_context["session"]
    edited_id = hitl_context["edited_assumption_id"]
    deleted_id = hitl_context["deleted_assumption_id"]

    # Deleted assumption is absent
    assert not any(a.id == deleted_id for a in session.assumptions)

    # Edited assumption is updated
    edited_asm = next(a for a in session.assumptions if a.id == edited_id)
    assert edited_asm.statement.startswith("Refined: ")
    assert edited_asm.priority == AssumptionPriority.CRITICAL

    # Custom assumption is present
    assert any(a.statement == hitl_context["custom_statement"] for a in session.assumptions)

    # Audit trail tracks all actions
    actions = [entry.action for entry in session.audit_trail]
    assert AssumptionAction.AUTO_EXTRACTED in actions
    assert AssumptionAction.UPDATED_BY_HUMAN in actions
    assert AssumptionAction.DELETED_BY_HUMAN in actions
    assert AssumptionAction.ADDED_BY_HUMAN in actions
    assert AssumptionAction.TARGETED_GENERATION in actions


@when("the human approves the curated assumptions and runs the simulation pipeline")
def when_human_approves_and_runs_pipeline(hitl_context):
    manager: PrismSessionManager = hitl_context["manager"]
    session = hitl_context["session"]
    completed = manager.run_pipeline(session.session_id)
    hitl_context["session"] = completed


@then("the session status transitions to completed with a grounded stress-test report")
def then_session_completed_with_report(hitl_context):
    session = hitl_context["session"]
    assert session.status == SessionStatus.COMPLETED
    assert session.report is not None
    assert session.report.product_id == hitl_context["product"].id
    assert len(session.report.risks_to_validate) >= 1
    assert len(session.report.failure_trajectories) >= 1
    hitl_context["temp_dir"].cleanup()
