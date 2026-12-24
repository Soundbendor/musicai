"""Audit 4: GP trees, the progression genome, the 2011 GA and its revisit (bug hunt, 2026-12).

Tests marked ``xfail`` assert the correct behavior of a confirmed finding; the ids
(A4-G1 ...) are those of ``logs/audit4/evo_models.md``.
"""

import itertools
import math
import random
from random import Random

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from musicai.evo import (
    HOLD,
    NumeralPrior,
    ProgressionOnePoint,
    ProgressionRepair,
    ProgressionVoicing,
    progression_mutations,
    revisited,
)
from musicai.evo import donnelly2011 as d11
from musicai.evo.gp import (
    GeneticProgramming,
    GPConfig,
    PrimitiveSet,
    Tree,
    motif_primitives,
    to_deap,
)
from musicai.evo.progression import ProgressionGenotype
from musicai.score import Score, Voice
from musicai.score.ranges import VoiceRange
from musicai.theory import Key, Pitch

SEEDS = st.integers(0, 10_000)
TONICS = "C G D A E B F# C# F Bb Eb Ab Db Gb Cb G# D# A#".split()  # noqa: SIM905
ALL_KEYS = [f"{t} {m}" for m in ("major", "minor") for t in TONICS]

# ------------------------------------------------------------------------ GP

PSET = motif_primitives(Key("C major"))
MOTIF = Voice("C4q D4q E4h")


def inc(a: int) -> int:
    """Return ``a + 1``."""
    return a + 1


def int_set() -> PrimitiveSet:
    """Return a set over ``int`` with ``inc`` and the terminal 0."""
    ps = PrimitiveSet(int)
    ps.add_function(inc)
    ps.add_terminal(0)
    return ps


def well_typed(tree: Tree) -> bool:
    """Return whether every child has the type its parent's argument needs."""
    return all(
        c.node.ret is t and well_typed(c)
        for c, t in zip(tree.children, getattr(tree.node, "args", ()), strict=True)
    )


@settings(deadline=None, max_examples=15, suppress_health_check=[HealthCheck.too_slow])
@given(SEEDS)
def test_gp_run_is_reproducible_and_bounded(seed: int) -> None:
    cfg = GPConfig(population=12, generations=3, max_depth=5)
    runs = [GeneticProgramming(PSET, len, {"motif": MOTIF}, cfg, seed=seed).run() for _ in "ab"]
    a, b = runs
    assert (str(a.best), a.fitness, a.history, a.evaluations) == (
        str(b.best),
        b.fitness,
        b.history,
        b.evaluations,
    )
    assert len(a.history) == cfg.generations + 1
    assert list(a.history) == sorted(a.history), "elitism keeps the best"
    assert a.fitness == a.history[-1] == len(a.value)
    assert a.best.depth <= cfg.max_depth
    assert well_typed(a.best)


@settings(deadline=None, max_examples=40, suppress_health_check=[HealthCheck.too_slow])
@given(SEEDS, st.integers(1, 6))
def test_gp_mutation_stays_typed_and_within_depth(seed: int, depth: int) -> None:
    gp = GeneticProgramming(PSET, len, {"motif": MOTIF}, GPConfig(max_depth=6), seed=seed)
    tree = PSET.generate(Voice, random.Random(seed), depth)
    for _ in range(5):
        tree = gp.mutate(tree)
        assert well_typed(tree)
        assert tree.depth <= 6
        assert PSET.parse(str(tree)) == tree


@pytest.mark.parametrize("key", ["C major", "F# major", "Eb minor"])
@pytest.mark.parametrize("motif", ["C4q", "r4 C4q", "F#4q Bb4e", "C9q C0q"])
def test_gp_random_trees_evaluate_on_odd_motifs(key: str, motif: str) -> None:
    pset = motif_primitives(Key(key))
    rng = random.Random(1)
    for _ in range(150):
        tree = pset.generate(Voice, rng, rng.randint(1, 6), full=rng.random() < 0.5)
        assert isinstance(tree.evaluate(motif=Voice(motif)), Voice)


def test_gp_failing_fitness_is_minus_infinity_and_cached() -> None:
    calls = []

    def fitness(v: int) -> float:
        calls.append(v)
        raise ValueError("no")

    gp = GeneticProgramming(int_set(), fitness, {}, GPConfig(population=4, generations=1), seed=0)
    tree = gp.pset.parse("inc(0)")
    assert gp.evaluate(tree) == -math.inf
    assert gp.evaluate(tree) == -math.inf
    assert calls == [1]
    assert gp.run().fitness == -math.inf


def test_gp_elitism_larger_than_population_runs() -> None:
    cfg = GPConfig(population=3, elitism=10, generations=2)
    r = GeneticProgramming(PSET, len, {"motif": MOTIF}, cfg, seed=0).run()
    assert len(r.history) == 3


@pytest.mark.parametrize(
    "text", ["shift(motif)", "shift(motif, 1, 2)", "nope(motif)", "shift(1, 2)"]
)
def test_gp_parse_errors_are_value_errors(text: str) -> None:
    with pytest.raises(ValueError, match=r"\w"):
        PSET.parse(text)


def test_gp_run_survives_trees_that_cannot_be_evaluated() -> None:
    def bad(a: int) -> int:
        raise ValueError("no")

    ps = PrimitiveSet(int)
    ps.add_function(bad)
    ps.add_input("x", int)
    cfg = GPConfig(population=1, generations=0, init_depth=(2, 2))
    r = GeneticProgramming(ps, float, {"x": 1}, cfg, seed=0).run()
    assert r.fitness == -math.inf


def test_gp_run_with_a_long_type_chain() -> None:
    class A: ...

    class B: ...

    class C: ...

    class D: ...

    def g(a: A) -> B:
        return B()

    def k(b: B) -> C:
        return C()

    def m(c: C) -> D:
        return D()

    ps = PrimitiveSet(D)
    for f in (g, k, m):
        ps.add_function(f)
    ps.add_terminal(A(), A, name="a")
    cfg = GPConfig(population=4, generations=2, max_depth=6, init_depth=(4, 4))
    for seed in range(20):
        GeneticProgramming(ps, lambda v: 1.0, {}, cfg, seed=seed).run()


def test_gp_nan_fitness_never_leads() -> None:
    def fitness(v: int) -> float:
        return math.nan if v % 2 else float(v)

    cfg = GPConfig(population=12, generations=4, max_depth=6)
    for seed in range(6):
        r = GeneticProgramming(int_set(), fitness, {}, cfg, seed=seed).run()
        assert not any(math.isnan(h) for h in r.history), (seed, r.history)
        assert list(r.history) == sorted(r.history)


def test_gp_tree_raising_index_error_scores_minus_infinity() -> None:
    def first(a: int) -> int:
        return [0][a + 1]

    ps = PrimitiveSet(int)
    ps.add_function(first)
    ps.add_terminal(0)
    gp = GeneticProgramming(ps, float, {})
    assert gp.evaluate(ps.parse("first(0)")) == -math.inf


def test_gp_missing_input_is_rejected_at_construction() -> None:
    with pytest.raises(ValueError, match="motif"):
        GeneticProgramming(PSET, len, {})


def test_gp_zero_argument_primitive_is_rejected() -> None:
    # A4-G5: a primitive with no arguments could be printed but not parsed or generated.
    # It is a constant, so the set now refuses it and points to add_terminal.
    def one() -> int:
        return 1

    ps = PrimitiveSet(int)
    with pytest.raises(ValueError, match="add_terminal"):
        ps.add_function(one)
    assert not ps.primitives(int)


def test_to_deap_keeps_input_order() -> None:
    ps = PrimitiveSet(int)
    ps.add_input("a", int)
    ps.add_input("b", float)
    ps.add_input("c", int)
    assert list(to_deap(ps).arguments) == ["a", "b", "c"]


def test_gp_parse_ignores_all_whitespace() -> None:
    assert PSET.parse("concat(motif,\n\tmotif)") == PSET.parse("concat(motif, motif)")


def test_gp_unhashable_terminal_value() -> None:
    ps = PrimitiveSet(list)
    ps.add_terminal([1, 2], name="L")
    assert GeneticProgramming(ps, len, {}).evaluate(ps.parse("L")) == 2


@pytest.mark.parametrize("init_depth", [(0, 0), (1.5, 2.5), (9, 12)])
def test_gp_config_rejects_bad_init_depth(init_depth: tuple[float, float]) -> None:
    with pytest.raises(ValueError, match="init_depth"):
        GPConfig(init_depth=init_depth, max_depth=3)  # type: ignore[arg-type]


def test_gp_crossover_respects_max_depth() -> None:
    gp = GeneticProgramming(PSET, len, {"motif": MOTIF}, GPConfig(max_depth=4), seed=0)
    rng = random.Random(0)
    for _ in range(300):
        a, b = (PSET.generate(Voice, rng, 4, full=True) for _ in "ab")
        assert gp.crossover(a, b).depth <= 4


def test_tree_checks_arity() -> None:
    shift = PSET.parse("shift(motif, 1)").node
    with pytest.raises(ValueError, match=r"\w"):
        Tree(shift, ())


# --------------------------------------------------------------- progression

MELODIES = {
    "C major": "G4q A4q B4q C5q D5q C5q B4h^ C5q B4q A4q G4q A4q B4q C5h^",
    "A minor": "A4q B4q C5q B4q A4h^",
    "F# major": "F#4q G#4q A#4q B4q C#5h^",
    "C# major": "C#5q D#5q E#5q F#5q G#5q E#5q C#5h^",
    "Cb major": "Cb5q Db5q Eb5q Cb5h^",
    "G# minor": "G#4q A#4q B4q D#5q G#4h^",
    "Ab minor": "Ab4q Bb4q Cb5q Eb5q Ab4h^",
    "D# minor": "D#5q E#5q F#5q Cx5q D#5h^",
    "C minor": "C5q D5q Eb5q F#4q B4q Bb4q Ab4q G4q C5w^",
    "G major": "D5w",
}


def check(genome: ProgressionVoicing, g: ProgressionGenotype) -> None:
    """Assert the genotype invariants, pitch ranges included."""
    numerals, rows = g
    assert len(numerals) == genome.length
    assert len(rows) == genome.voices
    assert numerals[0] != HOLD
    for i, n in enumerate(numerals):
        assert n in genome.numerals(i)
        col = tuple(r[i] for r in rows)
        if n == HOLD:
            assert col == tuple(r[i - 1] for r in rows)
        else:
            tones = genome.chord_tones(n, i)
            assert all(p.pitch_name in tones for p in col), (n, col)
        assert all(p in genome.ranges[v] for v, p in enumerate(col)), (n, col)


@pytest.mark.parametrize("key", list(MELODIES))
def test_progression_invariants_in_hard_keys(key: str) -> None:
    genome = ProgressionVoicing(Voice(MELODIES[key]), key=key)
    for seed in range(8):
        rng = Random(seed)
        for init in (genome.random, genome.harmonic, genome.tonic):
            g = init(rng)
            check(genome, g)
            for op in progression_mutations():
                g = op(genome, g, rng)
                check(genome, g)
            check(genome, ProgressionRepair()(genome, g, rng))
            for child in ProgressionOnePoint()(genome, g, genome.random(rng), rng):
                check(genome, child)
            score = genome.decode(g)
            assert genome.encode(score)[1] == g[1]
            assert len({v.duration for v in score.voices}) == 1


@settings(deadline=None, max_examples=25, suppress_health_check=[HealthCheck.too_slow])
@given(st.sampled_from(ALL_KEYS), SEEDS)
def test_voice_is_ordered_in_range_and_in_the_chord(key: str, seed: int) -> None:
    scale = Key(key).scale
    melody = Voice(" ".join(f"{n}{4 if str(n)[0] in 'GAB' else 5}q" for n in scale))
    genome = ProgressionVoicing(melody, key=key)
    rng = Random(seed)
    for i in range(genome.length):
        for n in genome.numerals(i):
            if n == HOLD:
                continue
            tones = genome.chord_tones(n, i)
            previous = None
            for _ in range(2):
                voicing = genome.voice(i, n, previous, rng)
                column = (genome.melody_pitches[i], *voicing)
                assert all(a.semitones >= b.semitones for a, b in itertools.pairwise(column)), (
                    key,
                    n,
                    column,
                )
                assert all(p.pitch_name in tones for p in voicing)
                assert all(p in genome.ranges[k] for k, p in enumerate(voicing))
                previous = voicing


def test_encode_reads_root_position_sevenths() -> None:
    genome = ProgressionVoicing(Voice("C5h B4h C5h"), key="C major")
    score = Score(
        Voice("C5h B4h C5h") | Voice("G4h F4h G4h") | Voice("E4h D4h E4h") | Voice("C3h G3h C3h")
    )
    assert genome.encode(score)[0] == ("I", "V7", "I")


def test_encode_reads_inverted_sevenths() -> None:
    genome = ProgressionVoicing(Voice("C5h B4h C5h"), key="C major")
    score = Score(
        Voice("C5h B4h C5h") | Voice("G4h G4h G4h") | Voice("E4h F4h E4h") | Voice("C3h D3h C3h")
    )
    assert genome.encode(score)[0] == ("I", "V7", "I")


@pytest.mark.parametrize("change", [{"counts": None}, {"counts": [1, 2]}, {"version": 999}])
def test_prior_from_dict_rejects_bad_data(change: dict[str, object]) -> None:
    data = {**NumeralPrior({"I": {"V": 1.0}}).to_dict(), **change}
    if change.get("counts", 1) is None:
        del data["counts"]
    with pytest.raises(ValueError, match=r"\w"):
        NumeralPrior.from_dict(data)


def test_prior_probability_of_a_numeral_outside_the_options() -> None:
    prior = NumeralPrior({"I": {"V": 5.0, "ii": 1.0}})
    try:
        p = prior.probability("I", "V", ["I", "ii"])
    except ValueError:
        return
    assert 0 <= p <= 1


def test_prior_empty_options_are_a_value_error() -> None:
    prior = NumeralPrior({})
    with pytest.raises(ValueError, match=r"\w"):
        prior.probability("I", "V", [])


@pytest.mark.parametrize("root", [math.nan, -1.0, 1.5])
def test_progression_rejects_bad_root(root: float) -> None:
    with pytest.raises(ValueError, match="root"):
        ProgressionVoicing(Voice("C5h B4h C5h"), key="C major", root=root)


def test_progression_rejects_an_empty_vocabulary() -> None:
    with pytest.raises(ValueError, match=r"\w"):
        ProgressionVoicing(Voice("C5h B4h C5h"), key="C major", numerals=lambda k: ())


def test_progression_vocabulary_has_no_duplicates() -> None:
    genome = ProgressionVoicing(Voice("C5h"), key="C major", numerals=lambda k: ("I", "I", "V"))
    assert len(set(genome.numerals(0))) == len(genome.numerals(0))


def test_progression_narrow_ranges_fail_clearly() -> None:
    narrow = (
        VoiceRange(Pitch("C4"), Pitch("D4")),
        VoiceRange(Pitch("C3"), Pitch("D3")),
        VoiceRange(Pitch("C2"), Pitch("C#2")),
    )
    genome = ProgressionVoicing(Voice("C5h B4h C5h"), key="C major", ranges=narrow)
    with pytest.raises(ValueError, match="range"):
        genome.harmonic(Random(0))


def test_normalize_rejects_a_leading_hold() -> None:
    genome = ProgressionVoicing(Voice("C5h B4h C5h"), key="C major")
    numerals, rows = genome.harmonic(Random(0))
    with pytest.raises(ValueError, match=r"\w"):
        genome.normalize(((HOLD, *numerals[1:]), rows))


# ----------------------------------------------------------- 2011 and revisit


@pytest.mark.parametrize("key", ALL_KEYS)
def test_2011_runs_in_every_key(key: str) -> None:
    genome = d11.FreeParts(key=key)
    cfg = d11.Config(population=8, max_generations=2, tolerance=-1)
    r = d11.run(cfg, genome=genome, seed=0)
    assert r.generations == 2
    for part in r.genotype:
        assert part
        assert all(p in genome.scale and 1 <= u <= genome.longest for p, u in part)
    assert genome.encode(genome.decode(r.genotype)) == r.genotype


@settings(deadline=None, max_examples=10, suppress_health_check=[HealthCheck.too_slow])
@given(SEEDS, st.integers(10, 30), st.integers(0, 4))
def test_2011_run_bookkeeping(seed: int, population: int, generations: int) -> None:
    seen: list[int] = []
    cfg = d11.Config(population=population, max_generations=generations, tolerance=-1)
    r = d11.run(cfg, seed=seed, callback=lambda g: seen.append(g.generation))
    again = d11.run(cfg, seed=seed)
    assert (r.genotype, r.fitness, r.evaluations) == (
        again.genotype,
        again.fitness,
        again.evaluations,
    )
    assert seen == list(range(generations + 1)) == [g.generation for g in r.history]
    assert len(r.population) == population
    fits = [i.fitness for i in r.population]
    assert fits == sorted(fits, reverse=True)
    assert r.fitness == fits[0] == r.history[-1].best
    assert 0 < r.evaluations <= population * (generations + 1)
    best = [g.best for g in r.history]
    assert best == sorted(best), "ten percent of ten or more is at least one elite"
    for ind in r.population:
        assert math.isclose(sum(ind.operators), 1)
        assert math.isclose(sum(ind.rules), 1)
        assert min(ind.operators) >= 0
        assert min(ind.rules) >= 0


def test_2011_zero_generations_returns_the_first_population() -> None:
    r = d11.run(d11.Config(population=6, max_generations=0), seed=0)
    assert r.generations == 0
    assert len(r.history) == 1
    assert all(len(part) == 1 for part in r.genotype)


@settings(deadline=None, max_examples=10, suppress_health_check=[HealthCheck.too_slow])
@given(SEEDS, st.sampled_from(["none", "matching"]), st.integers(0, 3))
def test_revisited_run_bookkeeping(seed: int, credit: str, generations: int) -> None:
    cfg = revisited.Config(population=12, generations=generations, credit=credit)
    r = revisited.run(cfg, seed=seed)
    again = revisited.run(cfg, seed=seed)
    assert (r.genotype, r.fitness) == (again.genotype, again.fitness)
    assert [g.generation for g in r.history] == list(range(generations + 1))
    best = [g.best for g in r.history]
    assert best == sorted(best)
    for g in r.history:
        assert math.isclose(sum(g.operators), 1)
        assert math.isclose(sum(g.rules), 1)
        assert min(g.operators) >= cfg.floor - 1e-12
        assert min(g.rules) > 0


@settings(deadline=None)
@given(
    st.lists(st.floats(0, 1), min_size=2, max_size=6).filter(lambda r: sum(r) > 0),
    st.data(),
    st.floats(0, 1),
)
def test_match_probabilities_respects_the_floor(
    weights: list[float], data: st.DataObject, adaptation: float
) -> None:
    k = len(weights)
    rates = [w / sum(weights) for w in weights]
    rewards = data.draw(st.lists(st.floats(0, 100), min_size=k, max_size=k))
    floor = data.draw(st.floats(0, 1 / k, exclude_max=True))
    out = revisited.match_probabilities(rates, rewards, adaptation, floor)
    assert math.isclose(sum(out), 1)
    assert all(p >= min(r, floor) - 1e-12 for p, r in zip(out, rates, strict=True)), (
        "a rate never moves below the floor"
    )
    if sum(rewards) == 0:
        assert list(out) == rates


@pytest.mark.parametrize(
    "bad",
    [
        {"population": 0},
        {"tournament": 0},
        {"cull": 1.0},
        {"elite": 2.0},
        {"operator_rates": (0.0, 0.0, 0.0, 0.0)},
        {"operator_rates": (1.0,)},
        {"operator_rates": (-1.0, 2.0, 0.0, 0.0)},
        {"step": -0.1},
        {"max_generations": -1},
    ],
)
def test_2011_config_rejects_bad_settings(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=next(iter(bad))):
        d11.Config(**bad)  # type: ignore[arg-type]


@pytest.mark.xfail(reason="A4-G22: round(elite * population) is 0 below 5, so the best can be lost")
def test_2011_small_population_keeps_its_best() -> None:
    r = d11.run(d11.Config(population=5, max_generations=6, tolerance=-1), seed=1)
    best = [g.best for g in r.history]
    assert best == sorted(best)


@pytest.mark.parametrize("bad", [{"longest": 0}, {"longest": 1}, {"unit": 0}])
def test_free_parts_rejects_bad_durations(bad: dict[str, int]) -> None:
    with pytest.raises(ValueError, match=next(iter(bad))):
        d11.FreeParts(**bad)  # type: ignore[arg-type]


def test_free_parts_encode_rejects_chromatic_pitches() -> None:
    genome = d11.FreeParts()
    score = Score(Voice("F#4q F#4q") | Voice("C4h") | Voice("C4h") | Voice("C3h"))
    with pytest.raises(ValueError, match="scale"):
        genome.encode(score)


def test_free_parts_encode_rejects_overlong_notes() -> None:
    genome = d11.FreeParts()
    score = Score(Voice("C5l") | Voice("C4l") | Voice("C4l") | Voice("C3l"))
    with pytest.raises(ValueError, match="longest"):
        genome.encode(score)


@pytest.mark.xfail(reason="A4-G25: Arpeggiate and the step rules move a part out of its range")
def test_2011_rules_keep_parts_in_range() -> None:
    genome = d11.FreeParts()
    rng = random.Random(0)
    for rule in d11.mutation_rules():
        for _ in range(50):
            g = genome.initial(rng)
            for _ in range(6):
                g = rule(genome, g, rng)
            for k, part in enumerate(g):
                assert all(p in genome.ranges[k] for p, _ in part), rule.name


def test_2011_nan_fitness_never_leads() -> None:
    def fitness(s: Score) -> float:
        return math.nan if len(s.voices[0]) % 2 else 1.0

    cfg = d11.Config(population=10, max_generations=2, tolerance=-1)
    try:
        r = d11.run(cfg, seed=0, fitness=fitness)
    except ValueError:
        return
    assert not any(math.isnan(g.best) for g in r.history)


@pytest.mark.parametrize(
    "bad",
    [
        {"population": 0},
        {"generations": -1},
        {"floor": 0.3},
        {"adaptation": 5.0},
        {"patience": 0},
        {"cull": 1.0},
        {"tournament": 0},
    ],
)
def test_revisited_config_rejects_bad_settings(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=next(iter(bad))):
        revisited.Config(**bad)  # type: ignore[arg-type]


def test_revisited_probabilities_stay_non_negative() -> None:
    with pytest.raises(ValueError, match="floor"):
        revisited.Config(population=12, generations=3, credit="matching", floor=0.3)
    r = revisited.run(revisited.Config(population=12, generations=3, floor=0.09), seed=0)
    assert min(r.history[-1].rules) >= 0


@pytest.mark.parametrize("seed", range(4))
def test_revisited_small_population_keeps_its_best(seed: int) -> None:
    r = revisited.run(revisited.Config(population=4, generations=8), seed=seed)
    best = [g.best for g in r.history]
    assert best == sorted(best)


def test_revisited_nan_fitness_never_leads() -> None:
    def fitness(s: Score) -> float:
        return math.nan if len(s.voices[0]) % 2 else 1.0

    r = revisited.run(revisited.Config(population=10, generations=4), fitness=fitness, seed=0)
    assert not any(math.isnan(g.best) for g in r.history)
    assert not math.isnan(r.fitness)


@pytest.mark.parametrize("rewards", [(-1.0, 2.0, 0.0, 0.0), (math.nan, 1.0, 0.0, 0.0)])
def test_match_probabilities_rejects_bad_rewards(rewards: tuple[float, ...]) -> None:
    with pytest.raises(ValueError, match="reward"):
        revisited.match_probabilities((0.25,) * 4, rewards, 1.0, 0.05)
