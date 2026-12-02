"""Tests for MAP-Elites (musicai.evo.qd)."""

import math
from random import Random

import pytest

from musicai.evo import FixedRhythmVoices, ProgressionVoicing
from musicai.evo.qd import (
    Archive,
    Descriptor,
    Elite,
    MapElites,
    harmonic_rhythm,
    motion,
    sevenths,
)
from musicai.fitness import Context, chorale_rules
from musicai.score import Score, Voice

MELODY = Voice("G4q A4q B4q C5q D5q C5q B4h^")


def zero(ctx: Context) -> float:
    return 0.0


class TestDescriptor:
    def test_bins(self) -> None:
        d = Descriptor("x", zero, 0, 1, 4)
        assert [d.bin(v) for v in (-5, 0, 0.24, 0.25, 0.99, 1, 7)] == [0, 0, 0, 1, 3, 3, 3]
        assert d.bin(math.nan) == 0

    @pytest.mark.parametrize(("low", "high", "bins"), [(0, 1, 0), (1, 1, 3), (2, 1, 3)])
    def test_invalid(self, low: float, high: float, bins: int) -> None:
        with pytest.raises(ValueError, match="bins"):
            Descriptor("x", zero, low, high, bins)

    def test_builtins_on_monophony(self) -> None:
        ctx = Context(Score([Voice("C4w")]))
        assert harmonic_rhythm().func(ctx) == 0.0
        assert motion().func(ctx) == 0.0
        assert sevenths().func(ctx) == 0.0

    def test_names(self) -> None:
        assert [d.name for d in (harmonic_rhythm(), motion(), sevenths())] == [
            "harmonic-rhythm",
            "motion",
            "sevenths",
        ]


class TestArchive:
    def test_replacement_and_order(self) -> None:
        a = Archive([Descriptor("x", zero, 0, 1, 2), Descriptor("y", zero, 0, 1, 2)])
        assert a.add(Elite("a", 0.3, (0.1, 0.1), 1))
        assert a.add(Elite("b", 0.9, (0.9, 0.1), 2))
        assert not a.add(Elite("c", 0.2, (0.2, 0.2), 3))
        assert a.add(Elite("d", 0.5, (0.2, 0.2), 4))
        assert [e.genotype for e in a] == ["b", "d"]
        assert a.coverage == 0.5
        assert a.qd_score == pytest.approx(1.4)
        assert set(a.grid()) == {(0, 0), (1, 0)}


class TestMapElites:
    @pytest.mark.parametrize("genome_cls", [FixedRhythmVoices, ProgressionVoicing])
    def test_fills_archive(self, genome_cls: type) -> None:
        genome = genome_cls(MELODY, key="C major")
        qd = MapElites(genome, chorale_rules(), [harmonic_rhythm(4), motion(4)], seed=0)
        archive = qd.run(iterations=10, batch=10)
        assert len(archive) >= 2
        assert qd.evaluations <= 10 + 10 * 10
        for cell, elite in archive.grid().items():
            assert archive.cell(elite.descriptors) == cell
            assert qd.evaluate(elite.genotype).fitness == elite.fitness

    def test_continues_and_improves(self) -> None:
        genome = ProgressionVoicing(MELODY, key="C major")
        qd = MapElites(genome, chorale_rules(), [motion(3)], seed=3, init="tonic")
        first = qd.run(iterations=3, batch=6).qd_score
        assert qd.run(iterations=10, batch=6).qd_score >= first

    def test_reproducible(self) -> None:
        def go() -> list[tuple[object, float]]:
            genome = FixedRhythmVoices(MELODY, key="C major")
            qd = MapElites(genome, chorale_rules(), [sevenths(3), motion(3)], seed=7)
            return [(e.genotype, e.fitness) for e in qd.run(iterations=4, batch=5)]

        assert go() == go()

    def test_options(self) -> None:
        genome = FixedRhythmVoices(MELODY, key="C major")
        qd = MapElites(
            genome,
            chorale_rules(),
            [motion(2)],
            repair=None,
            crossover_rate=1.0,
            init="random",
            seed=0,
        )
        assert len(qd.run(iterations=2, batch=4, initial=4)) >= 1
        assert qd.evaluate(genome.tonic(Random(0))).found == qd.evaluations

    def test_errors(self) -> None:
        genome = FixedRhythmVoices(MELODY, key="C major")
        with pytest.raises(ValueError, match="descriptor"):
            MapElites(genome, chorale_rules(), [])
        with pytest.raises(ValueError, match="init"):
            MapElites(genome, chorale_rules(), [motion()], init="smart")
