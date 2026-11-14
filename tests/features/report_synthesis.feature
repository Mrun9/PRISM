Feature: Evidence-aware stress-test synthesis
  Product teams need measurable tests without turning speculative scenarios into predictions.

  Scenario: Turn a mixed laundry scenario audit into transparent validation pilots
    Given an audited laundry tree with a cited status failure and an uncited hypothesis
    When the team synthesizes and exports the stress-test report
    Then the report retains both scenarios and discloses the uncited evidence gap
    And each risk has a measurable question and a low-cost proposed pilot
    And the Markdown and CLI reports show risks and what to test next
    And the JSON report preserves the original evidence and scenario references
