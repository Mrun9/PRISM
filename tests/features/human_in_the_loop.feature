Feature: Human-in-the-Loop Assumption Curation and Pipeline Orchestration
  As a product manager or risk auditor
  I want to review auto-extracted assumptions, add custom hypotheses, edit or delete existing assumptions, and trigger targeted angle generation before running the simulation pipeline
  So that PRISM stress-tests the failure modes humans are actually concerned about.

  Scenario: Human reviews, modifies, expands assumptions, and runs pipeline to completion
    Given a product submitted to the PRISM session manager
    When the session is created with auto-extraction enabled
    Then the session pauses in draft status with candidate assumptions
    When the human reviews and edits an existing assumption statement and priority
    And the human deletes an irrelevant assumption from the list
    And the human adds a custom user-defined assumption
    And the human requests targeted AI generation focused on a specific concern
    Then the session contains the curated and expanded assumptions list with a complete audit trail
    When the human approves the curated assumptions and runs the simulation pipeline
    Then the session status transitions to completed with a grounded stress-test report
