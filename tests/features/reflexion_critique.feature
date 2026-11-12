Feature: Reflexion Critique & Bounded Investigation Replanning
  As a PRISM risk analyst
  I want generated failure trajectories to be audited against stored empirical evidence
  So that ungrounded or contradicted claims trigger bounded follow-up searches without silent auto-citation

  Scenario: Critique flags ungrounded trajectories and replanner persists gap evidence without auto-citing
    Given a ScenarioTree containing one grounded failure trajectory and two ungrounded trajectories
    When the reflexion critic audits the tree and the bounded replanner runs with max_queries 2
    Then the grounded trajectory passes the audit while ungrounded trajectories are flagged
    And the replanner issues bounded search directives and persists newly found evidence
    And uncited trajectories remain ungrounded until new evidence is explicitly reviewed and attached
