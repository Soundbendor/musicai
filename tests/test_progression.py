"""Tests for the ProgressionVoicing genome, its operators and the GA running it."""

import itertools
from random import Random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.evo import (
    HOLD,
    ChangeNumeral,
    FixedRhythmVoices,
    GAConfig,
    GeneticAlgorithm,
    Invert,
    NumeralPrior,
    OnePoint,
    ProgressionGenotype,
    ProgressionOnePoint,
    ProgressionRepair,
    ProgressionVoicing,
    Repair,
    Revoice,
    SmoothVoicing,
    bach_prior,
    default_numerals,
    progression_mutations,
)
from musicai.fitness import chorale_rules
from musicai.score import Score, Voice
from musicai.theory import Key, Pitch

MELODY = Voice("G4q A4q B4q C5q D5q C5q B4h^ C5q B4q A4q G4q A4q B4q C5h^")
GENOME = ProgressionVoicing(MELODY, key="C major")
MINOR = ProgressionVoicing(Voice("A4q B4q C5q B4q A4h^"), key="A minor")
seeds = st.integers(0, 10_000)


def check(genome: ProgressionVoicing, g: ProgressionGenotype) -> None:
    """Assert the genotype invariants."""
    numerals, rows = g
    assert len(numerals) == genome.length
    assert len(rows) == genome.voices
    assert all(len(r) == genome.length for r in rows)
    assert numerals[0] != HOLD
    for i, n in enumerate(numerals):
        assert n in genome.numerals(i)
        col = tuple(r[i] for r in rows)
        if n == HOLD:
            assert col == tuple(r[i - 1] for r in rows)
        else:
            tones = genome.chord_tones(n, i)
            assert all(p.pitch_name in tones for p in col), (n, col)


class TestNumerals:
    @pytest.mark.parametrize(
        "key", ["C major", "A minor", "D dorian", "E phrygian", "G mixolydian", "Eb major"]
    )
    def test_all_readable(self, key: str) -> None:
        k = Key(key)
        numerals = default_numerals(k)
        assert len(numerals) >= 8
        assert numerals[-1] == "V/V"
        for n in numerals:
            assert k.chord(n).quality is not None

    def test_minor(self) -> None:
        assert default_numerals(Key("A minor"))[:7] == (
            "i",
            "iio",
            "III",
            "iv",
            "V",
            "VI",
            "viio",
        )

    def test_allowed_hold_melody(self) -> None:
        for i in range(GENOME.length):
            allowed = GENOME.numerals(i)
            assert (HOLD in allowed) == (i > 0)
            top = GENOME.melody_pitches[i].pitch_name
            assert all(top in GENOME.chord_tones(n, i) for n in allowed if n != HOLD)

    def test_chromatic_melody_allows_all(self) -> None:
        genome = ProgressionVoicing(Voice("C#5w"), key="C major")
        assert genome.numerals(0) == default_numerals(Key("C major"))

    def test_custom_vocabulary(self) -> None:
        genome = ProgressionVoicing(Voice("C5h G4h"), key="C major", numerals=lambda k: ["I"])
        assert genome.numerals(0) == ("I",)
        assert genome.numerals(1) == ("I", HOLD)

    def test_bad_vocabulary(self) -> None:
        with pytest.raises(TypeError, match="numerals"):
            ProgressionVoicing(Voice("C5w"), numerals=["I"])  # type: ignore[arg-type]

    def test_chord_tones_root_first(self) -> None:
        assert [str(n) for n in GENOME.chord_tones("V7", 0)] == ["G", "B", "D", "F"]
        assert GENOME.chord_tones("V7", 0) is GENOME.chord_tones("V7", 1)  # cached

    def test_candidates(self) -> None:
        for v, r in enumerate(GENOME.ranges):
            cands = GENOME.candidates(v, 0, "V")
            assert cands == tuple(sorted(cands, key=lambda p: p.semitones))
            assert all(p in r and p.pitch_name in GENOME.chord_tones("V", 0) for p in cands)


class TestVoicing:
    @given(seeds, st.integers(0, 13))
    def test_voice_is_ordered_chord(self, seed: int, i: int) -> None:
        rng = Random(seed)
        n = rng.choice([x for x in GENOME.numerals(i) if x != HOLD])
        col = GENOME.voice(i, n, None, rng)
        tones = GENOME.chord_tones(n, i)
        assert all(p.pitch_name in tones for p in col)
        top = GENOME.melody_pitches[i]
        pitches = [top, *col]
        assert all(a.semitones >= b.semitones for a, b in itertools.pairwise(pitches))
        names = {top.pitch_name, *(p.pitch_name for p in col)}
        assert tones[0] in names
        assert tones[1] in names

    def test_voice_leading_is_smooth(self) -> None:
        prev = (Pitch("E4"), Pitch("C4"), Pitch("C3"))
        col = GENOME.voice(1, "V", prev, Random(1))
        assert all(
            abs(a.semitones - b.semitones) <= 5 for a, b in zip(col[:2], prev[:2], strict=True)
        )

    def test_harmony_follows_holds(self) -> None:
        g = GENOME.tonic(Random(0))
        for i, n in enumerate(g[0]):
            h = GENOME.harmony(g, i)
            assert h != HOLD
            if n != HOLD:
                assert h == n


class TestGenotypes:
    @given(seeds)
    def test_initializers(self, seed: int) -> None:
        for draw in (GENOME.random, GENOME.harmonic, GENOME.tonic):
            check(GENOME, draw(Random(seed)))
        check(MINOR, MINOR.harmonic(Random(seed)))

    def test_harmonic_has_no_holds(self) -> None:
        assert HOLD not in GENOME.harmonic(Random(0))[0]

    def test_tonic(self) -> None:
        g = GENOME.tonic(Random(0))
        assert set(g[0]) <= {"I", HOLD}

    def test_decode_keeps_melody(self) -> None:
        s = GENOME.decode(GENOME.harmonic(Random(0)))
        assert s.voices[0] == MELODY
        assert len(s.voices) == 4

    @given(seeds)
    def test_encode_round_trip_voicings(self, seed: int) -> None:
        g = GENOME.harmonic(Random(seed))
        assert GENOME.encode(GENOME.decode(g))[1] == g[1]

    def test_encode_analyzes(self) -> None:
        genome = ProgressionVoicing(Voice("E5h D5h C5w"), key="C major")
        s = Score(
            Voice("E5h D5h C5w")
            | Voice("G4h G4h G4w")
            | Voice("C4h B3h E4w")
            | Voice("C3h G2h C3w")
        )
        assert genome.encode(s)[0] == ("I", "V", "I")

    def test_encode_unknown_chord_holds(self) -> None:
        genome = ProgressionVoicing(Voice("C5h C5h"), key="C major")
        s = Score(Voice("C5h C5h") | Voice("B4h B4h") | Voice("F4h F#4h") | Voice("C3h C3h"))
        numerals = genome.encode(s)[0]
        assert numerals[1] == HOLD

    def test_normalize(self) -> None:
        g = GENOME.random(Random(3))
        assert GENOME.normalize(g) is g
        numerals = ("I", HOLD, *g[0][2:]) if g[0][0] == "I" else g[0]
        n = GENOME.normalize((numerals, g[1]))
        if numerals[1] == HOLD:
            assert tuple(r[1] for r in n[1]) == tuple(r[0] for r in n[1])


class TestOperators:
    @given(seeds)
    def test_mutations_keep_invariants(self, seed: int) -> None:
        rng = Random(seed)
        g = GENOME.harmonic(rng)
        for _ in range(20):
            g = rng.choice(progression_mutations())(GENOME, g, rng)
            check(GENOME, g)

    @given(seeds)
    def test_crossover_keeps_invariants(self, seed: int) -> None:
        rng = Random(seed)
        a, b = GENOME.harmonic(rng), GENOME.tonic(rng)
        for at in ("any", "beat", "bar", "phrase"):
            c, d = ProgressionOnePoint(at)(GENOME, a, b, rng)
            check(GENOME, c)
            check(GENOME, d)

    def test_crossover_one_note(self) -> None:
        genome = ProgressionVoicing(Voice("C5w"), key="C major")
        a, b = genome.tonic(Random(0)), genome.harmonic(Random(1))
        assert ProgressionOnePoint()(genome, a, b, Random(0)) == (a, b)

    @given(seeds)
    def test_repair_keeps_invariants(self, seed: int) -> None:
        rng = Random(seed)
        g = GENOME.random(rng)
        r = ProgressionRepair()(GENOME, g, rng)
        check(GENOME, r)
        assert r[0] == g[0]

    def test_change_numeral_to_hold(self) -> None:
        genome = ProgressionVoicing(Voice("C5h C5h"), key="C major", numerals=lambda k: ["I"])
        g = genome.tonic(Random(0))
        h = ChangeNumeral()(genome, g, Random(0))
        check(genome, h)

    def test_no_change_possible(self) -> None:
        genome = ProgressionVoicing(Voice("C5w"), key="C major", numerals=lambda k: ["I"])
        g = genome.tonic(Random(0))
        assert ChangeNumeral()(genome, g, Random(0)) == g

    def test_all_holds_leave_chord_ops_idle(self) -> None:
        g = GENOME.tonic(Random(0))
        holds = (g[0][0], *(HOLD,) * (GENOME.length - 1))
        g = GENOME.normalize((holds, g[1]))
        g = (holds, g[1])
        for op in (Revoice(), Invert(), SmoothVoicing()):
            check(GENOME, op(GENOME, g, Random(1)))

    def test_names(self) -> None:
        assert [m.name for m in progression_mutations()] == [
            "change-numeral",
            "revoice",
            "invert",
            "smooth-voicing",
        ]


class TestGA:
    def test_runs_with_defaults(self) -> None:
        ga = GeneticAlgorithm(
            GENOME, chorale_rules(), GAConfig(population=20, generations=5), seed=1
        )
        result = ga.run()
        assert result.operators == tuple(m.name for m in progression_mutations())
        assert result.best.voices[0] == MELODY
        check(GENOME, result.genotype)
        assert result.history[-1].best >= result.history[0].best

    @pytest.mark.parametrize("init", ["random", "tonic", "harmonic"])
    def test_inits(self, init: str) -> None:
        cfg = GAConfig(population=6, generations=1, init=init)
        result = GeneticAlgorithm(GENOME, chorale_rules(), cfg, seed=0).run()
        check(GENOME, result.genotype)

    def test_no_repair(self) -> None:
        cfg = GAConfig(population=6, generations=2)
        result = GeneticAlgorithm(GENOME, chorale_rules(), cfg, repair=None, seed=0).run()
        check(GENOME, result.genotype)

    def test_bad_repair(self) -> None:
        with pytest.raises(ValueError, match="repair"):
            GeneticAlgorithm(GENOME, chorale_rules(), repair="auto")

    def test_fixed_rhythm_defaults_unchanged(self) -> None:
        ga = GeneticAlgorithm(FixedRhythmVoices(MELODY, key="C major"), chorale_rules())
        assert ga.crossover == OnePoint("bar")
        assert ga.repair == Repair()


# ---------------------------------------------------------------- NumeralPrior


BACHLIKE = NumeralPrior({"^": {"I": 50}, "I": {"V": 40, "IV": 10}, "V": {"I": 40, "vi": 5}})


def test_prior_probabilities_and_validation() -> None:
    assert BACHLIKE.probability("I", "V", ("V", "IV")) == pytest.approx(41 / 52)
    assert BACHLIKE.probability("ii", "V", ("V", "IV")) == 0.5  # unseen context: uniform
    with pytest.raises(ValueError, match="smoothing"):
        NumeralPrior({}, smoothing=0)
    with pytest.raises(ValueError, match="non-negative"):
        NumeralPrior({"I": {"V": -1}})
    with pytest.raises(ValueError, match="numeral prior"):
        NumeralPrior.from_dict({"format": "other"})
    assert NumeralPrior.from_dict(BACHLIKE.to_dict()) == BACHLIKE
    assert NumeralPrior({}) != BACHLIKE
    assert "contexts" in repr(BACHLIKE)


def test_prior_choose_follows_weights() -> None:
    rng = Random(0)
    draws = [BACHLIKE.choose("I", ("V", "IV"), rng) for _ in range(4000)]
    assert draws.count("V") / len(draws) == pytest.approx(41 / 52, abs=0.03)


def test_prior_fit_counts_holds_and_skips() -> None:
    s = Score(
        Voice("E5q D5q C5h") | Voice("G4q G4q G4h") | Voice("C4q B3q E4h") | Voice("C3q G2q C3h"),
        key="C major",
    )
    prior = NumeralPrior.fit([s, s])
    assert prior.counts == {"^": {"I": 2.0}, "I": {"V": 2.0}, "V": {"I": 2.0}}
    held = Score(
        Voice("E5q F5q E5h") | Voice("C5q C5q C5h") | Voice("G4q G4q G4h") | Voice("C3q C3q C3h"),
        key="C major",
    )
    assert NumeralPrior.fit([held]).counts["I"] == {"=": 1.0, "I": 1.0}
    gap = Score(
        Voice("E5q D5q") | Voice("rq G4q") | Voice("C4q B3q") | Voice("C3q G2q"), key="C major"
    )
    with pytest.raises(ValueError, match="silent"):
        NumeralPrior.fit([gap])
    assert NumeralPrior.fit([gap, s], errors="skip").counts == NumeralPrior.fit([s]).counts
    with pytest.raises(ValueError, match="errors"):
        NumeralPrior.fit([s], errors="ignore")


def test_prior_biases_the_genome() -> None:
    strong = NumeralPrior({"^": {"I": 10**6}, "I": {"V": 10**6}, "V": {"I": 10**6}})
    genome = ProgressionVoicing(MELODY, key="C major", prior=strong)
    assert genome.prior is strong
    rng = Random(1)
    g = genome.harmonic(rng)
    check(genome, g)
    # Wherever the melody allows the prior's choice, the genome takes it.
    for i, n in enumerate(g[0]):
        prev = g[0][i - 1] if i else "^"
        want = {"^": "I", "I": "V", "V": "I"}.get(prev)
        if want in genome.numerals(i):
            assert n == want, (i, prev, n)
    for _ in range(50):
        g = ChangeNumeral()(genome, g, rng)
        check(genome, g)
    check(genome, genome.random(rng))


@given(seeds)
def test_no_prior_is_uniform_as_before(seed: int) -> None:
    # Without a prior the genome draws exactly as M4 did (same random stream).
    rng = Random(seed)
    expected = [
        rng.choice([n for n in GENOME.numerals(i) if n != HOLD]) for i in range(GENOME.length)
    ]
    assert list(GENOME.harmonic(Random(seed))[0]) == expected


def test_bach_prior_is_bundled_and_fresh() -> None:
    prior = bach_prior()
    assert prior == bach_prior()
    assert prior is not bach_prior()
    assert prior.smoothing == 1.0
    assert prior.counts["V"]["I"] > prior.counts["V"]["IV"]
    assert sum(sum(row.values()) for row in prior.counts.values()) == 15827
