# PRISM Domain Contracts & Invariants

All modules communicate via strictly typed Pydantic models in `src/prism/contracts/`. This document is the immutable reference across development sessions.

---

## 1. Product & Persona (`product.py`)
- `ProductIdea`: Top-level input specification (`id`, `name`, `one_liner`, `description`, `target_personas`, `features`, `operational_context`).
- `FeatureSpec`: Individual features with explicit `critical_dependencies`.
- `Persona`: Target user persona with bounded `friction_tolerance` ($[0.0, 1.0]$).
- `MAX_TARGET_PERSONAS`: Constrained to a maximum of 10 target personas per product.

## 2. Assumption Taxonomy (`assumption.py`)
- `AssumptionCategory`:
  - `USER_BEHAVIOR`: How users will interact with the system.
  - `TRUST_AND_PERCEPTION`: User belief in accuracy, safety, and brand credibility.
  - `OPERATIONS_AND_SCALABILITY`: Logistics, latency, device battery, server limits.
  - `FUNCTIONALITY_EDGE_CASES`: Extreme inputs, dropped connections, edge environments.
  - `PRICING_AND_COMPETITION`: Willingness to pay, competitor counter-moves.
  - `USABILITY_AND_ACCESSIBILITY`: Physical, cognitive, or UX friction.
- `Assumption`: Atomic belief linked to features with priority rating.
- `AssumptionPriority`: `CRITICAL_PATH`, `HIGH`, `MEDIUM`, `LOW`.

## 3. Evidence & Grounding (`evidence.py`)
- `EvidenceSourceType`: `APP_REVIEWS`, `COMPLAINT_DATASET`, `FORUM_COMMUNITY`, `WEB_RESEARCH`, `RESEARCH_PAPER`.
- `EvidenceItem`: Textual evidence harvested to ground or refute claims.
- `EvidenceDirection`: `SUPPORTS_VULNERABILITY`, `REFUTES_VULNERABILITY`, `NEUTRAL`.
- `GroundingAssessment`: Evaluator score linking assumptions/paths to evidence (`GROUNDED`, `VULNERABLE`, `REFUTED`).

## 4. Resource & Run Budgeting (`budget.py`)
- `BudgetLimits`: Configurable ceiling for execution resources:
  - `max_requests`: Maximum HTTP requests per product (default: 30).
  - `max_total_tokens`: Total estimated tokens across all model calls (default: 60,000).
  - `max_evidence_tokens_per_call`: Ceiling on prompt evidence payload (default: 1,200).
  - `max_cumulative_evidence_tokens`: Ceiling on total evidence injected into prompts (default: 8,000).
  - `max_web_searches`: Maximum web search queries per product (default: 6).
  - `max_page_fetches`: Maximum candidate pages fetched per product (default: 12).
- `BudgetUsage`: Thread-safe tracking of requests, prompt tokens, completion tokens, evidence tokens, and cost.
- `RequestReservation`: Pre-call allocation token checking availability before firing HTTP network calls.
- `RunBudget`: Top-level orchestrator budget instance with admission methods (`can_search`, `can_fetch`, `admit_request`, `reserve_request`).
- `BudgetExceeded`: Raised when request or token ceilings are breached to preserve partial scenario state.

## 5. Passage Selection & Verification (`passage.py`)
- `EvidenceRelationship`: `DIRECT`, `ANALOGOUS`, `BACKGROUND`, `IRRELEVANT`.
- `SelectedPassage`: Immutable passage contract extracted from web or review sources:
  - `passage_id`: Deterministic SHA-256 identifier.
  - `source_url`, `title`, `exact_text`, `content_hash`.
  - `relevance_score`: Float in $[0.0, 1.0]$.
  - `to_evidence_item()`: Converts neutral passage to `EvidenceItem` for evidence-store persistence.
- `ClaimVerificationVerdict`: `SUPPORTED`, `CONTRADICTED`, `UNKNOWN`.
- `ClaimVerificationItem`: Audit binding linking a specific `trajectory_id`, `step_number`, `claim`, and `passage_id` with a required verbatim `supporting_quote`.
- `ClaimVerificationBatch`: Container for batched claim verifications auditing multiple trajectory steps.

## 6. Branching Failure Scenarios (`scenario.py`)
- `FailureStep`: Sequential event with `direct_consequence`, `emotional_or_friction_impact`, and `supporting_passage_ids: tuple[str, ...]`.
- `FailureTrajectory`: Multi-step chain culminating in a `TerminalOutcome`. Automatically aggregates all step-level `supporting_passage_ids` into `supporting_evidence_ids` via `model_post_init`.
- `TerminalOutcome`: `USER_CHURN_OR_DISUSE`, `TRUST_EROSION`, `PRODUCT_BACKFIRE`, `OPERATIONAL_BOTTLENECK`, `FINANCIAL_LOSS`, `SAFETY_OR_COMPLIANCE_INCIDENT`.
- `ScenarioTree`: Complete explored tree of failure branches with `root_product_id` and trajectories.

## 7. Synthesis & Report (`report.py`)
- `RiskToValidate`: Pivotal question defining the tolerance boundary (e.g., *"How accurate must machine availability be for students to keep trusting the app?"*).
- `ValidationExperiment`: Low-cost empirical pilot test (`PILOT_PROTOTYPE`, `WIZARD_OF_OZ`, `SHADOW_RUN`, `SMOKE_TEST`).
- `StressTestReport`: Final executive dossier with grounding statistics, risks, and screening experiments.
