"""Tests for the reproduction of Donnelly and Sheppard (2011)."""

import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from musicai.evo.donnelly2011 import (
    OPERATORS,
    Anticipation,
    Arpeggiate,
    Chromosome,
    Config,
    Delay,
    FreeParts,
    LowerNeighbor,
    MergeNotes,
    RandomLeap,
    Split,
    UpperNeighbor,
    _perturb,
    _split_at,
    crossover,
    duplication,
    inversion,
    mutation_rules,
    run,
)
from musicai.fitness import RuleSet
from musicai.fitness.donnelly2011 import (
    PAPER_RANGES,
    FinalCadence,
    LeapHeight,
    ParallelFifths,
    ParallelOctaves,
    RhythmicVariation,
    StepwiseMotion,
    VerticalConsonance,
    VoiceCrossing,
    donnelly2011_rules,
)
from musicai.score import Score, Voice
from musicai.theory import Pitch

GENOME = FreeParts()
SCALE = {p.semitones for p in GENOME.scale}
seeds = st.integers(0, 2**32 - 1)


def _grow(seed: int, steps: int = 12) -> Chromosome:
    """A chromosome grown from the first chord by random operators."""
    rng = random.Random(seed)
    g = GENOME.initial(rng)
    rules = mutation_rules()
    for _ in range(steps):
        op = rng.choice(OPERATORS)
        if op == "mutation":
            g = rng.choice(rules)(GENOME, g, rng)
        elif op == "crossover":
            g = crossover(GENOME, g, GENOME.initial(rng), rng)[0]
        elif op == "inversion":
            g = inversion(GENOME, g, rng)
        else:
            g = duplication(GENOME, g, rng)
    return g


def _valid(g: Chromosome) -> bool:
    return len(g) == 4 and all(
        part and all(p.semitones in SCALE and 1 <= d <= 8 for p, d in part) for part in g
    )


# ---------------------------------------------------------------- genome
def test_genome_basics() -> None:
    assert GENOME.parts == 4
    assert GENOME.ranges == PAPER_RANGES
    assert repr(GENOME) == "FreeParts(4 parts in C major)"
    assert [str(r.low) for r in PAPER_RANGES] == ["E4", "G3", "C3", "E2"]
    assert [str(r.high) for r in PAPER_RANGES] == ["C6", "E5", "G4", "E4"]


@given(seeds)
def test_initial_is_one_tonic_chord(seed: int) -> None:
    g = GENOME.initial(random.Random(seed))
    assert [len(p) for p in g] == [1, 1, 1, 1]
    assert all(d == 8 for ((_, d),) in g)
    assert g[3][0][0].pitch_name.name == "C"
    for k, ((p, _),) in enumerate(g):
        assert p in PAPER_RANGES[k]
        assert p.pitch_name.name in {"C", "E", "G"}


@settings(max_examples=50)
@given(seeds)
def test_grown_chromosomes_stay_valid_and_round_trip(seed: int) -> None:
    g = _grow(seed)
    assert _valid(g)
    assert GENOME.encode(GENOME.decode(g)) == g


def test_encode_rejects_fractional_units() -> None:
    with pytest.raises(ValueError, match="whole number"):
        GENOME.encode(Score([Voice("C4s")]))


@given(st.lists(st.integers(1, 8), min_size=1, max_size=6), st.integers(0, 50))
def test_split_at_preserves_time(durs: list[int], t: int) -> None:
    part = tuple((Pitch("C4"), d) for d in durs)
    head, tail = _split_at(part, t)
    assert FreeParts.length(head) == min(t, sum(durs))
    assert FreeParts.length(head) + FreeParts.length(tail) == sum(durs)


# ---------------------------------------------------------------- mutation rules
PRESERVING = [Split(), Arpeggiate(), RandomLeap(), UpperNeighbor(), LowerNeighbor(),
              Anticipation(), Delay()]  # fmt: skip


@pytest.mark.parametrize("rule", PRESERVING, ids=repr)
@settings(max_examples=30)
@given(seed=seeds)
def test_rules_that_keep_each_parts_length(rule: object, seed: int) -> None:
    g = _grow(seed)
    m = rule(GENOME, g, random.Random(seed))  # type: ignore[operator]
    assert [FreeParts.length(p) for p in m] == [FreeParts.length(p) for p in g]
    assert _valid(m)


def test_rule_names_and_equality() -> None:
    names = [m.name for m in mutation_rules()]
    assert len(names) == len(set(names)) == 11
    assert Split() == Split()
    assert Split() != Delay()
    assert len({Split(), Split(), Delay()}) == 2
    assert repr(Split()) == "Split()"


def test_rules_that_cannot_apply_leave_the_part() -> None:
    one = ((Pitch("C4"), 1),)
    rng = random.Random(0)
    for rule in mutation_rules():
        if rule.name not in ("repeat", "leap"):
            assert rule.apply(GENOME, 2, one, rng) == one, rule
    step = ((Pitch("C4"), 2), (Pitch("D4"), 2))
    assert mutation_rules()[8].apply(GENOME, 2, step, rng) == step  # passing tones
    assert MergeNotes().apply(GENOME, 2, step, rng) == step


def test_passing_tones_descend() -> None:
    genes = ((Pitch("G4"), 4), (Pitch("C4"), 4))
    out = mutation_rules()[8].apply(GENOME, 2, genes, random.Random(0))
    assert [str(p) for p, _ in out] == ["G4", "F4", "E4", "D4", "C4"]


# ---------------------------------------------------------------- other operators
@given(seeds)
def test_crossover_conserves_time(seed: int) -> None:
    rng = random.Random(seed)
    a, b = _grow(seed), _grow(seed + 1)
    c, d = crossover(GENOME, a, b, rng)
    for k in range(4):
        before = FreeParts.length(a[k]) + FreeParts.length(b[k])
        after = FreeParts.length(c[k]) + FreeParts.length(d[k])
        assert after >= before  # equal unless an empty part was refilled
    assert _valid(c)
    assert _valid(d)


@given(seeds)
def test_inversion_keeps_length_and_pitches(seed: int) -> None:
    g = _grow(seed)
    m = inversion(GENOME, g, random.Random(seed))
    for a, b in zip(g, m, strict=True):
        assert FreeParts.length(a) == FreeParts.length(b)
        assert {p for p, _ in a} == {p for p, _ in b}


@given(seeds)
def test_duplication_grows_by_less_than_a_whole_note(seed: int) -> None:
    g = _grow(seed)
    m = duplication(GENOME, g, random.Random(seed))
    growth = [FreeParts.length(b) - FreeParts.length(a) for a, b in zip(g, m, strict=True)]
    assert all(0 <= x < 8 for x in growth)
    assert max(growth) > 0 or max(FreeParts.length(p) for p in g) < 8


@given(st.lists(st.floats(0, 1), min_size=2, max_size=11).filter(lambda r: sum(r) > 0), seeds)
def test_perturb_is_a_distribution(rates: list[float], seed: int) -> None:
    total = sum(rates)
    norm = [r / total for r in rates]
    out = _perturb(norm, 0.1, random.Random(seed))
    assert sum(out) == pytest.approx(1)
    assert all(r >= 0 for r in out)
    assert sum(abs(x - y) > 1e-12 for x, y in zip(norm, out, strict=True)) <= len(norm)


def test_perturb_never_returns_all_zero() -> None:
    assert _perturb([1.0, 0.0], 2.0, random.Random(3)) in ((0.5, 0.5), (1.0, 0.0))


# ---------------------------------------------------------------- fitness
def test_rule_set_groups_sum_to_three() -> None:
    rules = donnelly2011_rules()
    assert len(rules) == 15
    assert sum(rules.weights) == pytest.approx(3)
    assert rules.empty == 1.0
    assert donnelly2011_rules(empty=0).empty == 0.0
    perfect = Score(
        Voice("E5e D5e C5q B4h C5w") | Voice("G4e G4e A4q G4h G4w")
        | Voice("C4e B3e A3q D4h E4w") | Voice("C3e G3e F3q G3h C3w")
    )  # fmt: skip
    report = rules.evaluate(perfect)
    assert report.fitness == report.weighted_sum
    groups = [sum(w * s for w, s in zip(rules.weights[i:j], report.scores[i:j], strict=True))
              for i, j in ((0, 10), (10, 13), (13, 15))]  # fmt: skip
    assert all(0 <= x <= 1 + 1e-9 for x in groups)
    assert report.fitness == pytest.approx(sum(groups))


def test_sum_aggregate_and_errors() -> None:
    rules = RuleSet({LeapHeight(): 2.0}, aggregate="sum")
    assert rules(Score([Voice("C4q E5q")])) == 0.0
    assert rules(Score([Voice("C4q E4q")])) == 2.0
    with pytest.raises(ValueError, match="'sum'"):
        RuleSet([LeapHeight()], aggregate="mean")


def test_empty_rules_score_as_configured() -> None:
    chord = Score(Voice("C5w") | Voice("C4w"))
    one = donnelly2011_rules().evaluate(chord)
    zero = donnelly2011_rules(empty=0).evaluate(chord)
    assert one["leap-height"].opportunities == 0
    assert one.scores[4] == 1.0
    assert zero.scores[4] == 0.0
    assert one.fitness > zero.fitness


def test_harmonic_rules() -> None:
    fifths = Score(Voice("G4h A4h") | Voice("C4h D4h"))
    assert len(ParallelFifths()(fifths)) == 1
    assert len(ParallelOctaves()(fifths)) == 0
    held = Score(Voice("C5h C5h") | Voice("C4h C4h"))
    assert ParallelOctaves()(held).opportunities == 0
    assert len(VerticalConsonance()(Score(Voice("B4w") | Voice("F4w")))) == 1  # A4
    assert len(VerticalConsonance()(Score(Voice("F5w") | Voice("B4w")))) == 0  # d5
    assert len(VoiceCrossing()(Score(Voice("C4w") | Voice("rw")))) == 0


def test_melodic_and_rhythm_rules() -> None:
    assert FinalCadence()(Score([Voice("C3w")])).score == 0.0
    assert FinalCadence()(Score(Voice("C5h") | Voice("G2h C3h"))).score == 0.5
    assert StepwiseMotion()(Score([Voice("C4w")])).opportunities == 0
    assert len(RhythmicVariation()(Score([Voice("C4q. C4e C4h C4w")]))) == 1


# ---------------------------------------------------------------- GA
def test_run_is_reproducible_and_elitist() -> None:
    cfg = Config(population=30, max_generations=4, tolerance=0)
    a, b = run(cfg, seed=5), run(cfg, seed=5)
    assert a.genotype == b.genotype
    bests = [g.best for g in a.history]
    assert bests == sorted(bests)
    assert a.generations == 4
    assert a.evaluations > 30
    assert sum(a.history[-1].operators) == pytest.approx(1)
    assert sum(a.history[-1].rules) == pytest.approx(1)


def test_run_stops_when_the_mean_settles() -> None:
    r = run(Config(population=20, tolerance=10), seed=1)
    assert r.generations == 1
    r = run(Config(population=20, tolerance=10, min_generations=3), seed=1)
    assert r.generations == 3
