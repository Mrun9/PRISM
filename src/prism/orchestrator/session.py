"""Human-in-the-Loop (HITL) Session Orchestrator and SQLite Session Store (TASK-7.3)."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Self
from uuid import uuid4

from pydantic import BaseModel, Field

from prism.assumption_engine.extractor import AssumptionExtractionBatch, AssumptionExtractor
from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)
from prism.contracts.budget import BudgetLimits, RunBudget
from prism.contracts.evidence import (
    EvidenceItem,
)
from prism.contracts.passage import EvidenceRelationship, SelectedPassage
from prism.contracts.product import ProductIdea
from prism.contracts.scenario import FailureStep, FailureTrajectory, ScenarioTree, TerminalOutcome
from prism.contracts.session import (
    AssumptionAction,
    AssumptionAuditEntry,
    PrismSession,
    SessionStatus,
)
from prism.investigator.engine import ReActInvestigator
from prism.memory.evidence_store import EvidenceStore
from prism.providers.base import BaseLLMProvider
from prism.providers.budgeted import BudgetedProvider
from prism.providers.mock import MockLLMProvider
from prism.simulator.critic import ReflexionCritic
from prism.synthesizer.report_builder import build_report
from prism.tools.base import BaseTool
from prism.tools.mock_search import MockSearchTool


class SessionStore:
    """Thread-safe SQLite storage for Human-in-the-Loop session persistence."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._lock = RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    product_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_product ON sessions(product_id);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status);")

    def save_session(self, session: PrismSession) -> None:
        """Atomically persist or update a session document."""
        with self._lock, self._conn as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO sessions (
                    session_id, product_id, status, created_at, updated_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session.session_id,
                    session.product.id,
                    session.status.value,
                    session.created_at.isoformat(),
                    session.updated_at.isoformat(),
                    session.model_dump_json(),
                ),
            )

    def get_session(self, session_id: str) -> PrismSession | None:
        """Fetch a session document by ID."""
        with self._lock:
            cursor = self._conn.execute(
                "SELECT payload_json FROM sessions WHERE session_id = ?",
                (session_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return PrismSession.model_validate_json(row["payload_json"])

    def list_sessions(self, limit: int = 50) -> list[PrismSession]:
        """List recently updated sessions."""
        with self._lock:
            cursor = self._conn.execute(
                "SELECT payload_json FROM sessions ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            )
            return [
                PrismSession.model_validate_json(row["payload_json"]) for row in cursor.fetchall()
            ]

    def delete_session(self, session_id: str) -> bool:
        """Delete a session document."""
        with self._lock, self._conn as conn:
            cursor = conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            return cursor.rowcount > 0

    def close(self) -> None:
        """Close database connection."""
        with self._lock:
            self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


class TargetedAssumptionPromptBatch(BaseModel):
    """Structured response container for targeted human-guided assumption generation."""

    assumptions: list[str] = Field(min_length=1)


class PrismSessionManager:
    """Orchestrates Human-in-the-Loop assumption curation and stress-test execution."""

    def __init__(
        self,
        store: SessionStore | None = None,
        provider: BaseLLMProvider | None = None,
        evidence_store: EvidenceStore | None = None,
        search_tool: BaseTool | None = None,
    ) -> None:
        self.store = store or SessionStore(":memory:")
        self.provider = provider or MockLLMProvider()
        self.evidence_store = evidence_store
        self.search_tool = search_tool

    def create_session(
        self,
        product: ProductIdea,
        initial_assumptions: Sequence[Assumption] | None = None,
        auto_extract: bool = True,
    ) -> PrismSession:
        """Start a new session, auto-extract baseline assumptions, and pause for human review."""
        session_id = f"session_{uuid4().hex[:12]}"
        now = datetime.now(UTC)
        assumptions: list[Assumption] = []
        audit_trail: list[AssumptionAuditEntry] = []

        if initial_assumptions:
            for asm in initial_assumptions:
                assumptions.append(asm)
                audit_trail.append(
                    AssumptionAuditEntry(
                        timestamp=now,
                        action=AssumptionAction.ADDED_BY_HUMAN,
                        assumption_id=asm.id,
                        details=f"Supplied initial assumption: {asm.statement}",
                    )
                )
        elif auto_extract:
            extractor = AssumptionExtractor(provider=self.provider, min_assumptions=3)
            extracted = extractor.extract(product)
            for asm in extracted:
                assumptions.append(asm)
                audit_trail.append(
                    AssumptionAuditEntry(
                        timestamp=now,
                        action=AssumptionAction.AUTO_EXTRACTED,
                        assumption_id=asm.id,
                        details=f"Auto-extracted [{asm.category.value}] [{asm.priority.value}]: {asm.statement}",
                    )
                )

        session = PrismSession(
            session_id=session_id,
            product=product,
            status=SessionStatus.DRAFT_ASSUMPTIONS,
            assumptions=tuple(assumptions),
            audit_trail=tuple(audit_trail),
            created_at=now,
            updated_at=now,
        )
        self.store.save_session(session)
        return session

    def add_assumption(
        self,
        session_id: str,
        statement: str,
        category: AssumptionCategory = AssumptionCategory.FUNCTIONALITY_EDGE_CASES,
        priority: AssumptionPriority = AssumptionPriority.HIGH,
    ) -> PrismSession:
        """Human-in-the-loop: manually inject a custom assumption."""
        session = self._require_session(session_id)
        clean_statement = statement.strip()
        if not clean_statement:
            raise ValueError("Assumption statement cannot be empty")

        now = datetime.now(UTC)
        asm_hash = hashlib.sha256(clean_statement.lower().encode()).hexdigest()[:8]
        asm_id = f"asm_user_{session.product.id[:10]}_{asm_hash}"

        new_asm = Assumption(
            id=asm_id,
            product_id=session.product.id,
            statement=clean_statement,
            category=category,
            criticality=priority,
            status=ValidationStatus.UNINVESTIGATED,
        )

        updated_assumptions = [*session.assumptions, new_asm]
        audit_entry = AssumptionAuditEntry(
            timestamp=now,
            action=AssumptionAction.ADDED_BY_HUMAN,
            assumption_id=asm_id,
            details=f"Human added custom assumption: '{clean_statement}' ({category.value}, {priority.value})",
        )

        updated_session = session.model_copy(
            update={
                "assumptions": tuple(updated_assumptions),
                "audit_trail": (*session.audit_trail, audit_entry),
                "updated_at": now,
            }
        )
        self.store.save_session(updated_session)
        return updated_session

    def update_assumption(
        self,
        session_id: str,
        assumption_id: str,
        statement: str | None = None,
        priority: AssumptionPriority | None = None,
        category: AssumptionCategory | None = None,
    ) -> PrismSession:
        """Human-in-the-loop: edit wording, priority, or category of an existing assumption."""
        session = self._require_session(session_id)
        found = False
        updated_assumptions: list[Assumption] = []
        now = datetime.now(UTC)
        changes: list[str] = []

        for asm in session.assumptions:
            if asm.id == assumption_id:
                found = True
                new_statement = statement.strip() if statement is not None else asm.statement
                new_priority = priority if priority is not None else asm.priority
                new_category = category if category is not None else asm.category

                if statement is not None and statement.strip() != asm.statement:
                    changes.append(f"statement -> '{new_statement}'")
                if priority is not None and priority != asm.priority:
                    changes.append(f"priority -> {new_priority.value}")
                if category is not None and category != asm.category:
                    changes.append(f"category -> {new_category.value}")

                updated_assumptions.append(
                    asm.model_copy(
                        update={
                            "statement": new_statement,
                            "criticality": new_priority,
                            "category": new_category,
                        }
                    )
                )
            else:
                updated_assumptions.append(asm)

        if not found:
            raise KeyError(f"Assumption '{assumption_id}' not found in session '{session_id}'")

        audit_entry = AssumptionAuditEntry(
            timestamp=now,
            action=AssumptionAction.UPDATED_BY_HUMAN,
            assumption_id=assumption_id,
            details=f"Human updated {', '.join(changes) if changes else 'no-op'}",
        )

        updated_session = session.model_copy(
            update={
                "assumptions": tuple(updated_assumptions),
                "audit_trail": (*session.audit_trail, audit_entry),
                "updated_at": now,
            }
        )
        self.store.save_session(updated_session)
        return updated_session

    def delete_assumption(
        self, session_id: str, assumption_id: str, reason: str | None = None
    ) -> PrismSession:
        """Human-in-the-loop: delete an assumption from the review set."""
        session = self._require_session(session_id)
        initial_len = len(session.assumptions)
        filtered = [asm for asm in session.assumptions if asm.id != assumption_id]

        if len(filtered) == initial_len:
            raise KeyError(f"Assumption '{assumption_id}' not found in session '{session_id}'")

        now = datetime.now(UTC)
        detail_msg = (
            f"Human deleted assumption '{assumption_id}': {reason.strip()}"
            if reason
            else f"Human deleted assumption '{assumption_id}'"
        )
        audit_entry = AssumptionAuditEntry(
            timestamp=now,
            action=AssumptionAction.DELETED_BY_HUMAN,
            assumption_id=assumption_id,
            details=detail_msg,
        )

        updated_session = session.model_copy(
            update={
                "assumptions": tuple(filtered),
                "audit_trail": (*session.audit_trail, audit_entry),
                "updated_at": now,
            }
        )
        self.store.save_session(updated_session)
        return updated_session

    def generate_targeted_assumptions(
        self,
        session_id: str,
        focus_topic: str,
        count: int = 3,
    ) -> PrismSession:
        """Human-in-the-loop: ask AI to extract assumptions focused on a specific human concern."""
        session = self._require_session(session_id)
        clean_focus = focus_topic.strip()
        if not clean_focus:
            raise ValueError("Targeted focus topic cannot be empty")

        now = datetime.now(UTC)
        prompt = (
            f"You are a failure-mode investigator. For the product '{session.product.name}' "
            f"({session.product.description}), extract {count} critical product assumptions "
            f"specifically focused on this angle/concern: '{clean_focus}'.\n"
            "Return assumptions that could fail and lead to severe customer friction or product failure."
        )

        batch = self.provider.generate_structured(
            prompt=prompt,
            response_model=AssumptionExtractionBatch,
            system_prompt="Extract concise, falsifiable product assumptions focused on the given concern.",
        )

        new_assumptions: list[Assumption] = []
        new_audits: list[AssumptionAuditEntry] = []
        existing_hashes = {
            hashlib.sha256(a.statement.lower().encode()).hexdigest()[:8]
            for a in session.assumptions
        }

        for item in batch.assumptions[:count]:
            statement = item.statement.strip()
            asm_hash = hashlib.sha256(statement.lower().encode()).hexdigest()[:8]
            if asm_hash in existing_hashes:
                continue
            existing_hashes.add(asm_hash)

            asm_id = f"asm_targeted_{session.product.id[:8]}_{asm_hash}"
            asm = Assumption(
                id=asm_id,
                product_id=session.product.id,
                statement=statement,
                category=item.category,
                criticality=item.criticality,
                status=ValidationStatus.UNINVESTIGATED,
            )
            new_assumptions.append(asm)
            new_audits.append(
                AssumptionAuditEntry(
                    timestamp=now,
                    action=AssumptionAction.TARGETED_GENERATION,
                    assumption_id=asm_id,
                    details=f"Targeted generation for '{clean_focus}': {statement} ({item.category.value})",
                )
            )

        updated_session = session.model_copy(
            update={
                "assumptions": (*session.assumptions, *new_assumptions),
                "audit_trail": (*session.audit_trail, *new_audits),
                "updated_at": now,
            }
        )
        self.store.save_session(updated_session)
        return updated_session

    def run_pipeline(
        self,
        session_id: str,
        budget: RunBudget | None = None,
    ) -> PrismSession:
        """Resume execution: take the human-approved assumptions and run the full stress-test pipeline."""
        session = self._require_session(session_id)
        if not session.assumptions:
            raise ValueError(f"Session '{session_id}' has no assumptions to stress-test")

        active_budget = budget or RunBudget(
            limits=BudgetLimits(max_model_calls=60, max_total_model_tokens=150000)
        )
        now = datetime.now(UTC)
        provider = (
            BudgetedProvider(self.provider, active_budget)
            if not isinstance(self.provider, MockLLMProvider)
            else self.provider
        )

        # Stage 1: Transition to INVESTIGATING
        session = session.model_copy(
            update={"status": SessionStatus.INVESTIGATING, "updated_at": now}
        )
        self.store.save_session(session)

        # Stage 2: Gather Evidence
        search_tool = self.search_tool or MockSearchTool([])
        if hasattr(search_tool, "budget"):
            search_tool.budget = active_budget

        evidence_items: list[EvidenceItem] = []
        passages: list[SelectedPassage] = []

        investigator = (
            ReActInvestigator(
                provider=provider,
                tools={search_tool.id: search_tool},
                evidence_store=self.evidence_store,
                budget=active_budget,
            )
            if not isinstance(provider, MockLLMProvider)
            else None
        )

        for asm in session.assumptions:
            if investigator is not None:
                inv_res = investigator.investigate(asm, session.product)
                evidence_items.extend(inv_res.harvested_evidence)
                passages.extend(inv_res.selected_passages)
            else:
                hits = search_tool.execute(query=asm.statement, num_results=1)
                evidence_items.extend(hits)
                for item in hits:
                    passages.append(
                        SelectedPassage(
                            passage_id=item.id,
                            source_url=item.source_reference,
                            title=item.title_or_context,
                            exact_text=item.content,
                            content_hash=item.source_fingerprint,
                            evidence_relationship=EvidenceRelationship.ANALOGOUS,
                        )
                    )

        # Stage 3: Transition to SIMULATING & Generate Trajectories
        session = session.model_copy(
            update={
                "status": SessionStatus.SIMULATING,
                "evidence_gathered": tuple(evidence_items),
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.save_session(session)

        trajectories: list[FailureTrajectory] = []
        for index, asm in enumerate(session.assumptions, start=1):
            t_id = f"{session.product.id}_traj_{index}"
            step1 = FailureStep(
                step_number=1,
                actor="User",
                event_description=f"Operates under unverified condition: {asm.statement}",
                direct_consequence="Operational boundary is violated during routine task",
                emotional_or_friction_impact="Initial confusion and friction",
            )
            step2 = FailureStep(
                step_number=2,
                actor=session.product.name,
                event_description="Safety mechanism or primary workflow halts unexpectedly",
                direct_consequence="Customer outcome is compromised",
                emotional_or_friction_impact="Severe trust erosion and product abandonment",
            )
            trajectories.append(
                FailureTrajectory(
                    id=t_id,
                    trigger_assumption_id=asm.id,
                    title=f"Failure mode: {asm.statement[:80]}",
                    terminal_outcome=TerminalOutcome.USER_CHURN_OR_DISUSE,
                    severity=0.75,
                    plausibility_score=0.6,
                    steps=(step1, step2),
                )
            )

        tree = ScenarioTree(
            root_product_id=session.product.id,
            trajectories=tuple(trajectories),
            total_branches_explored=len(trajectories),
        )

        # Stage 4: Reflexion Critic Audit
        critic_store = self.evidence_store or EvidenceStore(":memory:")
        if not self.evidence_store:
            critic_store.add_items(evidence_items)
        critic = ReflexionCritic(evidence_store=critic_store)
        critique = critic.audit_tree(tree)

        # Stage 5: Report Synthesis
        report = build_report(
            tree=tree,
            critique=critique,
            assumptions=session.assumptions,
            evidence=tuple(evidence_items),
            product_name=session.product.name,
        )

        completed_session = session.model_copy(
            update={
                "status": SessionStatus.COMPLETED,
                "report": report,
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.save_session(completed_session)
        return completed_session

    def _require_session(self, session_id: str) -> PrismSession:
        session = self.store.get_session(session_id)
        if session is None:
            raise KeyError(f"Session '{session_id}' not found")
        return session
