"""Human-Centered Assumption Extraction Engine with adaptive systemic backfill."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence

from pydantic import BaseModel, Field

from prism.assumption_engine.dedup import deduplicate_assumptions
from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)
from prism.contracts.product import ProductIdea
from prism.providers import BaseLLMProvider, get_provider

logger = logging.getLogger(__name__)


class RawAssumptionItem(BaseModel):
    """Raw assumption extracted from LLM prompt before contract normalization."""

    category: AssumptionCategory
    statement: str
    criticality: AssumptionPriority = AssumptionPriority.HIGH
    related_features: list[str] = Field(default_factory=list)
    rationale: str | None = None


class AssumptionExtractionBatch(BaseModel):
    """Container for batch assumption extraction."""

    assumptions: list[RawAssumptionItem] = Field(default_factory=list)


HUMAN_CENTERED_SYSTEM_PROMPT = """You are PRISM's Human-Centered Risk Decomposer.
Your goal is to uncover fragile latent assumptions about REAL HUMAN BEHAVIOR, TRUST, and PHYSICAL FRICTION.

CORE PRINCIPLES:
1. Ground your reasoning in the user's lived reality (physical effort, fatigue, impatience, multi-tasking, coping workarounds).
2. Look for asymmetric trust decay: expectations vs. reality, false alarms, and wasted trips.
3. PERMIT HONEST SCARCITY: Only identify assumptions representing authentic, non-trivial vulnerabilities. Do NOT invent filler, generic, or trivial assumptions to pad the count. If only 2 genuine vulnerabilities exist, return only 2.
4. Link each assumption to at least one declared feature or persona dependency.
"""

SYSTEMIC_GAP_SYSTEM_PROMPT = """You are PRISM's Systemic & Operational Gap Auditor.
Your goal is to inspect whether unaddressed INFRASTRUCTURE, SENSOR/HARDWARE LIMITATIONS, or PRICING/COMPETITIVE risks exist.

CRITICAL INSTRUCTIONS:
1. Review the existing human-centered assumptions already uncovered.
2. Only identify genuine systemic, mechanical, or operational gaps that have NOT yet been covered.
3. PERMIT HONEST SCARCITY: If no major operational gaps exist, return an empty list []. Do NOT generate redundant or trivial statements.
"""


class AssumptionExtractor:
    """Extracts prioritized, deduplicated assumptions with human-centered priority and adaptive backfill."""

    def __init__(
        self,
        provider: BaseLLMProvider | None = None,
        min_assumptions: int = 4,
        similarity_threshold: float = 0.55,
    ) -> None:
        if min_assumptions < 0:
            raise ValueError(f"min_assumptions cannot be negative, got {min_assumptions}")
        if not 0.0 <= similarity_threshold <= 1.0:
            raise ValueError(
                f"similarity_threshold must be between 0.0 and 1.0, got {similarity_threshold}"
            )

        self.provider = provider or get_provider()
        self.min_assumptions = min_assumptions
        self.similarity_threshold = similarity_threshold

    def extract(self, product: ProductIdea) -> list[Assumption]:
        """Synchronously extract deduplicated assumptions using adaptive Option A -> Option B."""
        run_id = uuid.uuid4().hex[:8]

        # --- Pass 1: Human-Centered Friction (Option A) ---
        sys_prompt_a = HUMAN_CENTERED_SYSTEM_PROMPT
        user_prompt_a = self._format_human_centered_prompt(product)

        batch_a = self.provider.generate_structured(
            prompt=user_prompt_a,
            response_model=AssumptionExtractionBatch,
            system_prompt=sys_prompt_a,
        )

        assumptions_a = self._raw_to_assumptions(
            batch_a.assumptions, product.id, run_id=run_id, prefix="h"
        )
        deduped = deduplicate_assumptions(assumptions_a, self.similarity_threshold)

        # --- Adaptive Check: Is backfill warranted? ---
        needs_backfill = len(deduped) < self.min_assumptions
        has_hardware_or_ops = any(
            f.critical_dependencies for f in product.features
        ) or bool(product.operational_context)

        if needs_backfill and has_hardware_or_ops:
            logger.info(
                "Pass 1 yielded %d assumptions (< min %d); triggering Option B systemic gap audit.",
                len(deduped),
                self.min_assumptions,
            )
            sys_prompt_b = SYSTEMIC_GAP_SYSTEM_PROMPT
            user_prompt_b = self._format_systemic_gap_prompt(product, deduped)

            batch_b = self.provider.generate_structured(
                prompt=user_prompt_b,
                response_model=AssumptionExtractionBatch,
                system_prompt=sys_prompt_b,
            )
            assumptions_b = self._raw_to_assumptions(
                batch_b.assumptions, product.id, run_id=run_id, prefix="s"
            )
            combined = deduped + assumptions_b
            deduped = deduplicate_assumptions(combined, self.similarity_threshold)

        return deduped

    async def extract_async(self, product: ProductIdea) -> list[Assumption]:
        """Asynchronously extract deduplicated assumptions using adaptive Option A -> Option B."""
        run_id = uuid.uuid4().hex[:8]
        sys_prompt_a = HUMAN_CENTERED_SYSTEM_PROMPT
        user_prompt_a = self._format_human_centered_prompt(product)

        batch_a = await self.provider.generate_structured_async(
            prompt=user_prompt_a,
            response_model=AssumptionExtractionBatch,
            system_prompt=sys_prompt_a,
        )

        assumptions_a = self._raw_to_assumptions(
            batch_a.assumptions, product.id, run_id=run_id, prefix="h"
        )
        deduped = deduplicate_assumptions(assumptions_a, self.similarity_threshold)

        needs_backfill = len(deduped) < self.min_assumptions
        has_hardware_or_ops = any(
            f.critical_dependencies for f in product.features
        ) or bool(product.operational_context)

        if needs_backfill and has_hardware_or_ops:
            sys_prompt_b = SYSTEMIC_GAP_SYSTEM_PROMPT
            user_prompt_b = self._format_systemic_gap_prompt(product, deduped)

            batch_b = await self.provider.generate_structured_async(
                prompt=user_prompt_b,
                response_model=AssumptionExtractionBatch,
                system_prompt=sys_prompt_b,
            )
            assumptions_b = self._raw_to_assumptions(
                batch_b.assumptions, product.id, run_id=run_id, prefix="s"
            )
            combined = deduped + assumptions_b
            deduped = deduplicate_assumptions(combined, self.similarity_threshold)

        return deduped

    def _format_human_centered_prompt(self, product: ProductIdea) -> str:
        personas_str = "\n".join(
            f"- {p.name} (Friction Tolerance: {p.friction_tolerance}): {p.role_or_context}. "
            f"Habits: {', '.join(p.behavioral_tendencies)}"
            for p in product.target_personas
        )
        features_str = "\n".join(
            f"- {f.name} ({f.id}): {f.description}. Relies on: {', '.join(f.critical_dependencies)}"
            for f in product.features
        )

        return (
            f"Product Idea: {product.name}\n"
            f"Summary: {product.one_liner}\n"
            f"Description: {product.description}\n"
            f"Operational Context: {product.operational_context or 'None specified'}\n\n"
            f"Target Personas:\n{personas_str}\n\n"
            f"Features:\n{features_str}\n\n"
            f"Identify latent assumptions where user behavior, physical effort, trust collapse, "
            f"or cognitive friction could cause failure or abandonment."
        )

    def _format_systemic_gap_prompt(
        self, product: ProductIdea, existing: Sequence[Assumption]
    ) -> str:
        existing_str = "\n".join(f"- [{a.category.value}] {a.statement}" for a in existing)
        features_str = "\n".join(
            f"- {f.name} (Dependencies: {', '.join(f.critical_dependencies)})"
            for f in product.features
        )

        return (
            f"Product: {product.name}\n"
            f"Features & Dependencies:\n{features_str}\n"
            f"Environment / Context: {product.operational_context}\n\n"
            f"Already identified human-centered assumptions:\n{existing_str}\n\n"
            f"Inspect whether any critical SYSTEMIC, SENSOR, NETWORK, or OPERATIONAL assumptions "
            f"are missing. If none exist, return an empty list."
        )

    @staticmethod
    def _raw_to_assumptions(
        raw_items: Sequence[RawAssumptionItem],
        product_id: str,
        run_id: str,
        prefix: str,
    ) -> list[Assumption]:
        results: list[Assumption] = []
        for idx, item in enumerate(raw_items, start=1):
            stmt = item.statement.strip()
            if len(stmt) < 5:
                continue
            results.append(
                Assumption(
                    id=f"asm_{product_id}_{run_id}_{prefix}_{idx}",
                    product_id=product_id,
                    category=item.category,
                    statement=stmt,
                    criticality=item.criticality,
                    status=ValidationStatus.UNINVESTIGATED,
                    related_features=tuple(item.related_features),
                )
            )
        return results
