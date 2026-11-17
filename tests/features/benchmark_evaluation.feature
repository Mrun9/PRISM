Feature: Quantitative benchmark evaluation and real failure recall
  Product teams need objective benchmark metrics (diversity entropy, compounding failure depth, and real failure recall) to evaluate stress-testing efficacy.

  Scenario: Evaluate comparative performance of multi-stage PRISM against a zero-shot baseline
    Given a benchmark product with held-out ground truth failure modes
    When the evaluation runner benchmarks PRISM multi-stage against the baseline
    Then the scorecard computes taxonomy diversity entropy and dimension coverage
    And compounding failure depth and cascading ratios are evaluated
    And real failure recall is calculated against the ground-truth benchmark key
