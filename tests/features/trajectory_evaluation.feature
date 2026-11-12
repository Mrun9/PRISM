Feature: LATS Trajectory Value Evaluation & Grounded Scenario Tree Synthesis
  As a PRISM risk analyst
  I want LATS search endpoints to be simulated, grounded against stored evidence, and aggregated into a ScenarioTree
  So that only confirmed, non-redundant terminal failure trajectories enter downstream validation

  Scenario: LATS search endpoints flow through persona simulation and value evaluation into a grounded ScenarioTree
    Given a vulnerable assumption "Students trust that a machine listed as available is physically empty"
    And a dorm student persona with friction tolerance 0.35
    And an evidence store containing two independent vulnerability reports
    When LATS explores branching failure cascades including terminal and incomplete endpoints
    Then the value evaluator scores terminal branches higher than incomplete cutoffs
    And incomplete paths are excluded from the constructed ScenarioTree
    And equivalent duplicate branches are collapsed while distinct terminal branches are preserved
    And the ScenarioTree preserves explicit exploration counts and computes positive branch diversity
