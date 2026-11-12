"""Bounded LATS search over cascading failures, independent of model providers.

TASK-3.2 supplies transitions and TASK-3.3 supplies the value function. Higher
values mean more consequential/plausible risk, not product success. A rollout's
value is propagated unchanged to every ancestor (there are no opposing players).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Hashable, Iterable
from itertools import islice
from typing import Self

from pydantic import Field, model_validator

from prism.contracts.assumption import Assumption
from prism.contracts.base import PrismContract
from prism.contracts.product import Persona
from prism.contracts.scenario import FailureStep, TerminalOutcome


class ScenarioState(PrismContract):
    """Immutable input to generation/evaluation, including an unfinished path.

    Reuses the existing assumption, persona, step and outcome contracts. Unlike
    FailureTrajectory this is a search prefix: it need not have an outcome or
    severity/plausibility scores. Evidence IDs refer to the existing EvidenceStore.
    No missing outcome is invented when a search budget is exhausted.
    """

    assumption: Assumption
    persona: Persona
    steps: tuple[FailureStep, ...] = Field(default_factory=tuple)
    terminal_outcome: TerminalOutcome | None = None
    supporting_evidence_ids: tuple[str, ...] = Field(default_factory=tuple)

    @model_validator(mode="after")
    def _validate_steps(self) -> Self:
        if any(step.step_number != i for i, step in enumerate(self.steps, start=1)):
            raise ValueError("steps must be consecutively numbered starting at 1")
        return self


def _state_key(state: ScenarioState) -> Hashable:
    """Conservative textual identity; numbering and evidence are not world state.

    PRISM has no canonical world-state ID. Compare the most recent transition's
    actor, event, consequence and friction, ignoring case/whitespace. Different
    friction is significant: repeated events can legitimately compound harm.
    Include the outcome so an actual terminal failure is distinct from a prefix.
    Applications with richer state semantics may inject a replacement key.
    """
    if not state.steps:
        return (None, state.terminal_outcome)
    step = state.steps[-1]
    return (
        *(
            " ".join(text.casefold().split())
            for text in (
                step.actor,
                step.event_description,
                step.direct_consequence,
                step.emotional_or_friction_impact,
            )
        ),
        state.terminal_outcome,
    )


def _validate_exploration_constant(value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("exploration_constant must be a finite non-negative number")
    # math.isfinite() raises OverflowError on integers larger than a float.
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or value < 0:
        raise ValueError("exploration_constant must be a finite non-negative number")


class SearchNode:
    """A trajectory prefix with read-only topology and mutable search statistics.

    Create a root from ScenarioState, then use add_child to extend it by exactly
    one FailureStep. Depth counts edges from this root, even when the initial
    state already contains a prefix. State keys are cached and must be hashable
    and deterministic. Equivalent states on separate branches remain separate
    nodes so their histories and visit statistics are never conflated.
    """

    def __init__(
        self,
        state: ScenarioState,
        *,
        state_key: Callable[[ScenarioState], Hashable] = _state_key,
    ) -> None:
        if not isinstance(state, ScenarioState):
            raise TypeError("state must be a ScenarioState")
        # Pydantic's model_copy(update=...) skips validation. Check the path at
        # this public boundary so a malformed generator cannot enter the tree.
        if any(step.step_number != i for i, step in enumerate(state.steps, start=1)):
            raise ValueError("state steps must be consecutively numbered starting at 1")
        self._state = state
        self._state_key = state_key
        self._key = state_key(state)
        hash(self._key)
        self._parent: SearchNode | None = None
        self._children: list[SearchNode] = []
        self._depth = 0
        self._visits = 0
        self._evaluations = 0
        self._total_value = 0.0
        self._expanded = False

    @property
    def state(self) -> ScenarioState:
        return self._state

    @property
    def action(self) -> FailureStep | None:
        """Transition from the parent; roots have no incoming action."""
        return self.state.steps[-1] if self.parent is not None else None

    @property
    def parent(self) -> SearchNode | None:
        return self._parent

    @property
    def children(self) -> tuple[SearchNode, ...]:
        return tuple(self._children)

    @property
    def depth(self) -> int:
        return self._depth

    @property
    def visits(self) -> int:
        return self._visits

    @property
    def evaluations(self) -> int:
        """Number of evaluations performed at this node, excluding descendant backups."""
        return self._evaluations

    @property
    def total_value(self) -> float:
        return self._total_value

    @property
    def mean_value(self) -> float:
        return self.total_value / self.visits if self.visits else 0.0

    @property
    def is_terminal(self) -> bool:
        """A domain outcome, distinct from an incomplete depth/dead-end cutoff."""
        return self.state.terminal_outcome is not None

    def add_child(self, state: ScenarioState) -> SearchNode | None:
        """Attach one valid extension; return an existing sibling for duplicates.

        Ancestor repetitions are pruned (None). The first representative of an
        equivalent sibling state retains its evidence metadata. Malformed
        extensions raise ValueError; no node is attached on validation failure.
        """
        if self.is_terminal:
            raise ValueError("terminal nodes cannot have children")
        if state.assumption != self.state.assumption or state.persona != self.state.persona:
            raise ValueError("a child must preserve its assumption and persona")
        if len(state.steps) != len(self.state.steps) + 1 or state.steps[:-1] != self.state.steps:
            raise ValueError("a child must append exactly one FailureStep to its parent")
        if not set(self.state.supporting_evidence_ids).issubset(state.supporting_evidence_ids):
            raise ValueError("a child must preserve its parent's supporting evidence IDs")

        child = SearchNode(state, state_key=self._state_key)
        ancestor: SearchNode | None = self
        while ancestor is not None:
            if child._key == ancestor._key:
                return None
            ancestor = ancestor.parent
        for sibling in self._children:
            if sibling._key == child._key:
                return sibling
        child._parent = self
        child._depth = self.depth + 1
        self._children.append(child)
        return child

    def uct_score(self, exploration_constant: float = math.sqrt(2.0)) -> float:
        """Mean value + c * sqrt(log(max(1, parent visits)) / visits).

        Unvisited non-root nodes receive +infinity, including when c=0. A root
        has no parent exploration term and returns its mean (zero if unvisited).
        """
        _validate_exploration_constant(exploration_constant)
        if self.parent is None:
            return self.mean_value
        if self.visits == 0:
            return math.inf
        return self.mean_value + exploration_constant * math.sqrt(
            math.log(max(1, self.parent.visits)) / self.visits
        )

    def backpropagate(self, value: float) -> None:
        """Record one finite [0, 1] risk value at this node and every ancestor."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("evaluation value must be a finite number in [0, 1]")
        if not 0.0 <= value <= 1.0 or not math.isfinite(value):
            raise ValueError("evaluation value must be a finite number in [0, 1]")
        self._evaluations += 1
        node: SearchNode | None = self
        while node is not None:
            node._visits += 1
            node._total_value += value
            node = node.parent


class LATSSearch:
    """Synchronous UCT selection, bounded expansion, rollout and backpropagation.

    generate(state) yields single-step extensions as ScenarioState objects.
    It is called once per expanded node. At most max_children *candidates* are
    consumed, including duplicates/cycles, so even an endlessly repeating
    iterator is bounded. A collaborator that blocks inside a call/next() must
    supply its own timeout. evaluate(state) returns a finite [0, 1] risk value;
    it scores both terminal failures and incomplete depth/dead-end cutoffs.
    No default scoring formula is invented ahead of TASK-3.3.

    Each iteration selects by UCT, then rolls out using uniform random choices
    until a terminal/depth/dead-end cutoff, retaining expanded nodes in the tree.
    Exactly one evaluation and backup occur per successful iteration. Errors
    propagate without fabricated rewards, like structured provider failures in
    ReAct. Completed earlier iterations remain inspectable via root.

    The result is the evaluated endpoint with highest mean risk (no exploration
    bonus); incomplete endpoints compete using the evaluator's explicit score.
    With zero iterations the unevaluated root is returned. Ties and rollouts use
    only rng; inject random.Random(seed) and deterministic collaborators to replay
    a run. Each search creates a fresh tree but continues the RNG's stream.
    """

    def __init__(
        self,
        generate: Callable[[ScenarioState], Iterable[ScenarioState]],
        evaluate: Callable[[ScenarioState], float],
        *,
        max_iterations: int = 100,
        max_depth: int = 5,
        max_children: int = 3,
        exploration_constant: float = math.sqrt(2.0),
        rng: random.Random | None = None,
        state_key: Callable[[ScenarioState], Hashable] = _state_key,
    ) -> None:
        for name, value, minimum in (
            ("max_iterations", max_iterations, 0),
            ("max_depth", max_depth, 0),
            ("max_children", max_children, 1),
        ):
            if type(value) is not int:
                raise TypeError(f"{name} must be an integer >= {minimum}")
            if value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
        _validate_exploration_constant(exploration_constant)
        if not all(callable(fn) for fn in (generate, evaluate, state_key)):
            raise TypeError("generate, evaluate and state_key must be callable")
        if rng is not None and not isinstance(rng, random.Random):
            raise TypeError("rng must be an instance of random.Random")
        self.generate = generate
        self.evaluate = evaluate
        self.max_iterations = max_iterations
        self.max_depth = max_depth
        self.max_children = max_children
        self.exploration_constant = exploration_constant
        self.rng = rng if rng is not None else random.Random()
        self.state_key = state_key
        self.root: SearchNode | None = None

    def search(self, initial_state: ScenarioState) -> SearchNode:
        """Search a fresh tree; return its best evaluated trajectory endpoint."""
        root = SearchNode(initial_state, state_key=self.state_key)
        self.root = root
        endpoints: dict[SearchNode, None] = {}
        for _ in range(self.max_iterations):
            node = root
            # Selection: unvisited children outrank every visited child.
            while not self._at_limit(node) and node._expanded and node.children:
                node = self._choose(
                    node.children, lambda child: child.uct_score(self.exploration_constant)
                )
                if node.visits == 0:
                    break
            # Expansion + rollout: retain the path for traceability and backup.
            while not self._at_limit(node):
                self._expand(node)
                if not node.children:
                    break
                node = self.rng.choice(node.children)
            value = self.evaluate(node.state)
            node.backpropagate(value)
            endpoints[node] = None
        return self._choose(tuple(endpoints), lambda node: node.mean_value) if endpoints else root

    def _at_limit(self, node: SearchNode) -> bool:
        return node.is_terminal or node.depth >= self.max_depth

    def _expand(self, node: SearchNode) -> None:
        if node._expanded:
            return
        for state in islice(self.generate(node.state), self.max_children):
            node.add_child(state)
        node._expanded = True

    def _choose(
        self, nodes: tuple[SearchNode, ...], score: Callable[[SearchNode], float]
    ) -> SearchNode:
        scores = [score(node) for node in nodes]
        best = max(scores)
        return self.rng.choice([node for node, value in zip(nodes, scores) if value == best])
