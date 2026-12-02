"""Tests for the multi-objective adapter (musicai.evo.pymoo)."""

import math

import pytest

from musicai.evo import FixedRhythmVoices, ProgressionVoicing
from musicai.evo.pymoo import Front, Solution, _partitions, run, surprisal, violations
from musicai.fitness import ScaleDegrees, StyleModel, chorale_rules
from musicai.score import Score, Voice

MELODY = Voice("G4q A4q B4q C5q D5q C5q B4h^")


def spread(score: Score) -> float:
    return float(len({str(p) for v in score.voices for p in v.pitches}))


OBJECTIVES = {"violations": violations(chorale_rules()), "spread": spread}


def dominates(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    return all(x <= y for x, y in zip(a, b, strict=True)) and a != b


class TestObjectives:
    def test_violations_zero_for_clean_cadence(self) -> None:
        s = Score(
            Voice("C5h B4h C5w")
            | Voice("E4h D4h E4w")
            | Voice("G3h G3h G3w")
            | Voice("C3h G2h C3w"),
            key="C major",
        )
        assert violations(chorale_rules())(s) == 0

    def test_surprisal_labels_and_empty(self) -> None:
        tunes = [Score([Voice(t)], key="C major") for t in ["C4q D4q E4q C4q", "E4q D4q C4h"]]
        style = StyleModel.fit(tunes, [ScaleDegrees()], order=2, folds=2)
        assert surprisal(style, ["scale-degree"])(tunes[0]) == surprisal(style)(tunes[0])
        assert surprisal(style, ["nothing"])(tunes[0]) == math.inf

    def test_partitions(self) -> None:
        assert _partitions(2, 100) == 99
        assert math.comb(_partitions(3, 100) + 2, 2) <= 100


class TestFront:
    def test_container(self) -> None:
        s = Solution(Score([Voice("C4w")]), (), {"a": 1.0, "b": 2.0})
        front = Front((s, s), ("a", "b"), 1, 2)
        assert len(front) == 2
        assert front[0] is s
        assert list(front) == [s, s]
        assert front.table() == [(1.0, 2.0), (1.0, 2.0)]


@pytest.fixture(scope="module")
def pymoo_installed() -> None:
    pytest.importorskip("pymoo")


@pytest.mark.usefixtures("pymoo_installed")
class TestRun:
    @pytest.mark.parametrize("genome_cls", [FixedRhythmVoices, ProgressionVoicing])
    def test_front_is_nondominated(self, genome_cls: type) -> None:
        genome = genome_cls(MELODY, key="C major")
        front = run(genome, OBJECTIVES, population=16, generations=6, seed=2)
        assert front.names == ("violations", "spread")
        assert front.generations == 6
        assert front.evaluations > 0
        table = front.table()
        assert table == sorted(table)
        for a in table:
            assert not any(dominates(b, a) for b in table)
        for sol in front:
            assert sol.score.voices[0] == MELODY
            assert genome.decode(sol.genotype) == sol.score

    def test_front_has_distinct_scores(self) -> None:
        # Holds and repeated numerals give several genotypes per score; the population and
        # the front are deduplicated by score, so the front holds one entry per harmonization.
        genome = ProgressionVoicing(MELODY + MELODY, key="C major")
        front = run(genome, OBJECTIVES, population=30, generations=10, seed=1)
        scores = [s.score for s in front]
        assert len(set(scores)) == len(scores)  # 12 entries, 11 scores before the fix

    def test_reproducible(self) -> None:
        genome = ProgressionVoicing(MELODY, key="C major")
        a = run(genome, OBJECTIVES, population=12, generations=4, seed=5)
        b = run(genome, OBJECTIVES, population=12, generations=4, seed=5)
        assert a.table() == b.table()
        assert [s.genotype for s in a] == [s.genotype for s in b]

    def test_nsga3_and_options(self) -> None:
        genome = FixedRhythmVoices(MELODY, key="C major")
        front = run(
            genome,
            OBJECTIVES,
            population=12,
            generations=3,
            seed=0,
            algorithm="nsga3",
            init="tonic",
            repair=None,
        )
        assert len(front) >= 1

    def test_single_objective(self) -> None:
        genome = FixedRhythmVoices(MELODY, key="C major")
        front = run(
            genome,
            {"violations": OBJECTIVES["violations"]},
            population=12,
            generations=3,
            seed=0,
            init="random",
        )
        assert len({s.objectives["violations"] for s in front}) == 1

    @pytest.mark.parametrize(
        ("kwargs", "match"),
        [
            ({"algorithm": "moead"}, "algorithm"),
            ({"init": "smart"}, "init"),
            ({"repair": "auto"}, "repair"),
        ],
    )
    def test_bad_options(self, kwargs: dict[str, str], match: str) -> None:
        genome = FixedRhythmVoices(MELODY, key="C major")
        with pytest.raises(ValueError, match=match):
            run(genome, OBJECTIVES, population=4, generations=1, **kwargs)  # type: ignore[arg-type]

    def test_no_objectives(self) -> None:
        with pytest.raises(ValueError, match="objective"):
            run(FixedRhythmVoices(MELODY), {})
