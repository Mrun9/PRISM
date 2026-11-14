# PRISM: Sprint-by-Sprint Verification Checklist & Final Product Visual Specification

> **Definition of Done (DoD) & Product Visuals Reference**

See full visual specification and checklists in:
- Artifact: `prism_sprint_checklists_and_visual_spec.md`

## Summary of Sprint Milestones

| Sprint | Dates | Milestone / Working Deliverable | Verification Command |
| :--- | :--- | :--- | :--- |
| **Sprint 0** | Nov 6–9 | **Foundations, Contracts & BDD**  | `.venv/bin/pytest -v` (10 passed) |
| **Sprint 1** | Nov 10–11 | **UF Navigator Provider & SQLite Evidence Store** | `.venv/bin/pytest tests/unit/test_providers.py tests/unit/test_evidence_store.py` |
| **Sprint 2** | Nov 12–13 | **Assumption Extractor & ReAct Review Investigator** | `.venv/bin/pytest tests/unit/test_assumption_extractor.py tests/unit/test_investigator.py` |
| **Sprint 3** | Nov 14–15 | **LATS Scenario Tree & Friction Simulation Engine** | `.venv/bin/pytest tests/unit/test_lats_tree.py tests/unit/test_user_simulator.py` |
| **Sprint 4** | Nov 16–17 | **Reflexion Critic & Hallucination Auditor** | `.venv/bin/pytest tests/unit/test_sprint4.py tests/step_defs/test_reflexion_critique.py` |
| **Sprint 5** | Nov 18 | **Report Synthesis & Offline CLI (`prism synthesize`)** | `PYTHONPATH=src .venv/bin/python -m prism.cli synthesize resources/sample_synthesis.json --output /tmp/prism-report.md` |
| **Sprint 6** | Nov 19–20 | **Benchmark Evaluation Suite & Demo Freeze** | `.venv/bin/python benchmarks/run_evals.py --provider mock --format json` (fixture smoke test) |
| **Sprint 7** | Post-Nov 20 | **Orchestration, Fine-Tuning & Peer-Evaluation UI** | `uvicorn src.prism.api.server:app` / `npm run test` (Frontend) |
