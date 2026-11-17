"""Deterministic Mock LLM Provider for offline testing and fast BDD execution."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
    GroundingAssessment,
    GroundingLevel,
)
from prism.contracts.product import FeatureSpec, Persona, ProductIdea
from prism.providers.base import BaseLLMProvider

T = TypeVar("T", bound=BaseModel)


class MissingMockResponseError(RuntimeError):
    """Raised when MockLLMProvider receives a call with no queued response or registered factory."""


class MockLLMProvider(BaseLLMProvider):
    """Deterministic mock provider that avoids API calls and returns predefined or factory objects."""

    def __init__(
        self,
        canned_text: list[str] | str | None = None,
        canned_structured: list[BaseModel] | BaseModel | None = None,
    ) -> None:
        self.calls: list[dict[str, Any]] = []
        self._factories: dict[type[BaseModel], Callable[[], BaseModel]] = {}

        if isinstance(canned_text, str):
            self._text_queue: list[str] = [canned_text]
        elif isinstance(canned_text, list):
            self._text_queue = list(canned_text)
        else:
            self._text_queue = []

        if isinstance(canned_structured, BaseModel):
            self._structured_queue: list[BaseModel] = [canned_structured]
        elif isinstance(canned_structured, list):
            self._structured_queue = list(canned_structured)
        else:
            self._structured_queue = []

        self._register_default_factories()

    def _register_default_factories(self) -> None:
        """Register default factories for standard PRISM domain contracts."""
        self.register_factory(
            Persona,
            lambda: Persona(
                id="mock_persona",
                name="Mock Persona",
                role_or_context="Default testing context",
                friction_tolerance=0.5,
                behavioral_tendencies=("Default habit",),
            ),
        )
        self.register_factory(
            FeatureSpec,
            lambda: FeatureSpec(
                id="mock_feature",
                name="Mock Feature",
                description="Default feature spec",
                critical_dependencies=(),
            ),
        )
        self.register_factory(
            ProductIdea,
            lambda: ProductIdea(
                id="mock_product",
                name="Mock Product",
                one_liner="Mock product pitch",
                description="Mock product description",
                target_personas=(),
                features=(),
            ),
        )
        self.register_factory(
            Assumption,
            lambda: Assumption(
                id="mock_asm",
                product_id="mock_prod",
                category=AssumptionCategory.USER_BEHAVIOR,
                statement="Users will tolerate minimal friction.",
                criticality=AssumptionPriority.HIGH,
                status=ValidationStatus.UNINVESTIGATED,
            ),
        )
        self.register_factory(
            EvidenceItem,
            lambda: EvidenceItem(
                id="mock_ev",
                source_type=EvidenceSourceType.WEB_SEARCH,
                source_reference="synthetic://evidence",
                title_or_context="Synthetic Context",
                content="Synthetic observation content.",
                relevance_score=0.85,
                direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
                harvested_at=datetime.now(UTC),
            ),
        )
        self.register_factory(
            GroundingAssessment,
            lambda: GroundingAssessment(
                subject_id="mock_subject",
                evidence_items=(),
                grounding_level=GroundingLevel.NO_EVIDENCE_FOUND,
                critique_notes="Default mock critique notes.",
            ),
        )
        try:
            from prism.investigator.engine import ReActDecision

            self.register_factory(
                ReActDecision,
                lambda: ReActDecision(
                    thought="Default synthetic ReAct investigation step.",
                    tool_name="web_search",
                    query="synthetic analog friction query",
                    direction_intent=EvidenceDirection.SUPPORTS_VULNERABILITY,
                    is_conclusive=True,
                    critique_summary="Default synthetic critique summary.",
                ),
            )
        except ImportError:
            pass

        try:
            from prism.assumption_engine.extractor import (
                AssumptionExtractionBatch,
                RawAssumptionItem,
            )

            self.register_factory(
                AssumptionExtractionBatch,
                lambda: AssumptionExtractionBatch(
                    assumptions=[
                        RawAssumptionItem(
                            category=AssumptionCategory.USER_BEHAVIOR,
                            statement="Users will clean and maintain the device regularly without supervision.",
                            criticality=AssumptionPriority.HIGH,
                        ),
                        RawAssumptionItem(
                            category=AssumptionCategory.FUNCTIONALITY_EDGE_CASES,
                            statement="The hardware mechanism will not jam under typical dust or moisture conditions.",
                            criticality=AssumptionPriority.HIGH,
                        ),
                        RawAssumptionItem(
                            category=AssumptionCategory.TRUST_AND_PERCEPTION,
                            statement="Users will trust automated alerts without needing physical confirmation.",
                            criticality=AssumptionPriority.MEDIUM,
                        ),
                    ]
                ),
            )
        except ImportError:
            pass

    def register_factory(self, model_cls: type[T], factory: Callable[[], T]) -> None:
        """Register a factory for a given response model type."""
        self._factories[model_cls] = factory

    def queue_text(self, text: str) -> None:
        """Enqueue a canned text response."""
        self._text_queue.append(text)

    def queue_structured(self, item: BaseModel) -> None:
        """Enqueue a canned structured Pydantic object."""
        self._structured_queue.append(item)

    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        self.calls.append(
            {
                "method": "generate_text",
                "prompt": prompt,
                "system_prompt": system_prompt,
                "model": model,
                "temperature": temperature,
                "kwargs": kwargs,
            }
        )
        if self._text_queue:
            return self._text_queue.pop(0)
        return f"Mock response for prompt: {prompt[:30]}..."

    async def generate_text_async(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        return self.generate_text(
            prompt=prompt,
            system_prompt=system_prompt,
            model=model,
            temperature=temperature,
            **kwargs,
        )

    def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        **kwargs: Any,
    ) -> T:
        self.calls.append(
            {
                "method": "generate_structured",
                "prompt": prompt,
                "response_model": response_model.__name__,
                "system_prompt": system_prompt,
                "model": model,
                "temperature": temperature,
                "kwargs": kwargs,
            }
        )
        if self._structured_queue:
            item = self._structured_queue.pop(0)
            if isinstance(item, response_model):
                return item
            if isinstance(item, dict):
                return response_model.model_validate(item)

        if response_model in self._factories:
            result = self._factories[response_model]()
            if isinstance(result, response_model):
                return result

        try:
            return response_model.model_validate({})
        except (ValidationError, TypeError):
            raise MissingMockResponseError(
                f"No canned response or registered factory for model '{response_model.__name__}'. "
                f"Register one using provider.register_factory({response_model.__name__}, ...) "
                f"or queue a response with provider.queue_structured(...)."
            )

    async def generate_structured_async(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        **kwargs: Any,
    ) -> T:
        return self.generate_structured(
            prompt=prompt,
            response_model=response_model,
            system_prompt=system_prompt,
            model=model,
            temperature=temperature,
            **kwargs,
        )
