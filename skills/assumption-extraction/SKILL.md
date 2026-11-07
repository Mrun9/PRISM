---
name: assumption-extraction
description: Decomposes a raw product concept into explicit and latent post-launch assumptions across behavioral, trust, operational, scalability, and usability dimensions.
---

# Assumption Extraction & Taxonomy Skill

## Goal
Transform an unstructured `ProductIdea` into a prioritized list of `Assumption` objects classified across PRISM's 6 risk categories.

## Taxonomy
1. `USER_BEHAVIOR`: How users will actually act (e.g. "Users will remember to tag new items", "Users will not ignore silent notifications").
2. `TRUST_AND_PERCEPTION`: Beliefs regarding system reliability (e.g. "Students trust 'available' means unoccupied", "Users tolerate <= 1 false alert/week").
3. `OPERATIONS_AND_SCALABILITY`: Logistics and infrastructure (e.g. "Basement Wi-Fi is reliable enough for real-time sensor pings").
4. `FUNCTIONALITY_EDGE_CASES`: Environmental extremes (e.g. "RF signal penetrates dense metal laptop cases").
5. `PRICING_AND_COMPETITION`: Commercial viability and competitor response.
6. `USABILITY_AND_ACCESSIBILITY`: Physical, cognitive, or setup friction.

## Extraction Rubric
- **Avoid truisms**: Do not generate generic statements like "Users want an app that works".
- **Focus on fatal vulnerabilities**: Frame assumptions such that if the assumption is false, the product experiences immediate friction or abandonment.
- **Link to features**: Every assumption must point to `related_features`.
