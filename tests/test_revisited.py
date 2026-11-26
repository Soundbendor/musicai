"""Tests for the revisited 2011 GA and its form rules."""

import random
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.evo.donnelly2011 import OPERATORS, FreeParts
from musicai.evo.revisited import Config, match_probabilities, run
from musicai.fitness.form import EndTogether, FinalDownbeat, TargetLength
from musicai.fitness.revisited import HarmonicCadence, revisited_rules
from musicai.score import Score, Voice

GENOME = FreeParts()


# ---------------------------------------------------------------- form rules
@pytest.mark.parametrize(
    ("voices", "length", "score"),
    [(["C4w"], 1, 1.0), (["C4w"], 4, 0.25), (["C4w C4w C4w C4w C4w C4w"], 4, 0.5),
     (["C4w C4w C4w C4w C4w C4w C4w C4w C4w"], 4, 0.0)],
)  # fmt: skip
def test_target_length_is_graded(voices: list[str], length: int, score: float) -> None:
    assert TargetLength(Fraction(length))(Score([Voice(v) for v in voices])).score == score


def test_end_together() -> None:
    assert EndTogether()(Score(Voice("C5w") | Voice("C4w"))).score == 1.0
    r = EndTogether()(Score(Voice("C5w C5w") | Voice("C4w") | Voice("C3w C3w")))
    assert r.opportunities == 3
    assert r.score == pytest.approx(1 - 0.5 / 3)
    assert EndTogether()(Score([Voice("rw")])).opportunities in (0, 1)


def test_final_downbeat() -> None:
    good = Score(Voice("D5w C5w") | Voice("B4w C5w") | Voice("G2w C3w"), meter="4/4")
    assert FinalDownbeat()(good).score == 1.0
    apart = Score(Voice("D5h C5h C5w") | Voice("G2w C3w"), meter="4/4")
    assert FinalDownbeat()(apart).score == 1.0  # both last notes start at 1
    short = Score(Voice("D5w C5q") | Voice("G2w C3q"), meter="4/4")
    assert FinalDownbeat()(short).score == 0.0
    offbeat = Score(Voice("D5h. C5w") | Voice("G2h. C3w"), meter="4/4")
    assert next(v.message for v in FinalDownbeat()(offbeat)).endswith("off the downbeat")
    staggered = Score(Voice("D5w C5w") | Voice("B4w C5w") | Voice("G2h. C3h+q"), meter="4/4")
    msgs = [v.message for v in FinalDownbeat()(staggered)]
    assert msgs == ["voice 2 starts its last note off the downbeat",
                    "voice 0 starts its last note apart from the bass",
                    "voice 1 starts its last note apart from the bass"]  # fmt: skip


def test_revisited_rules_groups() -> None:
    rules = revisited_rules()
    assert len(rules) == 29
    assert sum(rules.weights) == pytest.approx(5)
    assert rules.empty == 0.0
    names = [r.name for r in rules.rules]
    assert len(set(names)) == len(names)
    assert {"final-cadence", "harmonic-cadence", "adjacent-crossing", "target-length"} <= set(names)
    assert HarmonicCadence().name == "harmonic-cadence"
    assert revisited_rules(2).rules[26] == TargetLength(Fraction(2))


def test_revisited_rules_reward_growth() -> None:
    rules = revisited_rules()
    chord = Score(Voice("E4w") | Voice("C4w") | Voice("G3w") | Voice("C3w"))
    phrase = Score(
        Voice("E4h D4h E4h F4h G4h F4h E4w D4w C4w")
        | Voice("C4h B3h C4h C4h C4h C4h C4w B3w G3w")
        | Voice("G3h G3h G3h A3h G3h A3h G3w G3w E3w")
        | Voice("C3h G2h C3h F2h E2h F2h C3w G2w C3w"),
        meter="4/4",
    )
    assert rules(phrase) > rules(chord)


# ---------------------------------------------------------------- credit
@given(
    st.lists(st.floats(0, 10), min_size=2, max_size=11),
    st.floats(0, 1),
    st.floats(0, 0.09),
)
def test_match_probabilities_is_a_distribution(
    rewards: list[float], beta: float, floor: float
) -> None:
    rates = [1 / len(rewards)] * len(rewards)
    out = match_probabilities(rates, rewards, beta, floor)
    assert sum(out) == pytest.approx(1)
    assert all(p >= min(floor, 1 / len(rewards)) - 1e-9 for p in out)


def test_match_probabilities_converges_to_shares() -> None:
    rates: tuple[float, ...] = (0.25, 0.25, 0.25, 0.25)
    for _ in range(200):
        rates = match_probabilities(rates, [6.0, 2.0, 0.0, 0.0], 0.3, 0.05)
    assert rates == pytest.approx((0.05 + 0.8 * 0.75, 0.05 + 0.8 * 0.25, 0.05, 0.05))


# ---------------------------------------------------------------- GA
def test_config_validates_credit() -> None:
    with pytest.raises(ValueError, match="credit"):
        Config(credit="bandit")


def test_run_is_reproducible_elitist_and_adapts() -> None:
    cfg = Config(population=30, generations=5, credit="matching")
    a, b = run(cfg, seed=3), run(cfg, seed=3)
    assert a.genotype == b.genotype
    bests = [g.best for g in a.history]
    assert bests == sorted(bests)
    assert a.generations == 5
    assert a.history[0].operators == cfg.operator_rates
    assert a.history[-1].operators != cfg.operator_rates
    assert sum(a.history[-1].operators) == pytest.approx(1)
    assert sum(a.history[-1].rules) == pytest.approx(1)
    assert len(a.history[-1].rewards) == len(OPERATORS)
    assert a.history[-1].genotype == a.genotype
    assert a.fitness == a.history[-1].best


def test_fixed_rates_stay_fixed() -> None:
    r = run(Config(population=20, generations=3), seed=0)
    assert all(g.operators == (0.4, 0.2, 0.2, 0.2) for g in r.history)


def test_callback_can_stop_and_patience_stops() -> None:
    r = run(Config(population=20, generations=50), seed=1, callback=lambda g: g.generation >= 2)
    assert r.generations == 2
    r = run(Config(population=20, generations=50, patience=1), seed=1)
    assert r.generations < 50


def test_custom_fitness_and_genome() -> None:
    r = run(Config(population=10, generations=2), genome=FreeParts(), fitness=lambda s: 1.0,
            seed=random.Random(0).randrange(10))  # fmt: skip
    assert r.fitness == 1.0
    assert all(g.rewards == (0.0,) * 4 for g in r.history)
