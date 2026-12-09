# Recovered peer evaluations

These are saved PRISM dashboard runs, recovered from `data/workspace/run_*.json` without executing the agent. [recovered_peer_evaluations.json](recovered_peer_evaluations.json) preserves each complete input, output, report, evidence passage, rejected passage, failure trajectory, audit, claim verdict, proposed experiment, execution event, and recorded limitation. Its `source_sha256` values identify the original local JSON bytes. [other_completed_evaluations.json](other_completed_evaluations.json) preserves two other completed workspace stress tests and the November 15 live review, and points to additional completed benchmarks.

**Interpretation:** A saved run's `status: completed` means execution finished. The report's risk chains are hypotheses, and the proposed experiments were not run. `grounding_rate` measures citation support for trajectories, not the likelihood of failure or the truth of every claim. No independent source verification was recovered for these three peer runs (`verified_evidence_ids: []`).

## Emergency evacuation route guidance

**Original peer prompt:** “I am building a smart navigation system for hurricane or wildfire evacuation. It will automatically search for available evacuation routes (routes that are not destroyed and not flooded) and pick the one that has the less congestion. What assumptions and potential failure scenarios I should test before launch?”

**Identified risks and cascades:** Seven saved trajectories cover demand surge → system overload/slowdown; device power or connectivity loss → unavailable guidance; unfamiliar or inaccurate guidance → lost trust and potential danger; privacy concerns or exploited vulnerabilities → trust erosion; complex instructions under stress → confusion and abandonment; unexpected road closures or accessibility needs → unusable routing. One power-loss chain reverses chronology by putting failure to charge *after* loss of power; it is an output defect, not an observed causal sequence.

**Evidence and verification:** The report retains three evidence items, including a real-time IoT public-safety article and a customer-support security item. The trace contains eight selected passages, 126 rejected passages, and 12 claim checks, all `Unknown`. Seven of seven trajectories failed citation audit (`grounding_rate: 0.0`). Four retrieval errors were saved (two HTTP status errors, one value error, one timeout); the trace is `partial`.

**Proposed validation:** Seven screening experiments map to the seven risks. They use synthetic tabletop or controlled trials, including route-closure and accessibility scenarios, with a proposed 10 completed trials and a zero-recurrence screening criterion. Their duration, cost, and thresholds are proposals, not measured safety evidence.

**Strengths and limits:** The run exposes capacity, offline access, emergency usability, and route-closure questions and records retrieval failures. Its citation audit does not establish the risk chains, and the chronological inversion requires correction before using that chain in a safety decision.

## Smart golf ball location and guidance

**Original peer prompt:** “I want to create a smart golf ball for golfers. It is sometime a pain to search for golf balls on the course, the smart golf ball will be able to link to the mobile app and it will guide you to the exact location of the golf ball. What assumptions and potential failure scenarios I should test before launch?”

**Identified risks and cascades:** Seven trajectories cover inaccurate location → distrust; setup or pairing friction → disuse; tree cover or water → failed tracking and guidance; forgotten or uncharged ball → unusable feature and possible negative reviews; and app usability defects → frustration. Some chains mix independent events, such as inaccurate location followed by misleading marketing, rather than demonstrating a necessary causal link.

**Evidence and verification:** The report retains five evidence items. The trace has seven selected passages, 24 rejected passages, and 13 claim checks: 12 `Unknown`, one `Supported`. The retrieved material includes golf watches/rangefinders and unrelated consumer products, so relevance to a trackable ball varies. None of the seven trajectories passed citation audit (`grounding_rate: 0.0`); four retrieval errors were recorded and the trace is `partial`.

**Proposed validation:** Seven saved screening experiments include mock interaction tests for trust and pairing, controlled tracking tests for difficult course conditions, and trials of charging, carrying, and app use. The saved experiments propose 10 completed trials and a zero-recurrence screening criterion; no execution outcomes were saved.

**Strengths and limits:** The run identifies concrete field conditions and setup friction and separates one supported claim from mostly unknown claims. Its evidence does not verify end-to-end positioning accuracy or adoption, and unrelated analogs weaken several chains.

## AI literature review and research discovery

**Original peer prompt:** “I am building a AI literature review app for researcher. Given a topic of interest, the app will search through different databases to gather relevant papers, and it will output a report containing summaries, benchmarks, datasets used, architecture explanations, and open problems. What assumptions and potential failure scenarios I should test before launch?”

**Identified risks and cascades:** Seven trajectories cover vague topic input → irrelevant results; inaccurate summaries/benchmarks or opaque sources → researcher distrust; confusing interface/report → disuse; and sparse or novel topics → irrelevant output. Several chains infer developer or training-data causes without direct evidence.

**Evidence and verification:** The report retains one evidence item, about public charging stations rather than literature research. The trace has seven selected passages, 213 rejected passages, and 14 claim checks, all `Unknown`. All seven trajectories failed citation audit (`grounding_rate: 0.0`). The execution trace says `complete` and records no retrieval errors; that is not a finding that the output was verified.

**Proposed validation:** Seven saved screening experiments cover topic entry, source transparency, report comprehension, and sparse-topic handling. They generally propose 10 completed controlled trials and a zero-recurrence screening criterion. No trial results were found.

**Strengths and limits:** The run covers discoverability, trust, and low-evidence topics. Its only retained report evidence is off-domain, so it does not validate claims about search coverage, paper summaries, benchmarks, or datasets.

## Previously completed robustness and edge-case work

- Two additional saved dashboard stress tests are preserved in `other_completed_evaluations.json`: **Solar Smart Bike Lock** (winter darkness, rain, weak connectivity, dead phone) and **Theater Caption Display** (live operator timing, readability, Wi-Fi loss and recovery). Both have completed workspace records with full traces.
- The same JSON preserves the **November 15 live web-search review** for Hotel Key App, Automatic Pet Feeder, and Restaurant Waitlist, including its inputs, results, and written findings. It documented retrieval blocks, weak claim support, and a selected-passage serialization failure.
- Existing completed artifacts remain at `benchmarks/results/benchmark_scorecard_20261116_032010_121450.json` (three-product held-out failure recall) and `benchmarks/results/benchmark_50_blind/full/consolidated/final_50_evaluation_metrics.json` (50-product comparison, with edge-case products and saved traces). These were cataloged, not rerun or altered.
- No completed artifact explicitly labeled an **adversarial evaluation** was found in the inspected workspace and benchmark artifacts. This does not imply no adversarial testing ever occurred.

## Recovery scope

The frontend's `/api/runs` dashboard reads the local workspace records through `src/prism/web.py`; it does not rely on browser localStorage or IndexedDB for these results. The SQLite file `data/prism_evidence.db` is the general evidence pool, while the saved run JSONs contain the actual run-specific retrieved passages and audits. No paid API calls were made, and original records were left intact.
