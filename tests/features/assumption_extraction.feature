Feature: Human-Centered Assumption Decomposition & Anti-Hallucination
  As a product designer stress-testing a new concept
  I want PRISM to extract fragile human behavioral and trust assumptions
  So that I can identify critical human breaking points without artificial filler

  Scenario: Extracting behavioral friction assumptions for a college student
    Given a product concept "Campus Laundry App" with target persona "Dorm Student"
    And the student has a friction tolerance threshold of 0.35
    And the student carries a heavy laundry basket down multiple flights of stairs
    When the assumption engine extracts latent failure points
    Then the engine should identify assumption "Students trust that a machine shown as vacant in the app is actually empty"
    And the assumption category should be "TRUST_AND_PERCEPTION"
    And the criticality should be "CRITICAL"

  Scenario: Enforcing honest scarcity and preventing filler hallucinations
    Given a product concept with only 2 genuine human friction points
    When the assumption engine evaluates the concept
    Then it should preserve honest scarcity and return only 2 assumptions
    And it should not hallucinate trivial filler assumptions
