"""Unit tests for PRISM Harness Engineering and Context Compactor."""

from prism.harness.context_compactor import ContextCompactor
from prism.harness.eval_runner import BenchmarkHarness


def test_semantic_handoff_note_creation():
    note = ContextCompactor.create_handoff(
        milestone="Sprint 0 - Scaffolding & Harness",
        active_task_id="TASK-0.4",
        established_facts=["Contracts defined in Pydantic v2", "Git working tree clean"],
        modified_files=["src/prism/contracts/product.py", "STATE.md"],
        next_task_id="TASK-1.1",
        verification_command=".venv/bin/pytest tests/unit/",
    )

    assert note.milestone == "Sprint 0 - Scaffolding & Harness"
    assert note.active_task_id == "TASK-0.4"
    assert len(note.established_facts) == 2
    assert "TASK-1.1" in note.next_task_id

    md = note.to_markdown()
    assert "PRISM Session State & Handoff Manifest" in md
    assert "TASK-1.1" in md
    assert ".venv/bin/pytest" in md


def test_token_reduction_calculation():
    # 20,000 characters of raw trace (~5000 tokens) compacted to 800 characters (~200 tokens)
    savings = ContextCompactor.estimate_token_reduction(raw_chars=20000, compacted_chars=800)

    assert savings["estimated_raw_tokens"] == 5000.0
    assert savings["compacted_tokens"] == 200.0
    assert savings["tokens_saved"] == 4800.0
    assert savings["reduction_percentage"] == 96.0


def test_benchmark_harness_loader():
    harness = BenchmarkHarness()
    products = harness.load_benchmark_products()

    assert len(products) >= 2
    product_names = [p.name for p in products]
    assert any("Campus Laundry" in name for name in product_names)
    assert any("Smart Belongings" in name for name in product_names)

    # Verify first product features and personas adhere to contracts
    laundry = next(p for p in products if "Campus Laundry" in p.name)
    assert len(laundry.target_personas) == 1
    assert laundry.target_personas[0].friction_tolerance == 0.35
    assert len(laundry.features) == 2
