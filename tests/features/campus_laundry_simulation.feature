Feature: Campus Laundry Risk Simulation & Trust Erosion Cascade
  As a product designer stress-testing the Campus Laundry App
  I want to simulate sensor communication dropouts and user friction
  So that PRISM flags the critical availability tolerance threshold before release

  Scenario: Latent sensor latency triggers student trust collapse
    Given a product concept "Campus Laundry App" with target persona "College Student"
    And the persona has a friction tolerance threshold of 0.35
    And the student relies on assumption "Students trust that a machine shown as available is truly empty"
    When an IoT sensor in the basement drops network packets for 120 seconds
    And the app displays Machine 3 as vacant when it is physically occupied
    And the student walks down to the basement expecting an empty machine
    Then the simulation should record a compounding friction score greater than 0.70
    And the terminal outcome should be classified as "TRUST_EROSION"
    And PRISM should formulate a testable risk question regarding status accuracy
