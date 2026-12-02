"""Audit: the 2011 reproduction, the revisited GA and the DEAP adapter (bug hunt, 2026-12)."""

import random

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from musicai.evo import donnelly2011 as d11
from musicai.evo import revisited
from musicai.fitness.donnelly2011 import donnelly2011_rules
from musicai.theory import Duration, Interval, Key

KEYS = ["C major", "G major", "F major", "A minor", "D minor"]


def valid(genome: d11.FreeParts, g: d11.Chromosome, key: Key) -> None:
    from fractions import Fraction  # noqa: PLC0415

    assert len(g) == 4
    for part in g:
        assert part, "empty part"
        for pitch, units in part:
            assert isinstance(units, int)
            assert 1 <= units <= 8
            # Minor keys use harmonic minor (VoiceRange.pitches, leading_tone=True).
            assert pitch in genome.scale, (pitch, key)
            assert pitch.pitch_name in key.scale or pitch.pitch_name == key.tonic + Interval("M7")
    s = genome.decode(g)
    assert len(s.voices) == 4
    for v, part in zip(s.voices, g, strict=True):
        assert v.duration == Duration(Fraction(sum(u for _, u in part), 8))


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.integers(0, 10**6), st.sampled_from(KEYS), st.integers(1, 40))
def test_operators_keep_genes_valid(seed: int, key: str, steps: int) -> None:
    genome = d11.FreeParts(key=key)
    rng = random.Random(seed)
    g = genome.initial(rng)
    other = genome.initial(rng)
    rules = d11.mutation_rules()
    for _ in range(steps):
        op = rng.randrange(4)
        if op == 0:
            g = rng.choice(rules)(genome, g, rng)
        elif op == 1:
            g = d11.crossover(genome, g, other, rng)[rng.randrange(2)]
        elif op == 2:
            g = d11.duplication(genome, g, rng)
        else:
            g = d11.inversion(genome, g, rng)
        valid(genome, g, Key(key))


@pytest.mark.parametrize("rule", d11.mutation_rules(), ids=lambda r: r.name)
@pytest.mark.parametrize("key", KEYS)
def test_each_rule_many_times(rule: d11.MutationRule, key: str) -> None:
    genome = d11.FreeParts(key=key)
    rng = random.Random(hash((rule.name, key)) % 1000)
    for trial in range(40):
        g = genome.initial(rng)
        for _ in range(trial % 7):
            g = rng.choice(d11.mutation_rules())(genome, g, rng)
        out = rule(genome, g, rng)
        valid(genome, out, Key(key))


def test_rules_on_initial_score() -> None:
    genome = d11.FreeParts()
    g = genome.initial(random.Random(0))
    report = donnelly2011_rules().evaluate(genome.decode(g))
    assert report is not None


@settings(deadline=None, max_examples=5, suppress_health_check=[HealthCheck.too_slow])
@given(st.integers(0, 1000))
def test_small_2011_run(seed: int) -> None:
    cfg = d11.Config(population=20, max_generations=4)
    res = d11.run(cfg, seed=seed)
    assert 1 <= res.generations <= 4
    assert len(res.history) == res.generations + 1  # generation 0 included (E1)


@settings(deadline=None, max_examples=5, suppress_health_check=[HealthCheck.too_slow])
@given(st.integers(0, 1000))
def test_small_revisited_run(seed: int) -> None:
    cfg = revisited.Config(population=20, generations=4)
    res = revisited.run(cfg, seed=seed)
    assert res.best is not None
    assert res.fitness >= 0


def test_deap_adapter_runs() -> None:
    pytest.importorskip("deap")
    from musicai.evo import FixedRhythmVoices  # noqa: PLC0415
    from musicai.evo import deap as adapter  # noqa: PLC0415
    from musicai.fitness import chorale_rules  # noqa: PLC0415
    from musicai.score import Voice  # noqa: PLC0415

    genome = FixedRhythmVoices(Voice("E5q D5q C5h"), key="C major")
    score, fitness, _ = adapter.run(genome, chorale_rules(), population=10, generations=3, seed=0)
    assert score.voices[0] == Voice("E5q D5q C5h")
    assert 0 <= fitness <= 1
