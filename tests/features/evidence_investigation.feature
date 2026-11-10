Feature: ReAct Empirical Review Harvesting & Grounding
  As a product designer stress-testing critical beliefs
  I want the ReAct investigator to harvest real human complaints from analog reviews
  So that PRISM grounds risk assessments in empirical data rather than speculation

  Scenario: Uncovering empirical student complaints regarding ghost vacancies
    Given an uninvestigated assumption "Students trust that a machine shown as vacant is physically empty"
    And a campus laundry product concept
    When the ReAct investigator queries analog review tools
    Then it should harvest empirical evidence of user complaints
    And it should store the evidence in the SQLite memory store
    And the assumption status should be updated to "VULNERABLE"
    And the grounding assessment should be "STRONG_EVIDENCE"

  Scenario: Deep iterative research terminates early on conclusive findings
    Given an assumption undergoing investigation with a maximum of 4 iterations
    When the investigator finds multiple high-relevance evidence items on early iterations
    Then the investigation should terminate early without running unnecessary queries
