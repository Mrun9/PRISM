"""ReAct Evidence Investigator Engine executing iterative Think-Act-Observe loops."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from pydantic import Field

from prism.contracts.assumption import Assumption
from prism.contracts.base import PrismContract
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    GroundingAssessment,
)
from prism.contracts.product import ProductIdea
from prism.investigator.grounding import evaluate_grounding
from prism.memory.evidence_store import EvidenceStore
from prism.providers import BaseLLMProvider, get_provider
from prism.tools.base import BaseTool
from prism.tools.mock_search import MockSearchTool

logger = logging.getLogger(__name__)

HARD_CEILING_ITERATIONS = 6


class ReActDecision(PrismContract):
    """Next step decision emitted by the investigator LLM."""

    thought: str = Field(
        min_length=1,
        description="Reasoning on analog products, human behavioral tendencies, and evidence gaps",
    )
    tool_name: str = Field(
        default="web_search",
        min_length=1,
        description="Tool name to execute",
    )
    query: str = Field(
        min_length=1,
        description="Search query focused on consumer reviews, failure reports, or analog friction",
    )
    direction_intent: EvidenceDirection = Field(
        default=EvidenceDirection.SUPPORTS_VULNERABILITY,
        description="Target direction of evidence being sought",
    )
    is_conclusive: bool = Field(
        default=False,
        description="Set to true if current evidence is sufficient to conclude without further queries",
    )
    critique_summary: str | None = Field(
        default=None,
        description="Synthesis note explaining the empirical finding if conclusive",
    )


class InvestigationStep(PrismContract):
    """Record of a single Think-Act-Observe iteration."""

    iteration: int = Field(ge=1)
    thought: str
    tool_name: str
    query: str
    items_found: int = Field(ge=0)
    conclusive: bool
    error_message: str | None = None


class InvestigationResult(PrismContract):
    """Comprehensive deliverable produced by the ReAct investigation."""

    assumption: Assumption
    steps: tuple[InvestigationStep, ...] = Field(default_factory=tuple)
    harvested_evidence: tuple[EvidenceItem, ...] = Field(default_factory=tuple)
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
        max_concurrency: int = 4,
    ) -> None:
        self.provider = provider or get_provider()
        self.evidence_store = evidence_store
        # Clamp iterations to ensure deep research while respecting hard safety ceilings
        self.max_iterations = max(1, min(max_iterations, HARD_CEILING_ITERATIONS))
        self.max_concurrency = max(1, max_concurrency)

        if tools:
            self.tools = dict(tools)
        else:
            default_tool = MockSearchTool()
            self.tools = {default_tool.id: default_tool}

    def _is_evidence_sufficient(self, evidence: list[EvidenceItem]) -> bool:
        """Evaluate if collected evidence has sufficient independent high-relevance sources."""
        high_rel_sources = {
            e.source_fingerprint or e.id
            for e in evidence
            if e.relevance_score >= 0.85
        }
        return len(high_rel_sources) >= 2

    def investigate(self, assumption: Assumption, product: ProductIdea) -> InvestigationResult:
        """Run iterative ReAct investigation loop synchronously."""
        collected_evidence: list[EvidenceItem] = []
        steps: list[InvestigationStep] = []
        critique_summary = ""
        consecutive_tool_errors = 0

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

            # Validate tool existence
            if decision.tool_name not in self.tools:
                err_msg = (
                    f"Unknown tool '{decision.tool_name}'. Available tools: {list(self.tools.keys())}"
                )
                logger.warning(err_msg)
                consecutive_tool_errors += 1
                steps.append(
                    InvestigationStep(
                        iteration=iteration,
                        thought=decision.thought,
                        tool_name=decision.tool_name,
                        query=decision.query,
                        items_found=0,
                        conclusive=False,
                        error_message=err_msg,
                    )
                )
                if consecutive_tool_errors >= 3:
                    logger.error("Aborting ReAct loop: 3 consecutive tool dispatch failures.")
                    break
                continue

            tool = self.tools[decision.tool_name]
            raw_results: Any = []
            try:
                raw_results = tool.execute(query=decision.query, num_results=3)
                consecutive_tool_errors = 0
            except Exception as err:  # noqa: BLE001
                err_msg = f"Tool '{decision.tool_name}' failed on query '{decision.query}': {err}"
                logger.warning(err_msg)
                consecutive_tool_errors += 1
                steps.append(
                    InvestigationStep(
                        iteration=iteration,
                        thought=decision.thought,
                        tool_name=decision.tool_name,
                        query=decision.query,
                        items_found=0,
                        conclusive=False,
                        error_message=err_msg,
                    )
                )
                if consecutive_tool_errors >= 3:
                    logger.error("Aborting ReAct loop: 3 consecutive tool execution failures.")
                    break
                continue

            # Deduplicate incoming items against existing evidence by ID and fingerprint
            new_items: list[EvidenceItem] = []
            if isinstance(raw_results, list):
                for res in raw_results:
                    if isinstance(res, EvidenceItem):
                        already_present = any(
                            e.id == res.id
                            or (
                                bool(res.source_fingerprint)
                                and e.source_fingerprint == res.source_fingerprint
                            )
                            for e in collected_evidence
                        )
                        if not already_present:
                            new_items.append(res)
                            collected_evidence.append(res)

            # Persist to SQLite store safely if present
            if self.evidence_store and new_items:
                try:
                    self.evidence_store.add_items(new_items)
                except Exception as err:  # noqa: BLE001
                    logger.warning("Failed to persist evidence to store: %s", err)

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

            # If the model requested conclusive stop and we now have evidence, exit
            if decision.is_conclusive and collected_evidence:
                break

            # Early stopping guardrail: if sufficient independent high-relevance sources gathered
            if self._is_evidence_sufficient(collected_evidence):
                logger.info(
                    "Early stopping ReAct loop at iteration %d: sufficient empirical evidence found.",
                    iteration,
                )
                break

        # Grounding assessment and immutable status update
        assessment, updated_status, confidence = evaluate_grounding(
            assumption=assumption,
            evidence_items=collected_evidence,
            critique_notes=critique_summary,
        )

        final_assumption = assumption.model_copy(
            update={
                "status": updated_status,
                "confidence_score": confidence,
            }
        )

        return InvestigationResult(
            assumption=final_assumption,
            steps=tuple(steps),
            harvested_evidence=tuple(collected_evidence),
            assessment=assessment,
        )

    async def investigate_async(
        self, assumption: Assumption, product: ProductIdea
    ) -> InvestigationResult:
        """Run iterative ReAct investigation loop asynchronously."""
        collected_evidence: list[EvidenceItem] = []
        steps: list[InvestigationStep] = []
        critique_summary = ""
        consecutive_tool_errors = 0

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

            if decision.tool_name not in self.tools:
                err_msg = (
                    f"Unknown tool '{decision.tool_name}'. Available tools: {list(self.tools.keys())}"
                )
                logger.warning(err_msg)
                consecutive_tool_errors += 1
                steps.append(
                    InvestigationStep(
                        iteration=iteration,
                        thought=decision.thought,
                        tool_name=decision.tool_name,
                        query=decision.query,
                        items_found=0,
                        conclusive=False,
                        error_message=err_msg,
                    )
                )
                if consecutive_tool_errors >= 3:
                    logger.error("Aborting ReAct loop: 3 consecutive tool dispatch failures.")
                    break
                continue

            tool = self.tools[decision.tool_name]
            raw_results: Any = []
            try:
                raw_results = await tool.execute_async(query=decision.query, num_results=3)
                consecutive_tool_errors = 0
            except Exception as err:  # noqa: BLE001
                err_msg = f"Tool '{decision.tool_name}' failed on query '{decision.query}': {err}"
                logger.warning(err_msg)
                consecutive_tool_errors += 1
                steps.append(
                    InvestigationStep(
                        iteration=iteration,
                        thought=decision.thought,
                        tool_name=decision.tool_name,
                        query=decision.query,
                        items_found=0,
                        conclusive=False,
                        error_message=err_msg,
                    )
                )
                if consecutive_tool_errors >= 3:
                    logger.error("Aborting ReAct loop: 3 consecutive tool execution failures.")
                    break
                continue

            new_items: list[EvidenceItem] = []
            if isinstance(raw_results, list):
                for res in raw_results:
                    if isinstance(res, EvidenceItem):
                        already_present = any(
                            e.id == res.id
                            or (
                                bool(res.source_fingerprint)
                                and e.source_fingerprint == res.source_fingerprint
                            )
                            for e in collected_evidence
                        )
                        if not already_present:
                            new_items.append(res)
                            collected_evidence.append(res)

            if self.evidence_store and new_items:
                try:
                    await self.evidence_store.add_items_async(new_items)
                except Exception as err:  # noqa: BLE001
                    logger.warning("Failed to persist evidence to store: %s", err)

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

            if decision.is_conclusive and collected_evidence:
                break

            if self._is_evidence_sufficient(collected_evidence):
                logger.info(
                    "Early stopping ReAct loop at iteration %d: sufficient empirical evidence found.",
                    iteration,
                )
                break

        assessment, updated_status, confidence = evaluate_grounding(
            assumption=assumption,
            evidence_items=collected_evidence,
            critique_notes=critique_summary,
        )

        final_assumption = assumption.model_copy(
            update={
                "status": updated_status,
                "confidence_score": confidence,
            }
        )

        return InvestigationResult(
            assumption=final_assumption,
            steps=tuple(steps),
            harvested_evidence=tuple(collected_evidence),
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
        """Investigate a collection of assumptions asynchronously with bounded concurrency."""
        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def _bounded_investigate(a: Assumption) -> InvestigationResult:
            async with semaphore:
                return await self.investigate_async(a, product)

        return list(await asyncio.gather(*[_bounded_investigate(a) for a in assumptions]))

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
