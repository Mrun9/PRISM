---
name: scenario-tree-lats
description: Uses Language Agent Tree Search (LATS) to explore branching failure trajectories, evaluating compounding post-launch risks.
---

# Scenario Tree Search & Compounding Failures (LATS)

## The Philosophy: Failure is a Chain, Not an Event
Generic AI lists isolated risks: *"Sensors might disconnect."*
PRISM simulates **compounding trajectories**:
```
Event 1: Sensor dropped packet (Sensor disconnected for 90s)
  └── Consequence: Stale app display (Machine shows vacant)
        └── Event 2: User arrives with heavy laundry basket
              └── Consequence: Machine is physically occupied
                    └── User State: Trust eroded, anger spike
                          └── Terminal Outcome: App uninstalled; student reverts to checking in person
```

## Tree Exploration Algorithm
1. **Root**: Initialized with vulnerable assumption $A_0$ and target persona $P$.
2. **Selection**: Select the branch with highest Upper Confidence Bound for Trees (UCT) based on plausibility and severity.
3. **Expansion**: Generate 2-3 plausible environmental perturbations or user behavioral reactions.
4. **Simulation / Rollout**: Step through user friction impact until reaching a `TerminalOutcome`.
5. **Backpropagation**: Update parent node value scores with the terminal severity.
