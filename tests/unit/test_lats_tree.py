"""Deterministic mechanical tests for TASK-3.1, without external model calls."""

from __future__ import annotations

import math
import random
from itertools import repeat

import pytest
from pydantic import ValidationError

from prism.contracts.assumption import Assumption, AssumptionCategory, ValidationStatus
from prism.contracts.product import Persona
from prism.contracts.scenario import FailureStep, TerminalOutcome
from prism.explorer import LATSSearch, ScenarioState, SearchNode


@pytest.fixture
def initial_state():
    return ScenarioState(
        assumption=Assumption(
            id="asm_status",
            product_id="prod_laundry",
            category=AssumptionCategory.TRUST_AND_PERCEPTION,
            statement="Students trust the displayed machine availability.",
            status=ValidationStatus.VULNERABLE,
        ),
        persona=Persona(
            id="student",
            name="Dorm student",
            role_or_context="Carries laundry downstairs",
            friction_tolerance=0.35,
        ),
        supporting_evidence_ids=("ev_stale_status",),
    )


def extend(state, event, *, outcome=None, friction="Frustration increases", evidence=()):
    return ScenarioState(
        assumption=state.assumption,
        persona=state.persona,
        steps=state.steps
        + (
            FailureStep(
                step_number=len(state.steps) + 1,
                event_description=event,
                actor="Student",
                direct_consequence=event,
                emotional_or_friction_impact=friction,
            ),
        ),
        terminal_outcome=outcome,
        supporting_evidence_ids=state.supporting_evidence_ids + evidence,
    )


def never_generate(state):
    pytest.fail("generator must not be called")


def test_node_creation_relationships_and_traceability(initial_state):
    root = SearchNode(initial_state)
    state = extend(initial_state, "Stale display", evidence=("ev_wifi",))
    child = root.add_child(state)
    grandchild = child.add_child(extend(state, "Wasted trip"))

    assert root.parent is None and root.action is None and root.depth == 0
    assert root.children == (child,)
    assert child.parent is root and child.children == (grandchild,)
    assert grandchild.parent is child and grandchild.depth == 2
    assert child.action == state.steps[-1]
    assert child.state.assumption.product_id == "prod_laundry"
    assert child.state.persona.id == "student"
    assert child.state.supporting_evidence_ids == ("ev_stale_status", "ev_wifi")
    assert root.visits == child.visits == 0
    assert root.total_value == root.mean_value == 0
    assert not root.is_terminal
    with pytest.raises(AttributeError):
        child.parent = grandchild
    with pytest.raises(AttributeError):
        root.children = (grandchild,)
    with pytest.raises(ValidationError):
        state.terminal_outcome = TerminalOutcome.TRUST_EROSION


def test_state_rejects_nonconsecutive_steps(initial_state):
    state = extend(initial_state, "Stale display")
    with pytest.raises(ValidationError, match="consecutively numbered"):
        ScenarioState(
            assumption=initial_state.assumption,
            persona=initial_state.persona,
            steps=(state.steps[0].model_copy(update={"step_number": 2}),),
        )


def test_copied_state_cannot_bypass_step_validation_at_tree_boundary(initial_state):
    first = extend(initial_state, "Stale display")
    malformed = first.model_copy(
        update={"steps": (first.steps[0].model_copy(update={"step_number": 7}),)}
    )
    with pytest.raises(ValueError, match="consecutively numbered"):
        SearchNode(malformed)

    engine = LATSSearch(lambda state: [malformed], lambda state: 0.5, max_iterations=1)
    with pytest.raises(ValueError, match="consecutively numbered"):
        engine.search(initial_state)
    assert engine.root.children == () and engine.root.visits == 0


@pytest.mark.parametrize("change", ["assumption", "persona", "prefix", "length", "evidence"])
def test_invalid_extensions_do_not_attach(initial_state, change):
    parent_state = extend(initial_state, "Stale display")
    node = SearchNode(parent_state)
    child = extend(parent_state, "Wasted trip")
    if change == "assumption":
        child = child.model_copy(
            update={
                "assumption": initial_state.assumption.model_copy(update={"id": "other_assumption"})
            }
        )
    elif change == "persona":
        child = child.model_copy(
            update={"persona": initial_state.persona.model_copy(update={"id": "other_persona"})}
        )
    elif change == "prefix":
        child = extend(extend(initial_state, "Different history"), "Wasted trip")
    elif change == "length":
        child = parent_state
    else:
        child = child.model_copy(update={"supporting_evidence_ids": ()})
    with pytest.raises(ValueError):
        node.add_child(child)
    assert node.children == ()


def test_duplicate_children_and_ancestor_cycles(initial_state):
    root = SearchNode(initial_state)
    first = root.add_child(extend(initial_state, "Stale display"))
    assert root.add_child(extend(initial_state, "  STALE   DISPLAY ")) is first
    assert len(root.children) == 1
    second = first.add_child(extend(first.state, "Wasted trip"))
    assert second.add_child(extend(second.state, "Stale display")) is None
    assert second.children == ()
    # Repeated events with changed friction can be meaningful cascades.
    changed = second.add_child(extend(second.state, "Stale display", friction="Trust collapses"))
    assert changed is not None
    terminal = second.add_child(
        extend(second.state, "Stale display", outcome=TerminalOutcome.TRUST_EROSION)
    )
    assert terminal.is_terminal


def test_equivalent_states_in_distinct_branches_keep_their_histories(initial_state):
    root = SearchNode(initial_state)
    left = root.add_child(extend(initial_state, "Stale display"))
    right = root.add_child(extend(initial_state, "Missed notification"))
    left_end = left.add_child(extend(left.state, "Wasted trip"))
    right_end = right.add_child(extend(right.state, "Wasted trip"))
    assert left_end is not right_end
    assert left_end.state.steps != right_end.state.steps
    left_end.backpropagate(0.8)
    assert right_end.visits == right.visits == 0


def test_terminal_nodes_reject_children(initial_state):
    terminal = SearchNode(
        extend(initial_state, "Uninstall", outcome=TerminalOutcome.USER_CHURN_OR_DISUSE)
    )
    assert terminal.is_terminal
    with pytest.raises(ValueError, match="terminal"):
        terminal.add_child(extend(terminal.state, "Should never happen"))
    assert terminal.children == ()


def test_uct_formula_and_global_backpropagation(initial_state):
    root = SearchNode(initial_state)
    left = root.add_child(extend(initial_state, "Stale display"))
    leaf = left.add_child(extend(left.state, "Wasted trip"))
    right = root.add_child(extend(initial_state, "Missed notification"))
    leaf.backpropagate(0.8)
    leaf.backpropagate(0.4)
    right.backpropagate(0.2)

    for node in (left, leaf):
        assert node.visits == 2
        assert node.total_value == pytest.approx(1.2)
        assert node.mean_value == pytest.approx(0.6)
    assert root.visits == 3
    assert root.total_value == pytest.approx(1.4)
    assert left.uct_score(1.5) == pytest.approx(0.6 + 1.5 * math.sqrt(math.log(3) / 2))
    assert right.uct_score(1.5) == pytest.approx(0.2 + 1.5 * math.sqrt(math.log(3)))
    assert leaf.uct_score(0) == pytest.approx(0.6)
    assert root.uct_score(1.5) == root.mean_value


def test_root_and_zero_visit_uct(initial_state):
    root = SearchNode(initial_state)
    child = root.add_child(extend(initial_state, "Stale display"))
    assert root.uct_score() == 0.0
    assert child.uct_score() == math.inf
    assert child.uct_score(0) == math.inf
    child.backpropagate(0.7)
    assert child.uct_score() == 0.7  # log(1) = 0


@pytest.mark.parametrize("value", [-0.1, 1.1, math.nan, math.inf, -math.inf, True, "0.5", None])
def test_invalid_rewards_do_not_change_any_statistics(initial_state, value):
    root = SearchNode(initial_state)
    child = root.add_child(extend(initial_state, "Stale display"))
    with pytest.raises((TypeError, ValueError), match="evaluation value"):
        child.backpropagate(value)
    assert root.visits == child.visits == 0
    assert root.total_value == child.total_value == 0


def test_unvisited_children_are_selected_even_with_no_exploration(initial_state):
    evaluated = []

    def generate(state):
        return [
            extend(state, name, outcome=TerminalOutcome.TRUST_EROSION) for name in ("A", "B", "C")
        ]

    def evaluate(state):
        evaluated.append(state.steps[-1].event_description)
        return 1.0

    engine = LATSSearch(
        generate, evaluate, max_iterations=3, exploration_constant=0, rng=random.Random(10)
    )
    engine.search(initial_state)
    assert sorted(evaluated) == ["A", "B", "C"]
    assert all(child.visits == 1 for child in engine.root.children)


def test_positive_exploration_revisits_lower_value_branches(initial_state):
    def generate(state):
        return [extend(state, name, outcome=TerminalOutcome.TRUST_EROSION) for name in ("A", "B")]

    def run(constant):
        engine = LATSSearch(
            generate,
            lambda state: float(state.steps[-1].event_description == "A"),
            max_iterations=30,
            exploration_constant=constant,
            rng=random.Random(0),
        )
        engine.search(initial_state)
        return {child.action.event_description: child.visits for child in engine.root.children}

    assert run(0)["B"] == 1
    assert run(2)["B"] > 1


def test_seed_replays_ties_rollouts_and_final_choice(initial_state):
    def run(seed):
        evaluated = []

        def generate(state):
            return [extend(state, f"{len(state.steps)}-{i}") for i in range(3)]

        def evaluate(state):
            evaluated.append(tuple(step.event_description for step in state.steps))
            return 0.5

        engine = LATSSearch(
            generate, evaluate, max_iterations=12, max_depth=3, rng=random.Random(seed)
        )
        best = engine.search(initial_state)
        return evaluated, best.state, tuple(child.visits for child in engine.root.children)

    assert run(17) == run(17)
    assert run(17)[0] != run(42)[0]


def test_multistep_rollout_and_best_endpoint_selection(initial_state):
    calls = []
    evaluations = []

    def generate(state):
        calls.append(state)
        if not state.steps:
            return [extend(state, "Stale display"), extend(state, "Missed notification")]
        return [extend(state, "Uninstall", outcome=TerminalOutcome.USER_CHURN_OR_DISUSE)]

    def evaluate(state):
        evaluations.append(state)
        return 0.9 if state.steps[0].event_description == "Stale display" else 0.2

    engine = LATSSearch(generate, evaluate, max_iterations=20, rng=random.Random(4))
    best = engine.search(initial_state)
    assert len(calls) == 3  # Each node expanded only once, terminal nodes never expanded.
    assert len(evaluations) == engine.root.visits == 20
    assert all(len(state.steps) == 2 for state in evaluations)
    assert best.state.steps[0].event_description == "Stale display"
    assert best.depth == 2 and best.is_terminal
    assert best.mean_value == pytest.approx(0.9)
    assert best.parent.parent is engine.root
    assert engine.root.total_value == pytest.approx(
        sum(
            0.9 if state.steps[0].event_description == "Stale display" else 0.2
            for state in evaluations
        )
    )


def test_final_selection_uses_mean_not_best_single_sample(initial_state):
    values = {"A": iter([1.0, 0.0, 0.0]), "B": repeat(0.6)}

    def generate(state):
        return [extend(state, name, outcome=TerminalOutcome.TRUST_EROSION) for name in values]

    engine = LATSSearch(
        generate,
        lambda state: next(values[state.steps[-1].event_description]),
        max_iterations=6,
        exploration_constant=100,
        rng=random.Random(0),
    )
    best = engine.search(initial_state)
    assert [child.visits for child in engine.root.children] == [3, 3]
    assert best.action.event_description == "B"
    assert best.mean_value == pytest.approx(0.6)


def test_final_selection_excludes_unvisited_nodes_with_infinite_uct(initial_state):
    engine = LATSSearch(
        lambda state: [extend(state, event) for event in ("A", "B", "C")],
        lambda state: 0.0,
        max_depth=1,
        max_iterations=1,
        rng=random.Random(0),
    )
    best = engine.search(initial_state)
    assert best is not engine.root and best.visits == 1
    assert sum(child.uct_score() == math.inf for child in engine.root.children) == 2


@pytest.mark.parametrize("depth", [0, 1, 4])
def test_depth_cutoffs_are_evaluated_as_incomplete(initial_state, depth):
    generated = []
    evaluated = []

    def generate(state):
        generated.append(state)
        return [extend(state, f"Failure {len(state.steps) + 1}")]

    def evaluate(state):
        evaluated.append(state)
        assert state.terminal_outcome is None
        return 0.3

    engine = LATSSearch(generate, evaluate, max_iterations=7, max_depth=depth)
    best = engine.search(initial_state)
    assert len(generated) == depth
    assert len(evaluated) == engine.root.visits == 7
    assert best.depth == len(best.state.steps) == depth
    assert not best.is_terminal and best.children == ()
    assert best.mean_value == pytest.approx(0.3)


def test_initial_prefix_depth_is_relative_to_search_root(initial_state):
    prefix = extend(initial_state, "Stale display")
    engine = LATSSearch(
        lambda state: [extend(state, "Wasted trip")],
        lambda state: 0.4,
        max_iterations=1,
        max_depth=1,
    )
    best = engine.search(prefix)
    assert best.depth == 1 and len(best.state.steps) == 2
    assert engine.root.depth == 0 and engine.root.action is None


@pytest.mark.parametrize("iterations", [0, 1, 5])
def test_iteration_limit_and_empty_generator(initial_state, iterations):
    generated = []
    evaluated = []

    def generate(state):
        generated.append(state)
        return []

    def evaluate(state):
        evaluated.append(state)
        return 0.25

    engine = LATSSearch(generate, evaluate, max_iterations=iterations)
    best = engine.search(initial_state)
    assert best is engine.root
    assert best.visits == len(evaluated) == iterations
    assert len(generated) == min(1, iterations)
    assert not best.is_terminal


def test_terminal_root_is_evaluated_without_expansion(initial_state):
    terminal = extend(initial_state, "Uninstall", outcome=TerminalOutcome.USER_CHURN_OR_DISUSE)
    engine = LATSSearch(never_generate, lambda state: 0.85, max_iterations=4)
    best = engine.search(terminal)
    assert best is engine.root and best.is_terminal
    assert best.visits == 4 and best.mean_value == 0.85


def test_infinite_duplicate_generator_is_bounded(initial_state):
    consumed = []

    def generate(state):
        child = extend(state, "Stale display", outcome=TerminalOutcome.TRUST_EROSION)
        while True:
            consumed.append(child)
            yield child

    engine = LATSSearch(generate, lambda state: 0.5, max_children=3, max_iterations=5)
    engine.search(initial_state)
    assert len(consumed) == 3
    assert len(engine.root.children) == 1


def test_repeated_state_rollout_stops_before_depth_limit(initial_state):
    generated = []

    def generate(state):
        generated.append(state)
        event = "A" if len(state.steps) % 2 == 0 else "B"
        return repeat(extend(state, event))

    engine = LATSSearch(
        generate, lambda state: 0.2, max_depth=100, max_iterations=5, max_children=2
    )
    best = engine.search(initial_state)
    assert best.depth == 2 and not best.is_terminal
    assert len(generated) == 3
    assert best.children == ()


def test_custom_state_key_can_detect_return_to_root(initial_state):
    engine = LATSSearch(
        lambda state: repeat(extend(state, "Different wording, same world")),
        lambda state: 0.1,
        state_key=lambda state: "unchanged-world",
        max_iterations=2,
    )
    best = engine.search(initial_state)
    assert best is engine.root and best.children == () and best.visits == 2


def test_incomplete_and_terminal_endpoints_use_injected_scores(initial_state):
    def generate(state):
        if state.steps:
            return []
        return [
            extend(state, "Incomplete"),
            extend(state, "Terminal", outcome=TerminalOutcome.TRUST_EROSION),
        ]

    engine = LATSSearch(
        generate,
        lambda state: 0.9 if not state.terminal_outcome else 0.2,
        max_iterations=4,
        rng=random.Random(0),
    )
    best = engine.search(initial_state)
    assert not best.is_terminal
    assert best.action.event_description == "Incomplete"


@pytest.mark.parametrize("source", ["generator_call", "generator_iteration", "evaluator"])
def test_collaborator_failures_propagate_without_backup(initial_state, source):
    error = RuntimeError("collaborator failed")

    def failing_iterator(state):
        yield extend(state, "Stale display")
        raise error

    def generate(state):
        if source == "generator_call":
            raise error
        if source == "generator_iteration":
            return failing_iterator(state)
        return []

    def evaluate(state):
        raise error

    engine = LATSSearch(generate, evaluate, max_iterations=2)
    with pytest.raises(RuntimeError) as caught:
        engine.search(initial_state)
    assert caught.value is error
    assert engine.root.visits == 0 and engine.root.total_value == 0


def test_failed_evaluation_preserves_previous_successful_iteration(initial_state):
    evaluations = iter([0.8, math.nan])
    engine = LATSSearch(lambda state: [], lambda state: next(evaluations), max_iterations=2)
    with pytest.raises(ValueError, match="evaluation value"):
        engine.search(initial_state)
    assert engine.root.visits == 1 and engine.root.total_value == 0.8


def test_malformed_generator_extension_is_rejected(initial_state):
    engine = LATSSearch(lambda state: repeat(state), lambda state: 0.8, max_iterations=1)
    with pytest.raises(ValueError, match="append exactly one"):
        engine.search(initial_state)
    assert engine.root.visits == 0 and engine.root.children == ()


def test_search_reuse_starts_a_fresh_tree(initial_state):
    engine = LATSSearch(lambda state: [], lambda state: 0.5, max_iterations=2)
    first = engine.search(initial_state)
    second = engine.search(initial_state)
    assert first is not second
    assert first.visits == second.visits == 2


@pytest.mark.parametrize(
    "options",
    [
        {"max_iterations": -1},
        {"max_iterations": 1.5},
        {"max_iterations": True},
        {"max_depth": -1},
        {"max_depth": "2"},
        {"max_depth": False},
        {"max_children": 0},
        {"max_children": 2.5},
        {"max_children": True},
        {"exploration_constant": -1},
        {"exploration_constant": math.nan},
        {"exploration_constant": math.inf},
        {"exploration_constant": "1"},
        {"exploration_constant": True},
        {"state_key": None},
        {"rng": 42},
    ],
)
def test_invalid_search_configuration_fails_early(options):
    with pytest.raises((TypeError, ValueError)):
        LATSSearch(never_generate, lambda state: 0.5, **options)


def test_extreme_integer_numeric_inputs_fail_cleanly(initial_state):
    huge = 10**1000
    with pytest.raises(ValueError, match="exploration_constant"):
        LATSSearch(never_generate, lambda state: 0.5, exploration_constant=huge)
    with pytest.raises(ValueError, match="exploration_constant"):
        SearchNode(initial_state).uct_score(huge)
    with pytest.raises(ValueError, match="evaluation value"):
        SearchNode(initial_state).backpropagate(huge)


@pytest.mark.parametrize("value", [-1, math.nan, math.inf, True, "2"])
def test_uct_rejects_invalid_exploration_constant(initial_state, value):
    with pytest.raises((TypeError, ValueError), match="exploration_constant"):
        SearchNode(initial_state).uct_score(value)


def test_collaborators_must_be_callable():
    with pytest.raises(TypeError, match="callable"):
        LATSSearch(None, lambda state: 0.5)
    with pytest.raises(TypeError, match="callable"):
        LATSSearch(never_generate, None)
