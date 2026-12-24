"""Audit 4: edge cases of the GA engine, operators, MAP-Elites and the DEAP and pymoo adapters."""

import copy
import math
import pickle
import random
import signal
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from itertools import pairwise
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from musicai.evo import (
    FixedRhythmVoices,
    GAConfig,
    GeneticAlgorithm,
    OnePoint,
    Repair,
    default_mutations,
)
from musicai.evo.qd import Archive, Descriptor, Elite, MapElites, harmonic_rhythm, motion
from musicai.fitness import chorale_rules
from musicai.score import ALTO, BASS, TENOR, Score, Voice, VoiceRange
from musicai.theory import Pitch

RULES = chorale_rules()


def _genome() -> FixedRhythmVoices:
    return FixedRhythmVoices(Voice("C5q D5q E5q F5q G5q A4q B4q C5q"), key="C major")


def _single() -> FixedRhythmVoices:
    """Return a genome with exactly one genotype."""
    return FixedRhythmVoices(
        Voice("C5w"), key="C major", ranges=[VoiceRange("C4", "C4")], names=["A"]
    )


@contextmanager
def _time_limit(seconds: float) -> Iterator[None]:
    """Fail the block with ``TimeoutError`` instead of hanging the test run."""
    if not hasattr(signal, "SIGALRM"):
        pytest.skip("needs SIGALRM")

    def stop(*_: object) -> None:
        raise TimeoutError(f"still running after {seconds} s")

    old = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def _every_other_nan() -> Callable[[Score], float]:
    calls = [0]

    def fitness(score: Score) -> float:
        calls[0] += 1
        return math.nan if calls[0] % 2 else RULES(score)

    return fitness


# ------------------------------------------------------------------ engine


def test_ga_same_seed_same_run() -> None:
    cfg = GAConfig(population=10, generations=4)
    a = GeneticAlgorithm(_genome(), RULES, cfg, seed=3).run()
    b = GeneticAlgorithm(_genome(), RULES, cfg, seed=3).run()
    assert a.genotype == b.genotype
    assert a.history == b.history
    assert a.evaluations == b.evaluations


def test_ga_does_not_touch_the_global_rng() -> None:
    random.seed(99)
    expected = random.random()
    random.seed(99)
    GeneticAlgorithm(_genome(), RULES, GAConfig(population=6, generations=2), seed=1).run()
    assert random.random() == expected


def test_ga_history_and_best_are_consistent() -> None:
    cfg = GAConfig(population=8, generations=3, elitism=1)
    result = GeneticAlgorithm(_genome(), RULES, cfg, seed=0).run()
    assert [h.generation for h in result.history] == [0, 1, 2, 3]
    bests = [h.best for h in result.history]
    assert bests == sorted(bests)  # elitism: the best never gets worse
    assert result.fitness == bests[-1] == max(i.fitness for i in result.population)
    assert len(result.population) == 8
    assert all(h.mean <= h.best for h in result.history)


def test_ga_callback_sees_every_generation() -> None:
    seen: list[int] = []
    cfg = GAConfig(population=6, generations=3)
    result = GeneticAlgorithm(_genome(), RULES, cfg, seed=0).run(
        callback=lambda stats: seen.append(stats.generation)
    )
    assert seen == [h.generation for h in result.history]


def test_ga_infinite_fitness_is_kept() -> None:
    cfg = GAConfig(population=6, generations=2)
    result = GeneticAlgorithm(_genome(), lambda _score: math.inf, cfg, seed=0).run()
    assert result.fitness == math.inf


def test_ga_nan_fitness_is_rejected_or_never_wins() -> None:
    cfg = GAConfig(population=12, generations=4)
    ga = GeneticAlgorithm(
        FixedRhythmVoices(Voice("C5q B4q C5h^"), key="C major"), _every_other_nan(), cfg, seed=0
    )
    try:
        result = ga.run()
    except ValueError:
        return
    assert not math.isnan(result.fitness)
    assert not any(math.isnan(h.best) for h in result.history)


def test_ga_huge_tau_is_rejected_or_runs() -> None:
    try:
        cfg = GAConfig(population=6, generations=3, tau=1e4)
    except ValueError:
        return
    result = GeneticAlgorithm(_genome(), RULES, cfg, seed=0).run()
    assert math.isfinite(result.fitness)


def test_ga_and_genome_copy_and_pickle() -> None:
    genome = _genome()
    again = pickle.loads(pickle.dumps(genome))
    g = genome.random(random.Random(0))
    assert again.decode(g) == genome.decode(g)
    assert pickle.loads(pickle.dumps(default_mutations())) == default_mutations()
    ga = GeneticAlgorithm(genome, RULES, GAConfig(population=6, generations=1), seed=0)
    clone = copy.deepcopy(ga)
    assert clone.run().genotype == ga.run().genotype


# ------------------------------------------------------------ genome, operators


@given(seed=st.integers(0, 10_000))
@settings(max_examples=40, deadline=None)
def test_repair_is_idempotent_and_orders_the_voices(seed: int) -> None:
    genome = _genome()
    rng = random.Random(seed)
    raw = tuple(
        tuple(rng.choice(genome.candidates(v, i)) for i in range(genome.length))
        for v in range(genome.voices)
    )
    repair = Repair()
    once = repair(genome, raw, rng)
    assert repair(genome, once, rng) == once
    for v, row in enumerate(once):
        assert all(p in genome.ranges[v] for p in row)
    for upper, lower in pairwise(once):
        assert all(a.semitones >= b.semitones for a, b in zip(upper, lower, strict=True))
    assert all(isinstance(row, tuple) for row in once)


def test_repair_keeps_pitches_in_narrow_overlapping_ranges() -> None:
    genome = FixedRhythmVoices(
        Voice("C5w"),
        key="C major",
        ranges=[VoiceRange("C4", "D4"), VoiceRange("B3", "E4")],
        names=["A", "T"],
    )
    crossed = ((Pitch("C4"),), (Pitch("E4"),))
    assert all(crossed[v][0] in genome.candidates(v, 0) for v in range(2))
    fixed = Repair()(genome, crossed, random.Random(0))
    assert all(fixed[v][0] in genome.ranges[v] for v in range(2))


def test_genome_without_free_voices_is_rejected() -> None:
    with pytest.raises(ValueError, match=r"range|voice"):
        FixedRhythmVoices(Voice("C5w C5w"), key="C major", ranges=[], names=[])


def test_genome_range_without_scale_tones_is_rejected() -> None:
    def build() -> object:
        genome = FixedRhythmVoices(
            Voice("C5w"), key="C major", ranges=[VoiceRange("C#4", "C#4")], names=["A"]
        )
        return genome.random(random.Random(0))

    with pytest.raises(ValueError, match=r"range|pitch|candidate"):
        build()


def test_genome_accepts_ranges_from_an_iterator() -> None:
    genome = FixedRhythmVoices(Voice("C5w"), key="C major", ranges=iter([ALTO, TENOR, BASS]))  # type: ignore[arg-type]
    assert genome.voices == 3


def test_one_point_checks_at_on_construction() -> None:
    with pytest.raises(ValueError, match=r"at must be"):
        OnePoint("nope")


# ---------------------------------------------------------------------- MAP-Elites


def test_map_elites_same_seed_same_archive() -> None:
    def fill() -> Archive:
        qd = MapElites(_genome(), RULES, [motion(), harmonic_rhythm()], seed=1)
        return qd.run(iterations=4, batch=8)

    a, b = fill(), fill()
    assert [e.genotype for e in a] == [e.genotype for e in b]
    assert a.qd_score == b.qd_score
    assert 0 < a.coverage <= 1
    assert a.qd_score == pytest.approx(sum(e.fitness for e in a))


def test_map_elites_single_genotype_genome() -> None:
    qd = MapElites(_single(), RULES, [motion()], seed=0)
    assert len(qd.run(iterations=3, batch=2)) == 1


@pytest.mark.parametrize("value", [math.inf, -math.inf, 1.5e308])
def test_descriptor_bins_infinite_values_at_the_ends(value: float) -> None:
    axis = Descriptor("x", lambda _ctx: 0.0, 0, 1, 4)
    assert axis.bin(value) == (3 if value > 0 else 0)


@given(value=st.one_of(st.just(math.nan), st.floats(-1e300, 1e300)), bins=st.integers(1, 12))
@settings(max_examples=60, deadline=None)
def test_descriptor_bin_is_always_a_cell(value: float, bins: int) -> None:
    axis = Descriptor("x", lambda _ctx: 0.0, -2.0, 3.0, bins)
    assert 0 <= axis.bin(value) < bins


def test_archive_nan_elite_does_not_block_its_cell() -> None:
    archive = Archive([Descriptor("x", lambda _ctx: 0.0, 0, 1, 1)])
    with suppress(ValueError):
        archive.add(Elite("nan", math.nan, (0.0,), 1))
    assert archive.add(Elite("good", 0.9, (0.0,), 2))
    assert archive.qd_score == pytest.approx(0.9)


def test_map_elites_evaluate_has_no_side_effect_on_run() -> None:
    genome = _single()
    qd = MapElites(genome, RULES, [motion()], seed=0)
    qd.evaluate(genome.tonic(random.Random(0)))
    assert len(qd.run(iterations=1, batch=2)) == 1


@pytest.mark.parametrize("rate", [1.5, -1.0, math.nan])
def test_map_elites_rejects_bad_crossover_rate(rate: float) -> None:
    with pytest.raises(ValueError, match=r"crossover_rate"):
        MapElites(_genome(), RULES, [motion()], crossover_rate=rate)


# ---------------------------------------------------------------------- adapters


def test_deap_same_seed_same_result() -> None:
    pytest.importorskip("deap")
    from musicai.evo import deap as adapter  # noqa: PLC0415

    a = adapter.run(_genome(), RULES, population=8, generations=2, seed=5)
    b = adapter.run(_genome(), RULES, population=8, generations=2, seed=5)
    assert a[1] == b[1]
    assert a[0] == b[0]
    assert a[1] == pytest.approx(RULES(a[0]))


def test_deap_accepts_default_repair_name() -> None:
    pytest.importorskip("deap")
    from musicai.evo import deap as adapter  # noqa: PLC0415

    result = adapter.run(_genome(), RULES, population=6, generations=1, seed=0, repair="default")
    assert math.isfinite(result[1])


@pytest.mark.parametrize(
    "kwargs", [{"population": 0}, {"mutations": []}], ids=["population", "mutations"]
)
def test_deap_rejects_bad_settings(kwargs: dict[str, Any]) -> None:
    pytest.importorskip("deap")
    from musicai.evo import deap as adapter  # noqa: PLC0415

    settings_ = {"population": 6, "generations": 2, "seed": 0} | kwargs
    with pytest.raises(ValueError, match=r"population|mutation"):
        adapter.run(_genome(), RULES, **settings_)


def _objectives() -> dict[str, Callable[[Score], float]]:
    from musicai.evo.pymoo import violations  # noqa: PLC0415

    return {"violations": violations(RULES), "loss": lambda score: -RULES(score)}


def test_pymoo_same_seed_same_front_and_no_global_rng() -> None:
    pytest.importorskip("pymoo")
    np = pytest.importorskip("numpy")
    from musicai.evo import pymoo as adapter  # noqa: PLC0415

    np.random.seed(7)  # the legacy global state is what is checked
    expected = np.random.random()
    np.random.seed(7)
    a = adapter.run(_genome(), _objectives(), population=8, generations=2, seed=4)
    assert np.random.random() == expected
    b = adapter.run(_genome(), _objectives(), population=8, generations=2, seed=4)
    assert [s.genotype for s in a] == [s.genotype for s in b]
    assert a.names == ("violations", "loss")
    for solution in a:
        assert solution.objectives["loss"] == pytest.approx(-RULES(solution.score))


def test_pymoo_nsga3_with_one_objective_terminates() -> None:
    pytest.importorskip("pymoo")
    from musicai.evo.pymoo import _partitions  # noqa: PLC0415

    with _time_limit(2), suppress(ValueError):
        assert _partitions(1, 20) >= 1


@pytest.mark.parametrize(
    "kwargs",
    [{"population": 0}, {"generations": 0}, {"crossover_rate": 1.5}],
    ids=["population", "generations", "crossover_rate"],
)
def test_pymoo_rejects_bad_settings(kwargs: dict[str, Any]) -> None:
    pytest.importorskip("pymoo")
    from musicai.evo import pymoo as adapter  # noqa: PLC0415

    settings_ = {"population": 8, "generations": 1, "seed": 0} | kwargs
    with pytest.raises(ValueError, match=r"population|generations|crossover_rate"):
        adapter.run(_genome(), _objectives(), **settings_)


# ---------------------------------------------------------------------- added with the fixes


def test_ga_nan_fitness_ranks_last_and_is_not_an_elite() -> None:
    cfg = GAConfig(population=8, generations=4, elitism=8)
    result = GeneticAlgorithm(_genome(), _every_other_nan(), cfg, seed=1).run()
    fits = [ind.fitness for ind in result.population]
    finite = [f for f in fits if not math.isnan(f)]
    assert finite
    assert fits[: len(finite)] == sorted(finite, reverse=True)
    assert all(math.isfinite(s.best) and math.isfinite(s.mean) for s in result.history)


def test_ga_all_nan_fitness_still_finishes() -> None:
    cfg = GAConfig(population=6, generations=3)
    result = GeneticAlgorithm(_genome(), lambda score: math.nan, cfg, seed=0).run()
    assert math.isnan(result.fitness)
    assert len(result.history) == 4
    assert all(math.isnan(s.mean) for s in result.history)


def test_ga_huge_tau_without_a_rate_floor_runs() -> None:
    cfg = GAConfig(population=6, generations=3, tau=1e6, min_rate=0.0)
    result = GeneticAlgorithm(_genome(), RULES, cfg, seed=0).run()
    for ind in result.population:
        assert sum(ind.rates) == pytest.approx(1.0)
        assert all(0 <= r <= 1 for r in ind.rates)


def test_ga_adaptive_rates_stay_above_the_floor() -> None:
    cfg = GAConfig(population=10, generations=6, min_rate=0.05)
    result = GeneticAlgorithm(_genome(), RULES, cfg, seed=3).run()
    n = len(result.operators)
    for ind in result.population:
        assert len(ind.rates) == n
        assert sum(ind.rates) == pytest.approx(1.0)
        # The floor is applied before renormalizing, so the bound is floor / largest sum.
        assert min(ind.rates) >= 0.05 / (1 + 0.05 * n)


def test_ga_target_stops_early() -> None:
    cfg = GAConfig(population=6, generations=50, target=-math.inf)
    result = GeneticAlgorithm(_genome(), RULES, cfg, seed=0).run()
    assert len(result.history) == 1


def test_ga_evaluations_count_the_whole_cache() -> None:
    genome = _genome()
    ga = GeneticAlgorithm(genome, RULES, GAConfig(population=6, generations=2), seed=0)
    ga.evaluate(genome.random(random.Random(99)))
    first = ga.run()
    again = ga.run()
    assert first.evaluations >= 2
    assert again.evaluations >= first.evaluations


def test_genome_default_names_follow_the_ranges() -> None:
    genome = FixedRhythmVoices(
        Voice("C5w"), key="C major", ranges=[VoiceRange("C4", "C5"), VoiceRange("C3", "C4")]
    )
    assert [p.name for p in genome.decode(genome.tonic(random.Random(0))).parts] == [
        "Soprano",
        "Voice 2",
        "Voice 3",
    ]


@pytest.mark.parametrize("seed", range(5))
def test_repair_on_narrow_ranges_is_idempotent_and_in_range(seed: int) -> None:
    genome = FixedRhythmVoices(
        Voice("C5q D5q E5q C5q"),
        key="C major",
        ranges=[VoiceRange("C4", "D4"), VoiceRange("B3", "E4"), VoiceRange("C3", "G3")],
        names=["A", "T", "B"],
    )
    rng = random.Random(seed)
    once = Repair()(genome, genome.random(rng), rng)
    assert Repair()(genome, once, rng) == once
    for v, row in enumerate(once):
        assert all(p in genome.ranges[v] for p in row)


def test_descriptor_rejects_infinite_bounds_and_fractional_bins() -> None:
    def zero(ctx: object) -> float:
        return 0.0

    with pytest.raises(ValueError, match=r"finite"):
        Descriptor("x", zero, 0, math.inf, 4)
    with pytest.raises(ValueError, match=r"finite"):
        Descriptor("x", zero, -math.inf, 0, 4)
    with pytest.raises(ValueError, match=r"bins"):
        Descriptor("x", zero, 0, 1, 2.5)  # type: ignore[arg-type]


def test_descriptor_bin_edges() -> None:
    d = Descriptor("x", lambda ctx: 0.0, 0, 1, 4)
    assert [d.bin(v) for v in (0.0, 0.25, 0.999, 1.0, math.nan)] == [0, 1, 3, 3, 0]


def test_archive_rejects_duplicate_descriptor_names() -> None:
    with pytest.raises(ValueError, match=r"distinct"):
        Archive([motion(), motion()])


def test_archive_refuses_a_nan_elite_without_raising() -> None:
    archive = Archive([Descriptor("x", lambda ctx: 0.0, 0, 1, 1)])
    assert archive.add(Elite("bad", math.nan, (0.0,), 1)) is False
    assert len(archive) == 0


def test_map_elites_with_all_nan_fitness_returns_an_empty_archive() -> None:
    qd = MapElites(_genome(), lambda score: math.nan, [motion()], seed=0)
    assert len(qd.run(iterations=3, batch=4)) == 0
    assert qd.evaluations >= 1


def test_map_elites_some_nan_fitness_keeps_only_finite_elites() -> None:
    qd = MapElites(_genome(), _every_other_nan(), [motion(), harmonic_rhythm()], seed=2)
    archive = qd.run(iterations=4, batch=6)
    assert len(archive) >= 1
    assert all(math.isfinite(e.fitness) for e in archive)
    assert math.isfinite(archive.qd_score)


@pytest.mark.parametrize(
    "kwargs",
    [{"generations": -1}, {"cxpb": 1.5}, {"mutpb": -0.1}, {"tournament": 0}, {"repair": "nope"}],
    ids=["generations", "cxpb", "mutpb", "tournament", "repair"],
)
def test_deap_rejects_more_bad_settings(kwargs: dict[str, Any]) -> None:
    pytest.importorskip("deap")
    from musicai.evo import deap as adapter  # noqa: PLC0415

    settings_ = {"population": 6, "generations": 1, "seed": 0} | kwargs
    with pytest.raises(ValueError, match=next(iter(kwargs))):
        adapter.run(_genome(), RULES, **settings_)


def test_deap_default_repair_matches_an_explicit_one() -> None:
    pytest.importorskip("deap")
    from musicai.evo import deap as adapter  # noqa: PLC0415

    a = adapter.run(_genome(), RULES, population=6, generations=2, seed=3)
    b = adapter.run(_genome(), RULES, population=6, generations=2, seed=3, repair=Repair())
    assert a[0] == b[0]
    assert a[1] == b[1]


def test_pymoo_nsga3_with_one_objective_is_rejected() -> None:
    pytest.importorskip("pymoo")
    from musicai.evo import pymoo as adapter  # noqa: PLC0415

    with _time_limit(5), pytest.raises(ValueError, match=r"nsga3 needs at least 2 objectives"):
        adapter.run(
            _genome(),
            {"loss": lambda score: -RULES(score)},
            population=8,
            generations=1,
            algorithm="nsga3",
            seed=0,
        )


def test_pymoo_nan_objective_never_enters_the_front() -> None:
    pytest.importorskip("pymoo")
    from musicai.evo import pymoo as adapter  # noqa: PLC0415

    partial = _every_other_nan()
    objectives = _objectives() | {"partial": lambda score: -partial(score)}
    front = adapter.run(_genome(), objectives, population=8, generations=3, seed=1)
    assert len(front) >= 1
    assert all(math.isfinite(v) for row in front.table() for v in row)
    assert [tuple(s.objectives[n] for n in front.names) for s in front] == front.table()


def test_pymoo_all_nan_objectives_still_finishes() -> None:
    pytest.importorskip("pymoo")
    from musicai.evo import pymoo as adapter  # noqa: PLC0415

    objectives = {"a": lambda score: math.nan, "b": lambda score: 0.0}
    front = adapter.run(_genome(), objectives, population=6, generations=2, seed=0)
    assert len(front) >= 1
    assert all(math.isnan(s.objectives["a"]) for s in front)
