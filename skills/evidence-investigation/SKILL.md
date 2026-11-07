---
name: evidence-investigation
description: Executes ReAct (Reason + Act) tool loops to harvest empirical evidence from reviews, forums, and complaint datasets to ground or refute assumptions.
---

# Evidence Investigation Skill

## Core Investigation Loop
For each critical assumption:
1. **Thought**: What real-world evidence would prove or disprove this assumption? What existing analog products face this issue?
2. **Action**: Query `web_search`, `app_store_reviews`, or `academic_paper_search` (see `resources/tools.yaml`).
3. **Observation**: Parse snippets, compute relevance score, and store verified `EvidenceItem` records in the Evidence Store.
4. **Reflexion**: Is the evidence conclusive? If contradictory or weak, query an adjacent domain or analog product.

## Rules of Grounding
- **No Hallucinated Citations**: Never fabricate URLs, review text, or statistics.
- **Analog Mapping**: If the product is novel (e.g. smart backpack), search proven analogs (e.g. Tile tracker, Apple AirTag luggage reviews, smart luggage battery complaints).
- **Sentiment & Friction Extraction**: Look specifically for quotes where real users describe abandonment, anger, or workaround behaviors.
