# PRISM Qualitative Evaluation & Cross-System Case Studies

This document compiles verified qualitative comparisons illustrating **where PRISM adds civil/socio-technical rigor beyond zero-shot frontier models** and **where retrieval drift, export truncation, or temporal coupling failures emerge**. Every risk title, verbatim evidence quote, URL, and step sequence is quoted directly from saved benchmark artifacts and traces.

---

## 1. Civil Infrastructure & Building Systems Side-by-Side Cases

### Case 1: Building HVAC Infrastructure — Heat-Pump Savings Controller (`b50_44_heat_pump`, Detailed Brief)
- **Brief:** *"It learns occupancy and indoor temperature, schedules preheating and lets residents override comfort settings."*
- **What Zero-Shot Models Produce vs. PRISM:**
  - **Llama 3.3 70B Zero-Shot (Same Backbone):** `Inaccurate Tariff Data` — single-step static assumption (*"Controller optimizes for wrong price schedule"*).
  - **Gemini 3.8 Flash:** `Cold-Snap Capacity Collapse` — strong thermodynamic insight (*"Heat-pump efficiency and heating capacity degrade while thermal loss increases, preventing the preheat plan from reaching target temperature"*).
  - **Claude Sonnet 4.6:** `Comfort Failure During Cold Snap` — high engineering precision tying thermal load to preheating limits.
  - **PRISM Intact Trace (`status=partial`, `0` web / `2` pool sources, `grounding_rate=0.167`):** Extracts both behavioral user-in-the-loop failure (`S1[Resident]: System fails to accurately learn occupancy and indoor temperature preferences -> S2[Resident]: Resident overrides the system's settings frequently`, terminal `USER_CHURN_OR_DISUSE`) **and** safety-critical equipment fire hazard backed by a CPSC-style recall record (`CONSUMER_PRODUCT_SAFETY`) yielding a **verified verbatim quote**:
    > *"Hazard: The snubber circuit can emit flames if it shorts, posing a risk of serious injury due to fire hazard."* (`ClaimVerificationVerdict = Supported`)
- **Critical Assessment:** Compared to its own `Llama 3.3 70B` backbone, PRISM shifts from shallow billing complaints (`Inaccurate Tariff Data`) to behavioral feedback loops and physical fire-safety recalls. However, because `b50_44` hit `2` retrieval exceptions (`web=0`), PRISM missed Gemini/Sonnet's thermodynamic cold-snap COP collapse mode.

### Case 2: Municipal Public Health Dashboard — Public Water Quality Dashboard (`b50_50_water_quality`, Detailed Brief)
- **Brief:** *"Utilities upload lab readings; residents view area status, sampling dates and notices in multiple languages."*
- **What Each Cohort Surfaces:**
  - **Llama 3.3 Zero-Shot:** `Incorrect Sample IDs` (*"Lab import feature fails to associate test results with correct sampling locations"*).
  - **Gemini 3.8 Flash:** `Boundary mapping failure omits critical notices` — sharp GIS/jurisdictional analysis (*"Address mapping resolves resident locations incorrectly due to postal code and utility boundary mismatches, routing notices to the wrong user"*).
  - **Claude Sonnet 4.6:** `Misassociation of Lab Results to Wrong Geographic Area` — detailed sample-ID collision mechanism across sampling cycles.
  - **PRISM Intact Trace (`status=complete`, `3` web + `4` pool sources, `7` selected passages):** Shifts focus to **institutional workflow bottleneck -> public distrust cascades**:
    - `T1 (TRUST_EROSION)`: `S1[Residents]: Notice discrepancies in water quality data -> S2[Utility analysts]: Fail to properly upload or update lab readings` (grounded via NCSU Air Quality Portal article on sensor/lab data discrepancies: `airquality.climate.ncsu.edu/.../pm2-5-data-discrepancies-explained-part-5-of-5/`).
    - `T2 (TRUST_EROSION)`: `S1[Utility analysts]: Inundated with a high volume of lab results -> S2[Residents]: Lack access to up-to-date water quality information`.
- **Critical Assessment:** Even on an open government monitoring domain (`airquality.climate.ncsu.edu`, `drought.gov`), two weaknesses appear: (a) FTS5 pool search still pulled unrelated consumer items (`Voss water`, kitchen faucet Amazon reviews), and (b) `grounding_rate` stayed `0.0` despite `3` relevant web pages because web passages default to `NEUTRAL`.

### Case 3: Emergency Civil Alerting — Neighborhood Flood Text Alerts (`b50_43_flood_text`, Medium Brief)
- **Brief:** *"Residents subscribe to alerts from water-level sensors near low roads."*
- **Model Comparison:**
  - **Llama 3.3 Zero-Shot:** `False Negatives` (*"Water-level sensor failure or incorrect calibration"* — 1-step generic failure).
  - **Gemini 3.8 Flash & Claude Sonnet 4.6:** Independently pinpoint coupled infrastructure failure (`Cellular outage blocks alert delivery` / `Alert Delivery Failure During the Flood Event Itself`).
  - **PRISM Intact Trace (`status=partial`, `0` web / `4` pool sources, `grounding_rate=0.0`):** Captures both infrastructural and human-factors cascades:
    - `T1 (SAFETY_OR_COMPLIANCE_INCIDENT)`: `S1[Heavy rain]: Disrupts power and cellular service -> S2[System administrators]: Fail to maintain backup power and communication systems`
    - `T2 (USER_CHURN_OR_DISUSE)`: `S1[Resident]: Fails to keep phone charged -> S2[Resident]: Leaves phone behind during heavy rain`
- **Critical Failures Exposed in Audit:**
  1. *Out-of-domain FTS5 drift:* With `web=0` (`2` retrieval errors) and keyword-only FTS5 matching on `"water"`/`"chip"`, PRISM retrieved consumer pet fountain and jewelry reviews (`"Amazon is combining reviews for different fountains..."`, `"I ordered an Abalone Shell which arrived quite badly chipped"`).
  2. *PersonaSimulator step-1 saturation:* On all `6` PRISM trajectories in `b50_43`, `friction_tolerance <= 0.1` caused immediate `Trust -> 0.00` collapse on Step 1, truncating multi-step behavioral rollouts.

### Case 4: Municipal Building Protection — Automatic Leak Shutoff (`b50_04_leak_valve`, Detailed Brief)
- **Brief:** *"Battery-powered floor sensors report moisture to a hub, which closes a motorized main-water valve."* (Note: `P04` predates P16–P50 full trace capture; comparisons reflect exported JSONs.)
- **Contrast:**
  - **Llama 3.3 Zero-Shot:** `False Negatives` (*"Moisture sensor fails to detect leaks"*).
  - **Gemini 3.8 Flash:** `Motor torque stall on stiff valve` — high electromechanical specificity (*"The motorized valve controller lacks sufficient torque to overcome the valve's mechanical resistance..."*).
  - **Claude Sonnet 4.6:** `Dead Sensor Battery Disables Detection` (*"...hub has no signal to act on and cannot distinguish 'no leak' from 'sensor offline'"*).
  - **PRISM Exported JSON (Demonstrating Export Bug):** Due to the `"trajectories"` vs. `"failure_trajectories"` key lookup bug in `run_benchmark_50.py` line 329, PRISM's top exported risk title became `"Validate: Homeowners may not regularly inspect and maintain the Automatic Leak Shutoff system..."` with template mechanism prose (`"Under the supplied scenario..."`), obscuring its underlying multi-step behavioral cascade.

---

## 2. Where Grounded Retrieval Shines vs. Fails Across Domains (P16–P50 Intact Traces)

| Product (`Domain`, `Detail`) | Web / Pool Sources | Verbatim `Supported` Quote Verified by `Critic` | Audit Verdict & Key Engineering Takeaway |
| :--- | :---: | :--- | :--- |
| **Produce Cold-Room Monitor** (`b50_38_cold_room`, Medium) | `3` web / `3` pool | **Secom LLC:** *"When Too Many Alerts Become a Real Risk... when alerts happen constantly, people [dismiss them]"* | **High-value behavioral cascade** (`Operator nuisance alerts -> alert fatigue -> ignoring critical temp excursion`, `PRODUCT_BACKFIRE`); `grounding=0.0` solely because web direction stays `NEUTRAL`. |
| **Contractor Invoice Chaser** (`b50_22_invoice_chase`, Detailed) | `3` web / `6` pool | **Newoon Accountants:** *"If your accounting system is disrupted by hardware failure, human error or malicious attack, your ability to invoice..."* | **Nonzero grounding (`0.167`)**: web article verified `S1[SysAdmin] -> S2[Contractor]`, yet FTS5 pool simultaneously leaked a bedside electric alarm clock Amazon review. |
| **Emergency Shelter Capacity Map** (`b50_49_shelter_capacity`, Detailed) | `3` web / `3` pool | **HAVEN Survival:** *"Your phone battery becomes your most limited resource."* | **Mixed quality:** web search grounded low-battery disaster failure (`S1[Loss of power/data] -> S2[Low battery failure]`), while pool FTS5 leaked a dog-food review (*"Raw freeze-dried pieces..."*). |
| **School Message Translator** (`b50_18_parent_translation`, Detailed) | `3` web / `6` pool | **Avantpage:** *"Machine translation errors can damage credibility when public-facing content is inaccurate or unclear."* | **Accurate domain grounding** for equity/trust failure in public school messaging (`TRUST_EROSION`), depressed to `grounding=0.0` by un-promoted `NEUTRAL` direction. |

---

## 3. Civil Engineering Live Workspace Case Study: Disaster Evacuation Navigation (`prod_db3999e74ff8`)

In live workspace execution [`run_6a6948c65ced41a7b8e5e7842a5d1ffd.json`](file:///Volumes/Projects/PRISM/data/workspace/run_6a6948c65ced41a7b8e5e7842a5d1ffd.json) (*"Smart Navigation system for Disaster evacuation"* routing around destroyed/flooded corridors), PRISM (`status=partial`, `137.3s`, `10` LLM calls) surfaced **4** civil-critical socio-technical failure modes across `7` trajectories:
1. **Dynamic Flash-Crowd Congestion / Infrastructure Surge (`T1`, `SAFETY_OR_COMPLIANCE_INCIDENT`):** `S1[Users]: High volume of users accessing the system during a disaster evacuation -> S2[System infrastructure]: Inability to scale to meet high demand`.
2. **Untested Emergency System Routing Errors (`T3`, `TRUST_EROSION`):** `S1[Users]: Encounter an unfamiliar or untested smart navigation system during an emergency -> S2[System]: Provides incorrect or outdated information`.
3. **Resilient Degradation Under Retrieval Failures:** Retrieved Nature *Scientific Reports* article on real-time IoT public-safety emergency response (`s41598-025-13465-7`) while gracefully surviving `4` concurrent web retrieval failures (`2 HTTPStatusError`, `1 ValueError`, `1 ConnectTimeout`).
4. **Architectural Defect Exposed (`T2` Temporal Inversion):** `S1[User]: Loses power or connectivity during evacuation -> S2[User]: Fails to charge device or obtain necessary connectivity before evacuation`. Because `LATSSearch(max_iterations=1)` evaluates single-shot LLM step arrays rather than expanding causally constrained state transitions step-by-step, chronological inversion slipped past schema checks.

---

## 4. Held-Out Ground-Truth Case Study (`benchmark_cases.json`, Live Run `20261116_032010`)

Across `3` products with `7` documented real-world failures:
- **PRISM matched `2/7` (`28.6%` recall)** — specifically **`GT-LAUNDRY-01`** (*Campus Laundry Real-Time Availability App*) and **`GT-BAG-01`** (*Smart Belongings-Detecting Backpack*), achieving `1.94` average compounding depth and `0.8467` normalized taxonomy entropy.
- **Single-Shot Baseline matched `0/7` (`0.0%` recall)** — and on the 3rd product (`prod_smart_backpack`), shared `RunBudget` contamination caused Baseline to abort with `BudgetExceeded` (`status=unavailable`) after PRISM used `18` calls.
