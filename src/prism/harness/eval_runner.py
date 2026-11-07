"""Benchmark and Evaluation Harness for PRISM.

Loads reference products from resources/sample_products.json and verifies that
pipeline stages adhere to data contracts and produce grounded results.
"""

import json
from pathlib import Path

from pydantic import BaseModel, Field

from prism.contracts.product import ProductIdea


class EvaluationResult(BaseModel):
    """Metrics tracking execution quality and token efficiency."""

    product_id: str
    contracts_valid: bool
    assumptions_count: int = Field(default=0)
    grounded_evidence_count: int = Field(default=0)
    scenarios_count: int = Field(default=0)
    grounding_rate: float = Field(default=0.0)
    estimated_tokens_used: int = Field(default=0)


class BenchmarkHarness:
    """Orchestrates test executions across benchmark product cases."""

    def __init__(self, sample_products_path: str | Path | None = None) -> None:
        if sample_products_path is None:
            # Default to resources/sample_products.json relative to repository root
            sample_products_path = (
                Path(__file__).resolve().parents[3] / "resources" / "sample_products.json"
            )
        self.sample_products_path = Path(sample_products_path)

    def load_benchmark_products(self) -> list[ProductIdea]:
        """Loads and parses benchmark products into verified ProductIdea contracts."""
        if not self.sample_products_path.exists():
            return []

        with open(self.sample_products_path, encoding="utf-8") as f:
            data = json.load(f)

        raw_list = data.get("benchmark_products", [])
        return [ProductIdea.model_validate(item) for item in raw_list]
