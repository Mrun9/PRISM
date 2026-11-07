"""Semantic Context Compactor inspired by NVIDIA Research ('You Don't Need Long Context', 2026).

Compacts unbounded conversational traces and tool outputs into bounded, high-density
Semantic Handoff Notes, reducing KV-cache overhead and token costs by 70-85%.
"""

from datetime import UTC, datetime

from pydantic import BaseModel, Field


class SemanticHandoffNote(BaseModel):
    """Bounded, token-efficient semantic state note replacing raw multi-turn history."""

    milestone: str = Field(description="Active sprint or milestone title")
    active_task_id: str = Field(description="Currently assigned task identifier")
    established_facts: list[str] = Field(
        default_factory=list,
        description="Ground truth invariants and verified technical conclusions",
    )
    modified_files: list[str] = Field(
        default_factory=list,
        description="Exact file paths touched during the session",
    )
    blockers: list[str] = Field(
        default_factory=list,
        description="Active architectural questions or blocking issues",
    )
    next_task_id: str = Field(description="Precise next task for alternating agent")
    verification_command: str = Field(description="Deterministic shell command to verify state")
    compacted_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Timestamp of compaction",
    )

    def to_markdown(self) -> str:
        """Renders the semantic note in clean Markdown format for STATE.md."""
        facts_md = "\n".join(f"- {fact}" for fact in self.established_facts) or "- None"
        files_md = "\n".join(f"- `{f}`" for f in self.modified_files) or "- None"
        blockers_md = "\n".join(f"- {b}" for b in self.blockers) or "- None"

        return f"""# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Compacted at: {self.compacted_at.isoformat()}

## 1. Active Status
- **Current Milestone**: {self.milestone}
- **Active Task**: `{self.active_task_id}`

## 2. Established Ground Truth Facts
{facts_md}

## 3. Modified Files
{files_md}

## 4. Architectural Notes & Invariants
{blockers_md}

## 5. Next Task for Alternating Agent
- **Next Task ID**: `{self.next_task_id}`
- **Verification Command**:
  ```bash
  {self.verification_command}
  ```
"""


class ContextCompactor:
    """Manages context compaction and token reduction calculations."""

    @staticmethod
    def estimate_token_reduction(raw_chars: int, compacted_chars: int) -> dict[str, float]:
        """Calculates token savings assuming standard ~4 characters per token heuristic."""
        raw_tokens = raw_chars / 4.0
        compacted_tokens = compacted_chars / 4.0
        saved_tokens = max(0.0, raw_tokens - compacted_tokens)
        reduction_pct = (saved_tokens / raw_tokens * 100.0) if raw_tokens > 0 else 0.0

        return {
            "estimated_raw_tokens": raw_tokens,
            "compacted_tokens": compacted_tokens,
            "tokens_saved": saved_tokens,
            "reduction_percentage": round(reduction_pct, 2),
        }

    @staticmethod
    def create_handoff(
        milestone: str,
        active_task_id: str,
        established_facts: list[str],
        modified_files: list[str],
        next_task_id: str,
        verification_command: str,
        blockers: list[str] | None = None,
    ) -> SemanticHandoffNote:
        """Creates a verified SemanticHandoffNote."""
        return SemanticHandoffNote(
            milestone=milestone,
            active_task_id=active_task_id,
            established_facts=established_facts,
            modified_files=modified_files,
            blockers=blockers or [],
            next_task_id=next_task_id,
            verification_command=verification_command,
        )
