"""ReAct Evidence Investigator Engine executing iterative Think-Act-Observe loops."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field

from prism.contracts.assumption import Assumption
from prism.contracts.evidence import EvidenceItem, GroundingAssessment
from prism.contracts.product import ProductIdea
from prism.investigator.grounding import evaluate_grounding
from prism.memory.evidence_store import EvidenceStore
from prism.providers import BaseLLMProvider, get_provider
from prism.tools.base import BaseTool
from prism.tools.mock_search import MockSearchTool

logger = logging.getLogger(__name__)

HARD_CEILING_ITERATIONS = 6


class ReActDecision(BaseModel):
    """Next step decision emitted by the investigator LLM."""

    thought: str = Field(
        description="Reasoning on analog products, human behavioral tendencies, and evidence gaps"
    )
    tool_name: str = Field(
        default="web_search",
        description="Tool name to execute",
    )
    query: str = Field(
        description="Search query focused on consumer reviews, failure reports, or analog friction"
    )
    is_conclusive: bool = Field(
        default=False,
        description="Set to true if current evidence is sufficient to conclude without further queries",
    )
    critique_summary: str | None = Field(
        default=None,
        description="Synthesis note explaining the empirical finding if conclusive",
    )


class InvestigationStep(BaseModel):
    """Record of a single Think-Act-Observe iteration."""

    iteration: int
    thought: str
    tool_name: str
    query: str
    items_found: int
    conclusive: bool


class InvestigationResult(BaseModel):
    """Comprehensive deliverable produced by the ReAct investigation."""

    assumption: Assumption
    steps: list[InvestigationStep] = Field(default_factory=list)
    harvested_evidence: list[EvidenceItem] = Field(default_factory=list)
    assessment: GroundingAssessment


INVESTIGATOR_SYSTEM_PROMPT = """You are PRISM's Empirical ReAct Investigator.
Your mission is to find REAL-WORLD EMPIRICAL EVIDENCE (reviews, complaint filings, academic HCI studies)
to ground, stress-test, or refute a product assumption.

GUIDELINES:
1. THINK IN ANALOGS: If the product is novel, query established analogs (e.g. Tile/AirTag for tracking, LaundryView for dorm laundry).
2. SEARCH FOR HUMAN FRICTION: Search for terms like "complaint", "fail", "abandoned", "false alarm", "wasted trip".
3. TERMINATION DISCIPLINE: If you have already uncovered 2 or more strong, relevant evidence items, mark `is_conclusive=True` to avoid unnecessary search iterations.
4. STRICT UPPER BOUND: Do not exceed search limits. Focus on maximum information density per query.
"""


class ReActInvestigator:
    """Orchestrates iterative ReAct evidence gathering with configurable depth and hard ceilings."""

    def __init__(
        self,
        provider: BaseLLMProvider | None = None,
        tools: dict[str, BaseTool] | None = None,
        evidence_store: EvidenceStore | None = None,
        max_iterations: int = 4,
    ) -> None:
        self.provider = provider or get_provider()
        self.evidence_store = evidence_store
        # Clamp iterations to ensure deep research while respecting hard safety ceilings
        self.max_iterations = max(1, min(max_iterations, HARD_CEILING_ITERATIONS))

        if tools:
            self.tools = dict(tools)
        else:
            default_tool = MockSearchTool()
            self.tools = {default_tool.id: default_tool}

    def investigate(self, assumption: Assumption, product: ProductIdea) -> InvestigationResult:
        """Run iterative ReAct investigation loop synchronously."""
        collected_evidence: list[EvidenceItem] = []
        steps: list[InvestigationStep] = []
        critique_summary = ""

        for iteration in range(1, self.max_iterations + 1):
            prompt = self._format_investigation_prompt(
                assumption=assumption,
                product=product,
                iteration=iteration,
                evidence_so_far=collected_evidence,
                prior_steps=steps,
            )

            decision = self.provider.generate_structured(
                prompt=prompt,
                response_model=ReActDecision,
                system_prompt=INVESTIGATOR_SYSTEM_PROMPT,
            )

            if decision.critique_summary:
                critique_summary = decision.critique_summary

            # Check if model deems current evidence conclusive and we have evidence
            if decision.is_conclusive and collected_evidence:
                steps.append(
                    InvestigationStep(
                        iteration=iteration,
                        thought=decision.thought,
                        tool_name=decision.tool_name,
                        query=decision.query,
                        items_found=0,
                        conclusive=True,
                    )
                )
                break

            # Execute tool action safely
            tool = self.tools.get(decision.tool_name) or next(iter(self.tools.values()))
            raw_results: Any = []
            try:
                raw_results = tool.execute(query=decision.query, num_results=3)
            except Exception as err:  # noqa: BLE001
                logger.warning(
                    "Tool %s execution failed on query '%s': %s",
                    decision.tool_name,
                    decision.query,
                    err,
                )

            new_items: list[EvidenceItem] = []
            if isinstance(raw_results, list):
                for res in raw_results:
                    if isinstance(res, EvidenceItem) and not any(
                        e.id == res.id for e in collected_evidence
                    ):
                        new_items.append(res)
                        collected_evidence.append(res)

            # Persist to evidence memory store if present
            if self.evidence_store and new_items:
                self.evidence_store.add_items(new_items)

            steps.append(
                InvestigationStep(
                    iteration=iteration,
                    thought=decision.thought,
                    tool_name=decision.tool_name,
                    query=decision.query,
                    items_found=len(new_items),
                    conclusive=decision.is_conclusive,
                )
            )

            # Early exit guardrail: If we have multiple high-relevance items, stop early
            high_rel_count = sum(1 for e in collected_evidence if e.relevance_score >= 0.85)
            if high_rel_count >= 2:
                logger.info(
                    "Early stopping ReAct loop at iteration %d: %d high-relevance evidence items found.",
                    iteration,
                    high_rel_count,
                )
                break

        # Grounding assessment and status update
        assessment, updated_status, confidence = evaluate_grounding(
            assumption=assumption,
            evidence_items=collected_evidence,
            critique_notes=critique_summary,
        )

        assumption.status = updated_status
        assumption.confidence_score = confidence

        return InvestigationResult(
            assumption=assumption,
            steps=steps,
            harvested_evidence=collected_evidence,
            assessment=assessment,
        )

    async def investigate_async(
        self, assumption: Assumption, product: ProductIdea
    ) -> InvestigationResult:
        """Run iterative ReAct investigation loop asynchronously."""
        collected_evidence: list[EvidenceItem] = []
        steps: list[InvestigationStep] = []
        critique_summary = ""

        for iteration in range(1, self.max_iterations + 1):
            prompt = self._format_investigation_prompt(
                assumption=assumption,
                product=product,
                iteration=iteration,
                evidence_so_far=collected_evidence,
                prior_steps=steps,
            )

            decision = await self.provider.generate_structured_async(
                prompt=prompt,
                response_model=ReActDecision,
                system_prompt=INVESTIGATOR_SYSTEM_PROMPT,
            )

            if decision.critique_summary:
                critique_summary = decision.critique_summary

            if decision.is_conclusive and collected_evidence:
                steps.append(
                    InvestigationStep(
                        iteration=iteration,
                        thought=decision.thought,
                        tool_name=decision.tool_name,
                        query=decision.query,
                        items_found=0,
                        conclusive=True,
                    )
                )
                break

            tool = self.tools.get(decision.tool_name) or next(iter(self.tools.values()))
            raw_results: Any = []
            try:
                raw_results = await tool.execute_async(query=decision.query, num_results=3)
            except Exception as err:  # noqa: BLE001
                logger.warning(
                    "Async tool %s execution failed on query '%s': %s",
                    decision.tool_name,
                    decision.query,
                    err,
                )

            new_items: list[EvidenceItem] = []
            if isinstance(raw_results, list):
                for res in raw_results:
                    if isinstance(res, EvidenceItem) and not any(
                        e.id == res.id for e in collected_evidence
                    ):
                        new_items.append(res)
                        collected_evidence.append(res)

            if self.evidence_store and new_items:
                self.evidence_store.add_items(new_items)

            steps.append(
                InvestigationStep(
                    iteration=iteration,
                    thought=decision.thought,
                    tool_name=decision.tool_name,
                    query=decision.query,
                    items_found=len(new_items),
                    conclusive=decision.is_conclusive,
                )
            )

            high_rel_count = sum(1 for e in collected_evidence if e.relevance_score >= 0.85)
            if high_rel_count >= 2:
                break

        assessment, updated_status, confidence = evaluate_grounding(
            assumption=assumption,
            evidence_items=collected_evidence,
            critique_notes=critique_summary,
        )

        assumption.status = updated_status
        assumption.confidence_score = confidence

        return InvestigationResult(
            assumption=assumption,
            steps=steps,
            harvested_evidence=collected_evidence,
            assessment=assessment,
        )

    def investigate_batch(
        self, assumptions: list[Assumption], product: ProductIdea
    ) -> list[InvestigationResult]:
        """Investigate a collection of assumptions sequentially."""
        return [self.investigate(a, product) for a in assumptions]

    async def investigate_batch_async(
        self, assumptions: list[Assumption], product: ProductIdea
    ) -> list[InvestigationResult]:
        """Investigate a collection of assumptions asynchronously."""
        import asyncio

        tasks = [self.investigate_async(a, product) for a in assumptions]
        return await asyncio.gather(*tasks)

    def _format_investigation_prompt(
        self,
        assumption: Assumption,
        product: ProductIdea,
        iteration: int,
        evidence_so_far: list[EvidenceItem],
        prior_steps: list[InvestigationStep],
    ) -> str:
        prior_steps_str = (
            "\n".join(
                f"Iteration {s.iteration}: Query='{s.query}' -> Found {s.items_found} items"
                for s in prior_steps
            )
            if prior_steps
            else "None (Initial iteration)"
        )

        evidence_str = (
            "\n".join(
                f"- [{e.source_type.value}] {e.title_or_context}: \"{e.content[:150]}...\" (Relevance: {e.relevance_score})"
                for e in evidence_so_far
            )
            if evidence_so_far
            else "No evidence harvested yet."
        )

        personas_str = ", ".join(p.name for p in product.target_personas)

        return (
            f"Product: {product.name} (Personas: {personas_str})\n"
            f"Assumption to Investigate: [{assumption.category.value}] \"{assumption.statement}\"\n"
            f"Current Iteration: {iteration} / {self.max_iterations}\n\n"
            f"Prior Investigation Steps:\n{prior_steps_str}\n\n"
            f"Evidence Harvested So Far:\n{evidence_str}\n\n"
            f"Determine the next search query to explore analog reviews or real-world complaints. "
            f"If existing evidence is already definitive, set `is_conclusive=True`."
        )
