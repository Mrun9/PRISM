# PRISM live web-search review — November 15, 2026

## Assessment

The pipeline runs across three different product domains. Web search made a concrete contribution in the pet-feeder case by supplying inspectable source passages and enabling claim checks. It added no evidence in the hotel-key and restaurant-waitlist cases because search requests were blocked. The feature is useful as evidence discovery and hypothesis scrutiny, but it is not yet a dependable correctness gate or a complete cost-control system.

## Method and limits

- Model: the configured live UF NaviGator `llama-3.3-70b-instruct`. These were real API requests, not mock outputs.
- Products: Hotel Key App, Automatic Pet Feeder, Restaurant Waitlist. Full profiles are in inputs.json.
- Each product used a fresh web tool and SQLite store, with four searches, six candidate-page fetches, an eight-second web request timeout, and the current passage-selection defaults. The model timeout was 45 seconds with network retries disabled; structured-format retries remained at their existing default.
- No manually source-verified dataset was supplied. Search backend was DuckDuckGo, with any fallback controlled by existing configuration.
- Both PRISM and the baseline ran. The baseline received the current product’s selected source pool when available. Different prompts and call counts mean this is not an isolated web-on/web-off experiment.
- All 338 existing tests passed. Ruff, formatting and mypy passed. Tests do not cover several counterexamples documented below.
- This review made no production code changes. The harness saved each product separately and explicitly converted datetimes to strings when saving results. It also tested whether the normal JSON serialization would work; that failed for the product with selected passages.
- Usage figures in the budget trace are estimates. API usage metadata is not retained by the current provider path; zero configured cost must not be interpreted as free execution.

## Results

| Product | Seconds | Observed model requests | Search requests | Page-fetch attempts | Selected passages | PRISM / baseline scenarios | PRISM / baseline mean steps | Native JSON export |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Hotel Key App | 92.24 | 10 | 4 | 0 | 0 | 4 / 3 | 2.25 / 1.0 | Pass |
| Automatic Pet Feeder | 144.24 | 12 | 4 | 6 | 3 | 7 / 3 | 2.14 / 1.0 | Fail: datetime |
| Restaurant Waitlist | 86.58 | 10 | 4 | 0 | 0 | 4 / 2 | 2.5 / 1.0 | Pass |

Every product scored 0% manually source-verified grounding and 100% unverified/flagged scenarios in both tracks. Those metrics do not distinguish retrieval failure, useful but unreviewed web evidence, and actual factual errors. Scenario length and count do not measure correctness.

## Hotel Key App

### Inputs

```json
{
  "id": "hotel_key",
  "name": "Hotel Key App",
  "one_liner": "Unlocks hotel rooms using a phone",
  "description": "A Bluetooth digital room key provisioned by the hotel front desk, intended to work without guest internet.",
  "target_personas": [],
  "features": [],
  "operational_context": "Guests may arrive with no data service or a low phone battery."
}
```

### Generated risks

- Guests may not keep their phone charged, leading to an inability to use the Hotel Key App.
- Guests may not trust the security of the Bluetooth digital room key, leading to discomfort and potential refusal to use the Hotel Key App.
- Guests may not be able to successfully provision and use the Hotel Key App without internet connectivity.
- The Hotel Key App fails to unlock hotel rooms due to high Bluetooth interference or physical barriers.

### Sources and audit behavior

Selected passages: 0; rejected passages: 0; claim-verification records: 0.

### Queries actually sent

- mobile payment app complaints battery life issues OR digital ticketing system reviews phone died
- mobile banking app complaints battery life OR ride-hailing service reviews phone died
- mobile wallet app complaints battery life issues OR smart home app reviews phone died
- digital hotel key reviews security concerns OR complaints about mobile room keys

Recorded PRISM model calls: 8; recorded baseline model calls: 1; observed total model requests: 10.

## Automatic Pet Feeder

### Inputs

```json
{
  "id": "pet_feeder",
  "name": "Automatic Pet Feeder",
  "one_liner": "Dispenses meals on a schedule",
  "description": "A timed dry-food dispenser with a motor, mobile alerts and optional battery backup.",
  "target_personas": [],
  "features": [],
  "operational_context": "Owners are away during meals; kibble size and power availability vary."
}
```

### Generated risks

- Users may not consistently refill the feeder before it runs out of food, leading to pet hunger or malnutrition.
- Users may not properly maintain the feeder, leading to mechanical failures or blockages.
- Users may not trust the feeder to dispense the correct amount of food at the scheduled time due to technical issues or inconsistent performance.
- Users may not trust the feeder due to lack of understanding of its operation or limitations.
- The feeder's battery backup may not provide sufficient power during outages.
- The feeder may not work correctly with different types and sizes of kibble, leading to dispensing issues.
- Users may struggle to set and adjust the feeder's schedule, leading to frustration and potential disuse.

### Sources and audit behavior

Selected passages: 3; rejected passages: 96; claim-verification records: 4.
- [[Direct] Automatic Pet Feeder Not Dispensing Food? 12 Easy Fixes](https://toppettech.com/automatic-pet-feeder-not-dispensing-food/)
- [[Direct] The 13 Best Automatic Cat Feeders in 2026 (We Tested Them All) - Cats.com](https://cats.com/best-automatic-cat-feeder)

- **Unknown**, step 1: Fails to refill the feeder on time. Direct consequence: Feeder runs out of food
  - Passage: `psg_1f45bb69a7fbd749`
  - Quote: (none)
  - Rationale: The passage does not mention the consequence of failing to refill the feeder on time, nor does it discuss the direct consequence of the feeder running out of food in relation to refilling.

- **Unknown**, step 2: Does not check the feeder's food level before leaving for an extended period. Direct consequence: Feeder runs out of food while the user is away
  - Passage: `psg_1f45bb69a7fbd749`
  - Quote: (none)
  - Rationale: The passage advises arranging a human check-in and backup feeding plan when traveling but does not explicitly state the consequence of not checking the feeder's food level before leaving for an extended period.

- **Unknown**, step 1: Fails to clean the feeder regularly. Direct consequence: Feeder becomes clogged or jammed
  - Passage: `psg_2f9053d3d3bdf1ae`
  - Quote: (none)
  - Rationale: The passage does not mention the consequence of failing to clean the feeder regularly, but it does discuss blockages and jamming in the context of other issues.

- **Supported**, step 2: Uses incorrect kibble size or type. Direct consequence: Feeder becomes blocked or jammed
  - Passage: `psg_2f9053d3d3bdf1ae`
  - Quote: Why is my automatic cat feeder making noise but not dispensing? Clicking, grinding, or a strained motor sound commonly indicates trapped kibble, a blocked chute, an overloaded mechanism, or a misaligned rotor or conveyor.
  - Rationale: The passage indicates that using incorrect kibble size or type can lead to blockages or jamming, as it mentions 'trapped kibble' and 'blocked chute' as possible causes of feeder issues.

### Queries actually sent

- automatic pet feeder reviews complaints runs out of food
- automatic pet feeder complaints runs out of food due to owner forgetfulness
- automatic pet feeder user reviews refill reminders scheduling
- Users will consistently refill the feeder before it runs out of food. failure friction

Recorded PRISM model calls: 10; recorded baseline model calls: 1; observed total model requests: 12.

## Restaurant Waitlist

### Inputs

```json
{
  "id": "restaurant_waitlist",
  "name": "Restaurant Waitlist",
  "one_liner": "Texts diners when tables are ready",
  "description": "A restaurant reservation and waitlist app that sends SMS table-ready notifications and records diner confirmations.",
  "target_personas": [],
  "features": [],
  "operational_context": "Diners wait nearby; SMS delays and last-minute reservation cancellations can occur."
}
```

### Generated risks

- Diners may not keep their phones nearby or have them turned on, leading to missed table-ready notifications.
- Restaurant staff fails to accurately update the waitlist and send notifications in a timely manner during peak hours or with high volumes of diners.
- Diners may not trust the accuracy of the waitlist and table-ready notifications, leading to frustration and potential disuse of the service.
- Diners may not receive or respond to SMS notifications due to poor cell phone reception near the restaurant.

### Sources and audit behavior

Selected passages: 0; rejected passages: 0; claim-verification records: 0.

### Queries actually sent

- restaurant waitlist app complaints about missed notifications or phone not nearby
- reviews of restaurant waitlist apps with complaints about notification reliability or phone requirements
- complaints about missed notifications or phone requirements in healthcare waitlist apps or airport waitlist systems
- restaurant waitlist system complaints or reviews of reservation systems with notification issues

Recorded PRISM model calls: 8; recorded baseline model calls: 1; observed total model requests: 10.

## What search contributed

For the feeder, three passages from two URLs were selected; 96 candidate passages were rejected. The model produced four verification records: three Unknown and one Supported. Unknown results exposed gaps such as assuming that failure to refill causes a specific consequence when the cited passage only advised a backup feeding plan. This is a useful way to distinguish a plausible scenario from a documented observation.

The Supported verdict also needs caution: the quote describes trapped kibble, a blocked chute and a misaligned mechanism, while the generated claim attributes the failure to incorrect kibble size/type. A human may judge that causal attribution broader than the quote warrants. The verifier’s label is not independent proof.

For hotel keys and restaurant waitlists, DuckDuckGo challenge warnings were observed and no passages were selected. The final outputs remained hypotheses. These cases show that source acquisition is not dependable enough to make web-backed output a guarantee.

## Remaining fixes, in priority order

1. **P1 — Make budget admission enforceable.** Baseline generation does not check admission; extraction and provider retries are not fully accounted for; the cumulative evidence budget is not enforced on actual sends. Move admission/accounting to the provider boundary, count all attempts and schemas, cap completions, and apply one clearly scoped shared budget. Each live product showed one fewer recorded model call across the two track counters than observed requests.
2. **P1 — Fix selected-passage JSON serialization.** Trace construction uses model_dump() with datetime fields. Use model_dump(mode="json") and test the actual CLI after a real passage is selected. The feeder run demonstrated the failure.
3. **P1 — Separate relevance from direction.** SelectedPassage.to_evidence_item() maps every Direct/Analogous passage to SUPPORTS_VULNERABILITY. A relevant passage saying that mobile keys continue to work offline is therefore mislabeled as supporting failure. Preserve neutral/feasibility/contradictory direction until a claim-specific assessment establishes it.
4. **P1 — Validate verifier responses and integrate them into audits.** Require exact target coverage, valid step/claim/passage identities, and verbatim quote membership. Carry trajectory IDs in the verdicts. Verification currently runs after report construction and is saved in trace without changing report decisions or scorecard support. Invalid/missing responses must be Unknown, and reports must expose unsupported steps.
5. **P1 — Preserve retrieval failures in the saved trace.** inspect_candidates()/fetch_page_content() are used by the investigator, but failures on this path are often only logged. All three saved search_errors lists were empty despite observed DuckDuckGo blocks, a 403 and an oversized response. Persist structured errors, provider identity/fallback, attempt counts and terminal reasons; distinguish no results, blocked retrieval and budget exhaustion.
6. **P2 — Remove global reservation/payment exclusions.** Candidate selection rejects URLs/titles containing reservation/booking/payment words irrespective of the product. A local restaurant-notification counterexample was discarded. Make filters assumption-specific and test billing, ticketing and restaurant products.
7. **P2 — Reduce verification and repeated retrieval costs.** Current verification loops over trajectories and resends all selected passages. Batch only claims and their cited passages under a real token cap. Read the page cache before fetching; the existing cache is currently written but not used to prevent repeat fetches.
8. **P2 — Fix cache identity and source scope.** Relevance cache keys use assumption ID plus passage text hash, returning a cached SelectedPassage that includes its previous URL. Identical text on a second URL can inherit incorrect provenance; changed assumption text retaining an ID can inherit stale relevance. Cache the decision separately from source metadata and key it with product/assumption content and policy version.
9. **P2 — Make novel/no-source outcomes measurable.** Represent retrieval and claim support separately: no relevant result, retrieval unavailable, hypothesis, supported mechanism, contradiction. Missing evidence must not be reported as measured hallucination. An empty scenario list must be marked unavailable rather than a zero error rate.

## Acceptance checks for the next patch

- An exhausted budget prevents every stage and retry from issuing additional requests.
- A product with selected passages saves valid JSON using the standard CLI.
- A contradictory source remains contradictory after selection, storage, auditing and export.
- Invented verifier IDs/steps/quotes are rejected, and omitted claims become Unknown.
- A useful restaurant-reservation source survives filtering.
- Every blocked search and failed fetch is visible in the saved trace.
- Verification contains only cited passages and fits the declared token budget.
- A second request for an unchanged page uses the content cache without another fetch.

## Artifacts

- inputs.json: three complete product profiles.
- results.json: per-product scorecards, source records, observed request counts and export-compatibility status.
- hotel_key_prompts.json, pet_feeder_prompts.json, restaurant_waitlist_prompts.json: actual prompts and raw responses including schema augmentation.

## Recommended next run

After fixing the P1 items, repeat these three cases using a dependable configured search API and a fixed, reviewed evidence snapshot. Add matched web-disabled runs, preserve model settings, and evaluate claim support with human labels. That can test whether retrieval improves supported risk discovery enough to justify its additional calls. This exploratory run cannot establish that causal improvement.