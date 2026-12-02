"""Tests for typed genetic programming (musicai.evo.gp)."""

import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.evo.gp import (
    GeneticProgramming,
    GPConfig,
    Primitive,
    PrimitiveSet,
    Tree,
    motif_primitives,
    to_deap,
)
from musicai.score import Voice
from musicai.theory import Key

PSET = motif_primitives(Key("C major"))
MOTIF = Voice("C4q D4q E4h")


def well_typed(tree: Tree) -> bool:
    node = tree.node
    if isinstance(node, Primitive):
        return tuple(c.ret for c in tree.children) == node.args and all(
            well_typed(c) for c in tree.children
        )
    return not tree.children


class TestPrimitive:
    def test_missing_annotation(self) -> None:
        def bad(v: Voice, n):  # type: ignore[no-untyped-def]
            return v

        with pytest.raises(TypeError, match="annotations"):
            Primitive.from_function(bad)

    def test_non_class_annotation(self) -> None:
        def bad(v: list[int]) -> Voice:
            return MOTIF

        with pytest.raises(TypeError, match="classes"):
            Primitive.from_function(bad)


class TestPrimitiveSet:
    def test_duplicate_name(self) -> None:
        pset = PrimitiveSet(int)
        pset.add_terminal(1)
        with pytest.raises(ValueError, match="already"):
            pset.add_terminal(1)

    @pytest.mark.parametrize(
        ("text", "match"),
        [
            ("nothing", "unknown"),
            ("retrograde", "arguments"),
            ("shift(motif, motif)", "takes"),
            ("retrograde(motif) x", "unexpected"),
            ("retrograde(motif motif)", "unknown|expected"),
        ],
    )
    def test_parse_errors(self, text: str, match: str) -> None:
        with pytest.raises(ValueError, match=match):
            PSET.parse(text)

    def test_parse_roundtrip(self) -> None:
        text = "concat(augment(head(motif), x2), shift(invert(tail(motif)), add(-1, negate(3))))"
        tree = PSET.parse(text)
        assert str(tree) == text
        assert PSET.parse(str(tree)) == tree
        assert well_typed(tree)

    def test_generate_impossible(self) -> None:
        pset = PrimitiveSet(int)

        def f(a: str) -> int:
            return len(a)

        pset.add_function(f)
        with pytest.raises(ValueError, match="no tree"):
            pset.generate(int, random.Random(0), 3)

    @given(st.integers(0, 10**6), st.integers(1, 6), st.booleans())
    def test_generate_well_typed(self, seed: int, depth: int, full: bool) -> None:
        tree = PSET.generate(Voice, random.Random(seed), depth, full=full)
        assert tree.ret is Voice
        assert tree.depth <= depth
        assert well_typed(tree)
        assert isinstance(tree.evaluate(motif=MOTIF), Voice)


class TestOperators:
    @given(st.integers(0, 10**6))
    def test_mutation_and_crossover_keep_types(self, seed: int) -> None:
        rng = random.Random(seed)
        gp = GeneticProgramming(PSET, len, {"motif": MOTIF}, seed=seed)
        a = PSET.generate(Voice, rng, 4)
        b = PSET.generate(Voice, rng, 4)
        for child in (gp.mutate(a), gp.crossover(a, b)):
            assert child.ret is Voice
            assert well_typed(child)

    def test_crossover_without_shared_types(self) -> None:
        gp = GeneticProgramming(PSET, len, {"motif": MOTIF}, seed=0)
        a = PSET.parse("motif")
        b = PSET.parse("3")
        assert gp.crossover(a, b) is a

    def test_failing_tree_scores_minus_infinity(self) -> None:
        def boom(v: Voice) -> float:
            raise ValueError

        gp = GeneticProgramming(PSET, boom, {"motif": MOTIF})
        assert gp.evaluate(PSET.parse("motif")) == float("-inf")


class TestRun:
    def test_finds_target_duration(self) -> None:
        gp = GeneticProgramming(
            PSET,
            lambda v: -abs(float(v.duration) - 3),
            {"motif": MOTIF},
            GPConfig(population=40, generations=15),
            seed=1,
        )
        result = gp.run()
        assert result.fitness == 0
        assert float(result.value.duration) == 3
        assert list(result.history) == sorted(result.history)
        assert result.best.depth <= GPConfig().max_depth

    def test_reproducible(self) -> None:
        def go() -> str:
            cfg = GPConfig(population=20, generations=4)
            return str(GeneticProgramming(PSET, len, {"motif": MOTIF}, cfg, seed=4).run().best)

        assert go() == go()


def test_to_deap() -> None:
    pytest.importorskip("deap")
    dset = to_deap(PSET)
    assert dset.ret is Voice
    assert dset.arguments == ["motif"]
    assert {"concat", "shift", "add"} <= {p.name for ps in dset.primitives.values() for p in ps}
