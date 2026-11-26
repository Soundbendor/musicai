"""Tests for genomes, operators, repair and the genetic algorithm."""

import pickle
import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from musicai.evo import (
    ChordTone,
    FixedRhythmVoices,
    GAConfig,
    GeneticAlgorithm,
    Genome,
    Leap,
    OnePoint,
    RandomPitch,
    Reharmonize,
    Repair,
    Repeat,
    Step,
    Swap,
    VoiceExchange,
    default_mutations,
)
from musicai.fitness import chorale_rules
from musicai.score import ALTO, BASS, SATB, TENOR, Part, Score, Voice
from musicai.theory import Key, Pitch

MELODY = Voice("rq G4q G4q A4q B4h^ A4q B4q C5q B4q A4h G4h^")
GENOME = FixedRhythmVoices(Score([Part(MELODY, name="Soprano")], key="G major", meter="4/4"))

seeds = st.integers(0, 2**32 - 1)


def _in_candidates(genome: FixedRhythmVoices, g: tuple[tuple[Pitch, ...], ...]) -> bool:
    return all(p in genome.candidates(v, i) for v, row in enumerate(g) for i, p in enumerate(row))


# ---------------------------------------------------------------- genome
def test_genome_shape_and_description() -> None:
    assert GENOME.length == 10  # notes only; the opening rest is not a gene
    assert GENOME.voices == 3
    assert GENOME.ranges == (ALTO, TENOR, BASS)
    assert GENOME.melody == MELODY
    assert GENOME.key(0) == Key("G major")
    assert isinstance(GENOME, Genome)
    assert repr(GENOME) == "FixedRhythmVoices(10 notes, 3 free voices)"


def test_genome_from_voice_and_names() -> None:
    g = FixedRhythmVoices(Voice("C5w"), key="C major", ranges=SATB[1:], names=["A", "T", "B"])
    assert [p.name for p in g.decode(g.tonic(random.Random(0))).parts] == [
        "Soprano",
        "A",
        "T",
        "B",
    ]
    with pytest.raises(ValueError, match="one name per range"):
        FixedRhythmVoices(Voice("C5w"), names=["A"])
    with pytest.raises(ValueError, match="no notes"):
        FixedRhythmVoices(Voice("rw"))
    with pytest.raises(ValueError, match="only notes and rests"):
        FixedRhythmVoices(Voice("<C5 E5>w"))


def test_candidates_are_diatonic_and_in_range() -> None:
    key = Key("G major")
    for v, rng in enumerate(GENOME.ranges):
        cands = GENOME.candidates(v, 0)
        assert all(p in rng for p in cands)
        assert {p.pitch_name for p in cands} == set(key.scale.pitch_names)
        assert list(cands) == sorted(cands, key=lambda p: p.semitones)


def test_minor_candidates_use_the_leading_tone() -> None:
    g = FixedRhythmVoices(Voice("A4w"), key="a minor")
    names = {p.name[:-1] for p in g.candidates(0, 0)}
    assert "G#" in names
    assert "G" not in names


def test_decode_keeps_rhythm_rests_and_fermatas() -> None:
    s = GENOME.decode(GENOME.tonic(random.Random(0)))
    assert len(s.voices) == 4
    for v in s.voices[1:]:
        assert [e.duration for e in v] == [e.duration for e in MELODY]
        assert v[0].is_rest
        assert [getattr(e, "fermata", False) for e in v] == [
            getattr(e, "fermata", False) for e in MELODY
        ]
    assert s.key == Key("G major")
    with pytest.raises(ValueError, match="expected 3 voices"):
        GENOME.decode(((),))


@given(seeds)
def test_encode_inverts_decode(seed: int) -> None:
    g = GENOME.random(random.Random(seed))
    assert GENOME.encode(GENOME.decode(g)) == g


def test_encode_rejects_too_few_voices() -> None:
    with pytest.raises(ValueError, match="lower voices"):
        GENOME.encode(Score([MELODY]))
    silent = Score(Voice("C5w") | Voice("rw") | Voice("C4w") | Voice("C3w"))
    with pytest.raises(ValueError, match="silent"):
        FixedRhythmVoices(Voice("C5w")).encode(silent)


@given(seeds)
def test_initializers_stay_in_candidates(seed: int) -> None:
    rng = random.Random(seed)
    for draw in (GENOME.random, GENOME.tonic, GENOME.harmonic):
        assert _in_candidates(GENOME, draw(rng))


def test_tonic_init_uses_tonic_triad() -> None:
    g = GENOME.tonic(random.Random(3))
    names = {p.pitch_name.name for row in g for p in row}
    assert names <= {"G", "B", "D"}


def test_cut_points() -> None:
    assert GENOME.cut_points("any") == tuple(range(1, 10))
    assert set(GENOME.cut_points("bar")) <= set(GENOME.cut_points("beat"))
    assert GENOME.cut_points("phrase") == (4,)
    with pytest.raises(ValueError, match="at must be"):
        GENOME.cut_points("cadence")


# ---------------------------------------------------------------- operators
@pytest.mark.parametrize(
    "op", [RandomPitch(), Step(), Leap(), Repeat(), ChordTone(), Reharmonize()], ids=str
)
@settings(max_examples=40)
@given(seed=seeds)
def test_mutations_stay_in_candidates_and_change_little(op: object, seed: int) -> None:
    rng = random.Random(seed)
    g = GENOME.harmonic(rng)
    m = op(GENOME, g, rng)  # type: ignore[operator]
    assert _in_candidates(GENOME, m)
    changed = {
        i
        for a, b in zip(g, m, strict=True)
        for i, (x, y) in enumerate(zip(a, b, strict=True))
        if x != y
    }
    assert len(changed) <= 1  # one position at most


@given(seeds)
def test_swap_exchanges_adjacent_voices(seed: int) -> None:
    rng = random.Random(seed)
    g = GENOME.random(rng)
    m = Swap()(GENOME, g, rng)
    cols_g = list(zip(*g, strict=True))
    cols_m = list(zip(*m, strict=True))
    diffs = [i for i, (a, b) in enumerate(zip(cols_g, cols_m, strict=True)) if a != b]
    assert len(diffs) <= 1
    for i in diffs:
        assert sorted(cols_g[i], key=str) == sorted(cols_m[i], key=str)


def test_single_note_and_single_voice_edge_cases() -> None:
    one = FixedRhythmVoices(Voice("C5w"), key="C major", ranges=[ALTO], names=["Alto"])
    g = one.tonic(random.Random(0))
    assert Repeat()(one, g, random.Random(0)) == g
    assert Swap()(one, g, random.Random(0)) == g
    assert OnePoint("any")(one, g, g, random.Random(0)) == (g, g)


@given(seeds, st.sampled_from(["any", "beat", "bar", "phrase"]))
def test_one_point_children_mix_parents(seed: int, at: str) -> None:
    rng = random.Random(seed)
    a, b = GENOME.random(rng), GENOME.random(rng)
    c, d = OnePoint(at)(GENOME, a, b, rng)
    for i in range(GENOME.length):
        cols = [tuple(row[i] for row in g) for g in (a, b, c, d)]
        assert {cols[2], cols[3]} == {cols[0], cols[1]}


@given(seeds)
def test_voice_exchange(seed: int) -> None:
    rng = random.Random(seed)
    a, b = GENOME.random(rng), GENOME.random(rng)
    c, d = VoiceExchange()(GENOME, a, b, rng)
    for x, y, p, q in zip(c, d, a, b, strict=True):
        assert {x, y} == {p, q}


@given(seeds)
def test_repair_orders_voices_and_ranges(seed: int) -> None:
    rng = random.Random(seed)
    g = GENOME.random(rng)
    shuffled = tuple(tuple(rng.sample(col, len(col))) for col in zip(*g, strict=True))
    g2 = tuple(zip(*shuffled, strict=True))
    fixed = Repair()(GENOME, g2, rng)
    for v, row in enumerate(fixed):
        assert all(p in GENOME.ranges[v] for p in row)
    assert Repair(ranges=False, order=False)(GENOME, g2, rng) == g2


def test_default_mutations_are_named_uniquely() -> None:
    names = [m.name for m in default_mutations()]
    assert len(set(names)) == len(names) == 6
    assert pickle.loads(pickle.dumps(Leap())) == Leap()


# ---------------------------------------------------------------- GA
def _ga(seed: int, **cfg: object) -> GeneticAlgorithm:
    config = GAConfig(**{"population": 16, "generations": 6, **cfg})  # type: ignore[arg-type]
    return GeneticAlgorithm(GENOME, chorale_rules(), config, seed=seed)


def test_ga_is_reproducible() -> None:
    a, b = _ga(7).run(), _ga(7).run()
    assert a.genotype == b.genotype
    assert [h.best for h in a.history] == [h.best for h in b.history]


def test_ga_never_loses_its_best() -> None:
    r = _ga(1).run()
    bests = [h.best for h in r.history]
    assert bests == sorted(bests)
    assert r.fitness == bests[-1]
    assert r.population[0].fitness == r.fitness
    assert r.best == GENOME.decode(r.genotype)
    assert r.evaluations >= 16


def test_ga_improves_on_its_start() -> None:
    r = _ga(2, generations=30, population=30).run()
    assert r.history[-1].best > r.history[0].best


def test_ga_self_adaptation() -> None:
    r = _ga(3).run()
    assert sum(r.history[-1].rates) == pytest.approx(1)
    fixed = _ga(3, adaptive=False).run()
    assert fixed.history[-1].rates == pytest.approx((1 / 6,) * 6)


def test_ga_stops_at_target_and_options() -> None:
    r = _ga(4, target=0.0).run()
    assert len(r.history) == 1
    for init in ("tonic", "random"):
        assert _ga(5, init=init, generations=1).run().fitness > 0
    with pytest.raises(ValueError, match="init"):
        _ga(6, init="bach").run()
    with pytest.raises(ValueError, match="at least one"):
        GeneticAlgorithm(GENOME, chorale_rules(), mutations=[])
    no_repair = GeneticAlgorithm(
        GENOME, chorale_rules(), GAConfig(population=8, generations=2), repair=None, seed=0
    )
    assert no_repair.run().fitness > 0


def test_ga_cache_counts_distinct_genotypes() -> None:
    ga = _ga(8)
    g = GENOME.tonic(random.Random(0))
    assert ga.evaluate(g) == ga.evaluate(g)
    assert len(ga._cache) == 1


# ---------------------------------------------------------------- DEAP adapter
def test_deap_toolbox_and_run() -> None:
    pytest.importorskip("deap")
    from musicai.evo import deap as adapter  # noqa: PLC0415

    tb = adapter.toolbox(GENOME, chorale_rules(), rng=random.Random(0))
    ind = tb.individual()
    assert len(ind) == 3
    (f,) = tb.evaluate(ind)
    assert 0 <= f <= 1
    other = tb.individual()
    tb.mate(ind, other)
    (mutant,) = tb.mutate(ind)
    assert mutant is ind
    assert isinstance(tb.decode(ind), Score)
    best, fit, log = adapter.run(GENOME, chorale_rules(), population=12, generations=3, seed=1)
    assert isinstance(best, Score)
    assert len(log) == 4
    assert fit == max(rec["max"] for rec in log)
    with pytest.raises(ValueError, match="init"):
        adapter.toolbox(GENOME, chorale_rules(), init="bach")
