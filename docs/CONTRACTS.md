# PRISM Domain Contracts & Invariants

All modules communicate via strictly typed Pydantic models in `src/prism/contracts/`. This document is the immutable reference across development sessions.

---

## 1. Product & Persona (`product.py`)
- `ProductIdea`: Top-level input specification.
- `FeatureSpec`: Individual features with explicit `critical_dependencies`.
- `Persona`: Target user persona with bounded `friction_tolerance` ($[0.0, 1.0]$).

## 2. Assumption Taxonomy (`assumption.py`)
- `AssumptionCategory`:
  - `USER_BEHAVIOR`: How users will interact with the system.
  - `TRUST_AND_PERCEPTION`: User belief in accuracy, safety, and brand credibility.
  - `OPERATIONS_AND_SCALABILITY`: Logistics, latency, device battery, server limits.
  - `FUNCTIONALITY_EDGE_CASES`: Extreme inputs, dropped connections, edge environments.
  - `PRICING_AND_COMPETITION`: Willingness to pay, competitor counter-moves.
  - `USABILITY_AND_ACCESSIBILITY`: Physical, cognitive, or UX friction.
- `Assumption`: Atomic belief linked to features with priority rating.

## 3. Evidence & Grounding (`evidence.py`)
- `EvidenceSourceType`: `APP_REVIEWS`, `COMPLAINT_DATASET`, `FORUM_COMMUNITY`, `WEB_RESEARCH`, `RESEARCH_PAPER`.
- `EvidenceItem`: Textual evidence harvested to ground or refute claims.
- `GroundingAssessment`: Evaluator score linking assumptions/paths to evidence.

## 4. Branching Failure Scenarios (`scenario.py`)
- `FailureStep`: Sequential event with `direct_consequence` and `emotional_or_friction_impact`.
- `FailureTrajectory`: Multi-step chain culminating in a `TerminalOutcome`.
- `TerminalOutcome`: `USER_CHURN_OR_DISUSE`, `TRUST_EROSION`, `PRODUCT_BACKFIRE`, `OPERATIONAL_BOTTLENECK`, `FINANCIAL_LOSS`, `SAFETY_OR_COMPLIANCE_INCIDENT`.

## 5. Synthesis & Report (`report.py`)
- `RiskToValidate`: Pivotal question defining the tolerance boundary (e.g., *"How accurate must machine availability be for students to keep trusting the app?"*).
- `ValidationExperiment`: Low-cost empirical pilot test (`PILOT_PROTOTYPE`, `WIZARD_OF_OZ`, `SHADOW_RUN`, `SMOKE_TEST`).
- `StressTestReport`: Final executive dossier with grounding statistics.
