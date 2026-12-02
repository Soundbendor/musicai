"""Audit: genome and operator invariants of musicai.evo on real chorales (bug hunt, 2026-12)."""

import random
from functools import cache
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from musicai.evo import (
    HOLD,
    FixedRhythmVoices,
    GAConfig,
    GeneticAlgorithm,
    OnePoint,
    ProgressionOnePoint,
    ProgressionRepair,
    ProgressionVoicing,
    Repair,
    default_mutations,
    progression_mutations,
)
from musicai.evo.gp import GeneticProgramming, GPConfig, motif_primitives
from musicai.evo.qd import MapElites, harmonic_rhythm, motion, sevenths
from musicai.fitness import chorale_rules
from musicai.score import Score, Voice
from musicai.theory import Key

SAMPLE = [
    "bach/bwv269",  # C major
    "bach/bwv347",
    "bach/bwv153.1",
    "bach/bwv86.6",
    "bach/bwv267",
    "bach/bwv281",
    "bach/bwv17.7",
    "bach/bwv40.8",
    "bach/bwv38.6",  # phrygian
    "bach/bwv248.12-2",
    "bach/bwv10.7",
    "bach/bwv101.7",
    "bach/bwv103.6",
    "bach/bwv11.6",
    "bach/bwv113.8",
    "bach/bwv117.4",
]
MELODIES = [
    ("E5q D5q C5q D5q E5q E5q E5h", "C major", "4/4", None),
    ("G4q C5q B4q A4q G4h^", "C major", "4/4", "1/4"),
    ("A4q B4q C5q B4q A4h.", "A minor", "3/4", None),
    ("D5e C5e B4q A4q G4q", "G major", "6/8", None),
    ("F4q G4q A4q Bb4q A4h G4h F4w", "F major", "4/4", None),
    ("E4q F4q G4q A4q G4q F4q E4h", "E phrygian", "4/4", None),
    ("C#5q B4q A4q G#4q A4w", "F# minor", "4/4", None),
    ("Bb4h A4q G4q F4h Eb4h D4w", "Bb major", "2/2", None),
]


@cache
def chorale(name: str) -> Score:
    pytest.importorskip("music21")
    from musicai.io import load_chorale  # noqa: PLC0415

    s = load_chorale(name)
    if len(s.voices) != 4:
        pytest.skip("not four voices")
    return s


def melody_genomes() -> list[tuple[str, Any]]:
    from fractions import Fraction  # noqa: PLC0415

    from musicai.theory import Duration  # noqa: PLC0415

    out: list[tuple[str, Any]] = []
    for text, key, meter, pickup in MELODIES:
        p = Duration(Fraction(pickup)) if pickup else None
        out.append((text, (Voice(text), key, meter, p)))
    return out


GENOMES = [FixedRhythmVoices, ProgressionVoicing]


def build(cls: type, spec: tuple[Any, ...]) -> Any:
    v, key, meter, pickup = spec
    return cls(v, key=key, meter=meter, pickup=pickup)


def check_decoded(genome: Any, g: object, melody: Voice) -> Score:
    s: Score = genome.decode(g)
    assert len(s.voices) == 4
    assert s.voices[0] == melody
    assert len({v.duration for v in s.voices}) == 1
    return s


def in_ranges(genome: Any, s: Score) -> bool:
    ranges = genome.ranges
    for v, r in zip(s.voices[1:], ranges, strict=True):
        for p in v.pitches:
            if not (r.low.semitones <= p.semitones <= r.high.semitones):
                return False
    return True


# ---------------------------------------------------------------- melodies


@pytest.mark.parametrize("cls", GENOMES)
@pytest.mark.parametrize(("text", "spec"), melody_genomes())
class TestMelodyGenomes:
    def test_initializers(self, cls: type, text: str, spec: tuple[Any, ...]) -> None:
        genome = build(cls, spec)
        rng = random.Random(0)
        for init in ("random", "tonic", "harmonic"):
            for _ in range(5):
                g = getattr(genome, init)(rng)
                check_decoded(genome, g, spec[0])

    def test_encode_decode(self, cls: type, text: str, spec: tuple[Any, ...]) -> None:
        genome = build(cls, spec)
        rng = random.Random(1)
        for init in ("tonic", "harmonic"):
            g = getattr(genome, init)(rng)
            s = genome.decode(g)
            assert genome.decode(genome.encode(s)) == s

    def test_operators(self, cls: type, text: str, spec: tuple[Any, ...]) -> None:
        genome = build(cls, spec)
        prog = cls is ProgressionVoicing
        ops: Any = progression_mutations() if prog else default_mutations()
        repair: Any = ProgressionRepair() if prog else Repair()
        cx: Any = ProgressionOnePoint("any") if prog else OnePoint("any")
        rng = random.Random(2)
        a, b = genome.harmonic(rng), genome.random(rng)
        for _ in range(60):
            op = rng.choice(ops)
            c = op(genome, a, rng)
            check_decoded(genome, c, spec[0])
            r = repair(genome, c, rng)
            s = check_decoded(genome, r, spec[0])
            assert in_ranges(genome, s), op
            x, y = cx(genome, a, b, rng)
            check_decoded(genome, x, spec[0])
            check_decoded(genome, y, spec[0])
            a, b = r, repair(genome, x, rng)

    def test_ga_runs(self, cls: type, text: str, spec: tuple[Any, ...]) -> None:
        genome = build(cls, spec)
        cfg = GAConfig(population=16, generations=6)
        res = GeneticAlgorithm(genome, chorale_rules(), cfg, seed=3).run()
        best = [h.best for h in res.history]
        assert best == sorted(best)
        assert res.fitness == best[-1]
        check_decoded(genome, res.genotype, spec[0])
        assert res.best == genome.decode(res.genotype)


# ---------------------------------------------------------------- chorales


@pytest.mark.parametrize("name", SAMPLE)
class TestChoraleGenomes:
    def test_fixed_rhythm_encodes_bach(self, name: str) -> None:
        s = chorale(name)
        genome = FixedRhythmVoices(s)
        g = genome.encode(s)
        back = genome.decode(g)
        assert back.voices[0] == s.voices[0]
        assert back.duration == s.duration
        assert genome.encode(back) == g

    def test_progression_encodes_bach(self, name: str) -> None:
        s = chorale(name)
        genome = ProgressionVoicing(s)
        g = genome.encode(s)
        numerals, _ = g
        assert len(numerals) == genome.length
        for i, n in enumerate(numerals):
            assert n == HOLD or n in genome.numerals(i), (i, n)
        back = genome.decode(g)
        assert back.voices[0].pitches == s.voices[0].pitches

    def test_progression_numerals_contain_melody(self, name: str) -> None:
        s = chorale(name)
        genome = ProgressionVoicing(s)
        mel = genome.melody_pitches
        for i in range(genome.length):
            opts = genome.numerals(i)
            assert opts
            if i == 0:
                assert HOLD not in opts
            chords = [n for n in opts if n != HOLD]
            assert chords
            fitting = [n for n in chords if mel[i].pitch_name in genome.chord_tones(n, i)]
            # Either every offered chord contains the melody note, or none does (fallback).
            assert len(fitting) in (0, len(chords)), (i, mel[i], chords)

    @pytest.mark.parametrize("cls", GENOMES)
    def test_initializers_and_repair(self, name: str, cls: type) -> None:
        s = chorale(name)
        genome = cls(s)
        rng = random.Random(5)
        repair: Any = ProgressionRepair() if cls is ProgressionVoicing else Repair()
        for init in ("random", "tonic", "harmonic"):
            g = repair(genome, getattr(genome, init)(rng), rng)
            out = genome.decode(g)
            assert out.voices[0] == s.voices[0]
            assert in_ranges(genome, out)
            assert out.meter_map == s.meter_map
            assert out.key_map == s.key_map


# ---------------------------------------------------------------- seeds and search


@settings(deadline=None, max_examples=20, suppress_health_check=[HealthCheck.too_slow])
@given(st.integers(0, 10**6), st.sampled_from(GENOMES))
def test_ga_is_reproducible(seed: int, cls: type) -> None:
    genome = cls(Voice("E5q D5q C5q D5q E5h"), key="C major")
    cfg = GAConfig(population=10, generations=4)
    a = GeneticAlgorithm(genome, chorale_rules(), cfg, seed=seed).run()
    b = GeneticAlgorithm(genome, chorale_rules(), cfg, seed=seed).run()
    assert a.genotype == b.genotype
    assert a.fitness == b.fitness


@settings(deadline=None, max_examples=15, suppress_health_check=[HealthCheck.too_slow])
@given(st.integers(0, 10**6), st.sampled_from(GENOMES))
def test_map_elites_cells_are_consistent(seed: int, cls: type) -> None:
    genome = cls(Voice("G4q A4q B4q C5q D5q C5q B4h"), key="C major")
    qd = MapElites(genome, chorale_rules(), [harmonic_rhythm(4), motion(4), sevenths(3)], seed=seed)
    archive = qd.run(iterations=5, batch=8)
    for cell, elite in archive.grid().items():
        again = qd.evaluate(elite.genotype)
        assert archive.cell(again.descriptors) == cell
        assert again.fitness == elite.fitness
    assert archive.qd_score == pytest.approx(sum(e.fitness for e in archive))


@settings(deadline=None, max_examples=30)
@given(st.integers(0, 10**6), st.sampled_from(["C major", "A minor", "F# major", "Eb minor"]))
def test_gp_programs_evaluate(seed: int, key: str) -> None:
    pset = motif_primitives(Key(key))
    rng = random.Random(seed)
    motif = Voice("C4q E4q G4h").transpose_diatonic(0, Key(key))
    for depth in range(1, 7):
        tree = pset.generate(Voice, rng, depth)
        try:
            out = tree.evaluate(motif=motif)
        except ValueError:
            continue  # e.g. transposed past the largest accidental
        assert isinstance(out, Voice)
        assert str(pset.parse(str(tree))) == str(tree)


def test_gp_with_failing_fitness_still_runs() -> None:
    pset = motif_primitives(Key("C major"))

    def fitness(v: Voice) -> float:
        if len(v) > 6:
            raise ValueError("too long")
        return float(len(v))

    res = GeneticProgramming(
        pset, fitness, {"motif": Voice("C4q D4q")}, GPConfig(population=20, generations=5), seed=0
    ).run()
    assert res.fitness <= 6
