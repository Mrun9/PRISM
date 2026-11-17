Feature: Evidence memory store and analog retrieval
  Product stress-testing requires fast, deduplicated retrieval of empirical failure evidence from persistent storage.

  Scenario: Index analog failures and retrieve matching leads via full-text search
    Given an in-memory evidence store with empirical failure records for pet feeders and smart devices
    When the investigator queries the store for "feeder motor stall"
    Then the search returns relevant failure items matching the keywords
    And duplicate items with identical content fingerprints are rejected
    And an isolated snapshot can be queried without modifying the primary store
