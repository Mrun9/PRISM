"""Unit tests for Human-in-the-Loop session management and SQLite persistence (TASK-7.3)."""

from __future__ import annotations

import pytest

from prism.contracts.assumption import AssumptionCategory, AssumptionPriority
from prism.contracts.product import ProductIdea
from prism.contracts.session import AssumptionAction, SessionStatus
from prism.orchestrator.session import PrismSessionManager, SessionStore
from prism.providers.mock import MockLLMProvider


@pytest.fixture
def sample_product() -> ProductIdea:
    return ProductIdea(
        id="prod_feeder_hitl",
        name="Smart Pet Feeder",
        one_liner="Dispenses scheduled meals with anti-jam sensor.",
        description="Wi-Fi connected feeder with rotary auger and battery backup.",
    )


@pytest.fixture
def session_manager() -> PrismSessionManager:
    store = SessionStore(":memory:")
    provider = MockLLMProvider()
    return PrismSessionManager(store=store, provider=provider)


def test_session_store_lifecycle(sample_product: ProductIdea, session_manager: PrismSessionManager):
    store = session_manager.store
    session = session_manager.create_session(sample_product, auto_extract=False)

    # Retrieval
    retrieved = store.get_session(session.session_id)
    assert retrieved is not None
    assert retrieved.session_id == session.session_id
    assert retrieved.product.name == "Smart Pet Feeder"

    # List
    sessions = store.list_sessions(limit=10)
    assert len(sessions) == 1
    assert sessions[0].session_id == session.session_id

    # Deletion
    assert store.delete_session(session.session_id) is True
    assert store.get_session(session.session_id) is None


def test_create_session_auto_extracts_and_pauses_in_draft(
    sample_product: ProductIdea, session_manager: PrismSessionManager
):
    session = session_manager.create_session(sample_product, auto_extract=True)

    assert session.status == SessionStatus.DRAFT_ASSUMPTIONS
    assert len(session.assumptions) >= 3
    assert len(session.audit_trail) >= 3
    assert all(a.action == AssumptionAction.AUTO_EXTRACTED for a in session.audit_trail)


def test_add_custom_human_assumption(
    sample_product: ProductIdea, session_manager: PrismSessionManager
):
    session = session_manager.create_session(sample_product, auto_extract=False)
    assert len(session.assumptions) == 0

    statement = "The user will clean kibble dust from the optical sensor weekly."
    updated = session_manager.add_assumption(
        session_id=session.session_id,
        statement=statement,
        category=AssumptionCategory.USER_BEHAVIOR,
        priority=AssumptionPriority.CRITICAL,
    )

    assert len(updated.assumptions) == 1
    added_asm = updated.assumptions[0]
    assert added_asm.statement == statement
    assert added_asm.category == AssumptionCategory.USER_BEHAVIOR
    assert added_asm.priority == AssumptionPriority.CRITICAL

    # Verify audit trail
    assert len(updated.audit_trail) == 1
    assert updated.audit_trail[0].action == AssumptionAction.ADDED_BY_HUMAN
    assert "clean kibble dust" in updated.audit_trail[0].details


def test_update_human_assumption(sample_product: ProductIdea, session_manager: PrismSessionManager):
    session = session_manager.create_session(sample_product, auto_extract=False)
    session = session_manager.add_assumption(
        session.session_id,
        "Auger motor works with all food.",
        category=AssumptionCategory.FUNCTIONALITY_EDGE_CASES,
        priority=AssumptionPriority.MEDIUM,
    )
    asm_id = session.assumptions[0].id

    updated = session_manager.update_assumption(
        session_id=session.session_id,
        assumption_id=asm_id,
        statement="Auger motor can rotate variable 25mm kibble pellets without stalling.",
        priority=AssumptionPriority.CRITICAL,
    )

    assert (
        updated.assumptions[0].statement
        == "Auger motor can rotate variable 25mm kibble pellets without stalling."
    )
    assert updated.assumptions[0].priority == AssumptionPriority.CRITICAL
    assert updated.audit_trail[-1].action == AssumptionAction.UPDATED_BY_HUMAN


def test_delete_human_assumption(sample_product: ProductIdea, session_manager: PrismSessionManager):
    session = session_manager.create_session(sample_product, auto_extract=False)
    session = session_manager.add_assumption(session.session_id, "Assumption 1")
    session = session_manager.add_assumption(session.session_id, "Assumption 2")
    assert len(session.assumptions) == 2

    asm_to_remove = session.assumptions[0].id
    updated = session_manager.delete_assumption(session.session_id, asm_to_remove)

    assert len(updated.assumptions) == 1
    assert updated.assumptions[0].id != asm_to_remove
    assert updated.audit_trail[-1].action == AssumptionAction.DELETED_BY_HUMAN


def test_generate_targeted_assumptions(
    sample_product: ProductIdea, session_manager: PrismSessionManager
):
    session = session_manager.create_session(sample_product, auto_extract=False)

    updated = session_manager.generate_targeted_assumptions(
        session_id=session.session_id,
        focus_topic="sub-zero temperature battery discharge and freezing",
        count=2,
    )

    assert len(updated.assumptions) >= 1
    assert any(a.action == AssumptionAction.TARGETED_GENERATION for a in updated.audit_trail)


def test_run_pipeline_to_completion(
    sample_product: ProductIdea, session_manager: PrismSessionManager
):
    session = session_manager.create_session(sample_product, auto_extract=False)
    session = session_manager.add_assumption(
        session.session_id,
        "Optical anti-jam sensor beam stays unblocked by kibble grease and dust.",
        category=AssumptionCategory.FUNCTIONALITY_EDGE_CASES,
        priority=AssumptionPriority.HIGH,
    )

    completed = session_manager.run_pipeline(session.session_id)

    assert completed.status == SessionStatus.COMPLETED
    assert completed.report is not None
    assert completed.report.product_name == "Smart Pet Feeder"
    assert len(completed.report.risks_to_validate) >= 1
    assert len(completed.report.failure_trajectories) >= 1


def test_session_manager_error_cases(
    sample_product: ProductIdea, session_manager: PrismSessionManager
):
    with pytest.raises(KeyError):
        session_manager.add_assumption("invalid_session_id", "Statement")

    session = session_manager.create_session(sample_product, auto_extract=False)
    with pytest.raises(ValueError):
        session_manager.add_assumption(session.session_id, "   ")

    with pytest.raises(KeyError):
        session_manager.update_assumption(
            session.session_id, "nonexistent_asm", statement="Updated"
        )

    with pytest.raises(KeyError):
        session_manager.delete_assumption(session.session_id, "nonexistent_asm")

    # Empty run pipeline
    with pytest.raises(ValueError, match="no assumptions"):
        session_manager.run_pipeline(session.session_id)
