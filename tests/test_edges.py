"""Edge cases: input validation, foreign operands, fallbacks and boundaries (2026-12-02).

Written from the lines the rest of the suite never reached, plus the boundaries next to
them. Each test states the behavior a user can rely on.
"""

import math
import operator
from fractions import Fraction

import pytest

from musicai.evo import (
    GAConfig,
    GeneticAlgorithm,
    NumeralPrior,
    ProgressionVoicing,
)
from musicai.score import Note, Rest, Score, Texture, Voice
from musicai.theory import (
    Chord,
    Duration,
    EqualTemperament,
    Interval,
    JustIntonation,
    Key,
    KeyMap,
    Meter,
    MeterMap,
    NotatedValue,
    NoteType,
    Offset,
    PCInterval,
    PCSet,
    Pitch,
    PitchClass,
    PitchName,
    Quality,
    RegularTemperament,
    RomanNumeral,
    ScalaTuning,
    Scale,
    ScaleDegree,
    Step,
    TimeSignature,
    WellTemperament,
)

FOREIGN = [object(), "C4", 1.5, None]


# ---------------------------------------------------------------- comparisons with foreign types


@pytest.mark.parametrize(
    "value",
    [
        Duration(1, 4),
        Offset(1, 4),
        Pitch("C4"),
        PitchName("C"),
        Interval("M3"),
        PitchClass(0),
        PCInterval(3),
        PCSet([0, 4, 7]),
        KeyMap("C major"),
    ],
    ids=type,
)
@pytest.mark.parametrize("other", FOREIGN, ids=["object", "str", "float", "None"])
def test_equality_with_foreign_types_is_false(value: object, other: object) -> None:
    assert (value == other) is False
    assert (value != other) is True


@pytest.mark.parametrize(
    "value",
    [Duration(1, 4), Offset(1, 4), Pitch("C4"), PitchClass(0), PCSet([0, 4])],
    ids=type,
)
@pytest.mark.parametrize("op", [operator.lt, operator.le, operator.gt, operator.ge])
def test_ordering_with_foreign_types_raises(value: object, op: object) -> None:
    with pytest.raises(TypeError):
        op(value, object())  # type: ignore[operator]


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (Offset(1, 4), Offset(1, 2)),
        (Pitch("C4"), Pitch("D4")),
        (PitchClass(1), PitchClass(2)),
    ],
)
def test_orderings_are_consistent(a: object, b: object) -> None:
    assert a < b  # type: ignore[operator]
    assert a <= b  # type: ignore[operator]
    assert b > a  # type: ignore[operator]
    assert b >= a  # type: ignore[operator]
    assert a >= a  # type: ignore[operator]
    assert not a > a  # type: ignore[operator]


@pytest.mark.parametrize(
    ("value", "other"),
    [
        (Duration(1, 4), "q"),
        (Offset(1, 4), Pitch("C4")),
        (Pitch("C4"), 2),
        (Interval("M3"), "M3"),
        (PitchClass(0), Pitch("C4")),
        (KeyMap("C major"), 2),
        (Voice("C4q"), 2),
        (Texture([Voice("C4q")]), 2),
    ],
    ids=lambda v: type(v).__name__,
)
def test_arithmetic_with_foreign_types_raises(value: object, other: object) -> None:
    for op in (operator.add, operator.sub):
        with pytest.raises(TypeError):
            op(value, other)


# ---------------------------------------------------------------- unary operators and identities


def test_unary_plus_is_identity() -> None:
    for v in (Duration(3, 8), Interval("-m3")):
        assert +v == v


def test_negation_round_trips() -> None:
    d, i = -Duration(3, 8), -Interval("A4")
    assert -d == Duration(3, 8)
    assert -i == Interval("A4")


def test_pc_arithmetic_wraps() -> None:
    assert PitchClass(11) - PitchClass(1) == PCInterval(10)
    assert PCInterval(5) * 3 == PCInterval(3)
    assert 3 * PCInterval(5) == PCInterval(3)
    assert int(PitchClass(7)) == 7
    assert int(PCInterval(-1)) == 11
    assert PitchClass(1) < PitchClass(2)


def test_pcset_ordering_is_subset_order() -> None:
    assert PCSet([0]) < PCSet([0, 7])
    assert not PCSet([0, 1]) < PCSet([0, 2])
    assert not PCSet([0, 2]) < PCSet([0, 1])


def test_offset_quarter_length() -> None:
    assert Offset(3, 8).quarter_length == Fraction(3, 2)
    assert Offset(Offset(1, 2)) == Offset(1, 2)
    assert Duration(Duration(1, 2)) == Duration(1, 2)


# ---------------------------------------------------------------- input validation


@pytest.mark.parametrize(
    ("make", "exc", "match"),
    [
        (lambda: Chord([]), ValueError, "at least one pitch"),
        (lambda: NotatedValue(NoteType.QUARTER, dots=-1), ValueError, "dots"),
        (lambda: Duration(1, 8).tuplet(3), TypeError, "normal"),
        (lambda: ScaleDegree(0), ValueError, "1 to 7"),
        (lambda: ScaleDegree(8), ValueError, "1 to 7"),
        (lambda: Key("H major"), ValueError, "cannot parse key"),
        (lambda: KeyMap("C major", changes={Offset(0): "G major"}), ValueError, "after offset 0"),
        (lambda: KeyMap("C major", changes={Offset(-1): "G major"}), ValueError, "after offset 0"),
        (lambda: TimeSignature((0, 2), 4), ValueError, "positive"),
        (lambda: Pitch(Step.C), TypeError, "octave"),
        (lambda: Pitch("C"), ValueError, "cannot parse pitch"),
        (lambda: Pitch("Q4"), ValueError, "cannot parse pitch"),
        (lambda: PitchName("C$"), ValueError, "unknown accidental"),
        (lambda: EqualTemperament(0), ValueError, "positive"),
        (lambda: EqualTemperament(-12), ValueError, "positive"),
        (lambda: WellTemperament([0.0] * 11), ValueError, "12"),
        (lambda: RomanNumeral("viiø6"), ValueError, "does not fit"),
        (lambda: RomanNumeral("V9"), ValueError, "cannot parse"),
    ],
)
def test_invalid_input_is_rejected(make: object, exc: type, match: str) -> None:
    with pytest.raises(exc, match=match):
        make()  # type: ignore[operator]


def test_meter_positions_outside_the_bar() -> None:
    m = Meter("3/4")
    with pytest.raises(ValueError, match="outside the bar"):
        m.beat_strength(Duration(3, 4))
    with pytest.raises(ValueError, match="outside the bar"):
        m.beat_strength(Duration(-1, 4))


def test_meter_map_rejects_negative_bars_and_offsets() -> None:
    mm = MeterMap("4/4")
    with pytest.raises(ValueError, match="non-negative"):
        mm.bar_start(-1)
    with pytest.raises(ValueError, match="non-negative"):
        mm.locate(Offset(-1, 4))


def test_keymap_scaling_and_transposition() -> None:
    km = KeyMap("C major", changes={Offset(1): "G major"})
    for bad in (0, -1):
        with pytest.raises(ValueError, match="positive"):
            km.scaled(bad)
    assert km - Interval("M2") == km + Interval("-M2")
    assert (km - Interval("M2")).key == Key("Bb major")
    assert repr(KeyMap("C major")) == "KeyMap('C major')"


def test_scale_degree_lookup_boundaries() -> None:
    scale = Scale("C", [Interval(s) for s in ("P1", "M2", "M3", "P4", "P5", "M6", "M7")])
    with pytest.raises(ValueError, match="start at 1"):
        scale.degree(0)
    assert Pitch("E4") in scale
    assert PitchName("F#") not in scale
    assert "E" not in scale  # strings are not pitches


# ---------------------------------------------------------------- chords and numerals


def test_chord_membership_and_iteration() -> None:
    c = Chord("C4 E4 G4")
    assert Pitch("E4") in c
    assert Pitch("E5") not in c
    assert PitchName("G") in c
    assert "E4" not in c
    assert list(c) == [Pitch("C4"), Pitch("E4"), Pitch("G4")]


def test_numeral_properties() -> None:
    rn = RomanNumeral("bVI")
    assert rn.degree == ScaleDegree(6, -1)
    assert RomanNumeral("V7/V").secondary == RomanNumeral("V")
    assert RomanNumeral("V").secondary is None
    assert RomanNumeral("viiø").figure == "viiø"
    quality = RomanNumeral("viiø").quality
    assert quality is not None
    assert str(quality.value) == "half-diminished-seventh"


# ---------------------------------------------------------------- pitches beyond spelling


def test_unspellable_pitch_reprs_do_not_raise() -> None:
    p = Pitch("C4") + Interval("A4") + Interval("A4") + Interval("A4") + Interval("A4")
    text, rendered = repr(p), str(p)
    assert text
    assert rendered


def test_quality_microtone_flags() -> None:
    assert not Quality.MAJOR.is_microtonal
    assert any(q.is_microtonal for q in Quality)


# ---------------------------------------------------------------- tunings


def test_regular_temperament_exact_ratio_limits() -> None:
    t = RegularTemperament(fifth_ratio=Fraction(3, 2))
    assert t.ratio(Pitch("G4"), Pitch("C4")) == Fraction(3, 2)
    stretched = RegularTemperament(fifth_ratio=Fraction(3, 2), octave_cents=1201.0)
    with pytest.raises(ValueError, match="2:1 octave"):
        stretched.ratio(Pitch("G4"), Pitch("C4"))


def test_just_intonation_compound_and_descending_intervals() -> None:
    ji = JustIntonation(Pitch("C4"))
    assert ji.ratio(Pitch("E5")) == ji.ratio(Pitch("E4")) * 2
    assert ji.ratio(Pitch("G3")) == ji.ratio(Pitch("G4")) / 2
    assert ji.ratio(Pitch("C4")) == 1
    assert ji.tonic == Pitch("C4")


def test_named_tunings_expose_their_parameters() -> None:
    assert EqualTemperament(19).divisions == 19
    assert WellTemperament([0.0] * 12, name="flat").name == "flat"
    assert RegularTemperament(fifth_cents=696.0).octave_cents == 1200.0


SCL_12 = "! 12-TET\n12-tone equal\n12\n" + "\n".join(f"{100 * k}.0" for k in range(1, 13))


def test_scala_rejects_malformed_files() -> None:
    with pytest.raises(ValueError, match="lists 3 pitches"):
        ScalaTuning("desc\n3\n100.0\n200.0\n")
    with pytest.raises(ValueError, match="lists 0"):
        ScalaTuning("desc\n0\n")
    with pytest.raises(ValueError, match=r"malformed \.scl"):
        ScalaTuning("desc\nmany\n100.0\n")
    with pytest.raises(ValueError, match=r"malformed \.kbm"):
        ScalaTuning(SCL_12, "12\n0\n127\n60\n69\n440.0\n12\n0\n1\n")
    with pytest.raises(ValueError, match=r"malformed \.kbm"):
        ScalaTuning(SCL_12, "3\n")


def test_scala_blank_description_is_allowed() -> None:
    # The Scala format allows an empty description line.
    t = ScalaTuning("! blank description\n\n1\n2/1\n")
    assert t.description == ""
    assert t.size == 1


@pytest.mark.parametrize("period", ["0.0", "-1200.0"])
def test_scala_rejects_non_positive_period(period: str) -> None:
    with pytest.raises(ValueError, match="period"):
        ScalaTuning(f"desc\n2\n100.0\n{period}\n")


@pytest.mark.parametrize("ratio", ["0/1", "-3/2", "3/0", "3/-2"])
def test_scala_rejects_non_positive_ratios(ratio: str) -> None:
    with pytest.raises(ValueError, match="ratio must be positive"):
        ScalaTuning(f"desc\n2\n{ratio}\n2/1\n")


def test_scala_repr_mentions_description() -> None:
    assert "12-tone equal" in repr(ScalaTuning(SCL_12))


def test_scala_frequencies_are_monotone_and_finite() -> None:
    t = ScalaTuning(SCL_12)
    fs = [t.frequency(Pitch("C0") + Interval.from_steps(0, k)) for k in range(0, 100, 7)]
    assert all(math.isfinite(f) and f > 0 for f in fs)
    assert fs == sorted(fs)


# ---------------------------------------------------------------- voices, textures, scores


def test_texture_and_voice_composition() -> None:
    v, w = Voice("C4q"), Voice("E4q")
    t = v | w
    assert (v | t).voices == (v, v, w)
    assert (t | t).voices == (v, w, v, w)
    assert 2 * t == t * 2
    assert len(Texture()) == 0
    with pytest.raises(TypeError):
        _ = v | 3


def test_score_iterates_its_parts() -> None:
    s = Score(Voice("C5q") | Voice("C4q"))
    assert [len(p.voices) for p in s] == [1, 1]
    assert len(s) == 2


def test_joining_scores_carries_key_changes() -> None:
    a = Score([Voice("C4h C4h")], key="C major")
    b = Score([Voice("D4h D4h")], key=KeyMap("G major", changes={Offset(1, 2): "D major"}))
    joined = a + b
    assert joined.key_map is not None
    assert joined.key_map.changes == ((Offset(1), Key("G major")), (Offset(3, 2), Key("D major")))
    assert joined.duration == Duration(2)


def test_empty_and_rest_only_scores_are_scored_without_crashing() -> None:
    from musicai.fitness import chorale_rules  # noqa: PLC0415

    for s in (
        Score([Voice()]),
        Score([Voice("rw")]),
        Score([Voice("rw"), Voice("rw"), Voice("rw"), Voice("rw")], key="C major"),
        Score([Voice([Rest(Duration(1), fermata=True)])] * 4, key="C major"),
    ):
        report = chorale_rules().evaluate(s)
        assert 0 <= report.fitness <= 1
        assert not report.violations


def test_single_note_scores() -> None:
    from musicai.fitness import chorale_rules  # noqa: PLC0415

    s = Score([Voice([Note("C5", "w", fermata=True)])], key="C major")
    assert 0 <= chorale_rules().evaluate(s).fitness <= 1


# ---------------------------------------------------------------- evo


def test_ga_with_explicit_crossover_and_one_generation() -> None:
    from musicai.evo import ProgressionOnePoint  # noqa: PLC0415
    from musicai.fitness import chorale_rules  # noqa: PLC0415

    genome = ProgressionVoicing(Voice("E5q D5q C5h^"), key="C major")
    result = GeneticAlgorithm(
        genome,
        chorale_rules(),
        GAConfig(population=4, generations=1, elitism=1),
        crossover=ProgressionOnePoint("any"),
        seed=3,
    ).run()
    assert len(result.history) >= 1
    assert 0 <= result.fitness <= 1


def test_ga_rejects_empty_operator_list() -> None:
    from musicai.fitness import chorale_rules  # noqa: PLC0415

    genome = ProgressionVoicing(Voice("C5w"), key="C major")
    with pytest.raises(ValueError, match="at least one mutation"):
        GeneticAlgorithm(genome, chorale_rules(), mutations=[])


def test_one_note_melody_genomes() -> None:
    from random import Random  # noqa: PLC0415

    genome = ProgressionVoicing(Voice("C5w"), key="C major")
    for draw in (genome.random, genome.harmonic, genome.tonic):
        g = draw(Random(0))
        assert len(g[0]) == 1
        assert len(genome.decode(g).voices) == 4


def test_prior_with_only_holds_still_chooses_chords_at_the_start() -> None:
    from random import Random  # noqa: PLC0415

    prior = NumeralPrior({"^": {"=": 1e9}})
    genome = ProgressionVoicing(Voice("C5q D5q"), key="C major", prior=prior)
    g = genome.random(Random(0))
    assert g[0][0] != "="  # the first melody note cannot hold a chord that does not exist


def test_prior_equality_and_hash() -> None:
    a, b = NumeralPrior({"V": {"I": 1}}), NumeralPrior({"V": {"I": 1.0}})
    assert a == b
    assert a != NumeralPrior({"V": {"I": 1}}, smoothing=2)
    assert (a == "prior") is False
    with pytest.raises(TypeError):
        hash(a)


# ---------------------------------------------------------------- configuration validation


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"population": 0}, "population must be at least 1"),
        ({"tournament": 0}, "tournament must be at least 1"),
        ({"generations": -1}, "generations must be at least 0"),
        ({"mutations": -1}, "mutations must be at least 0"),
        ({"elitism": -1}, "elitism must be at least 0"),
        ({"crossover_rate": 1.5}, "crossover_rate"),
        ({"crossover_rate": -0.1}, "crossover_rate"),
        ({"min_rate": 1.0}, "min_rate"),
        ({"min_rate": -0.1}, "min_rate"),
        ({"tau": -1.0}, "tau"),
        ({"tau": math.inf}, "tau"),
        ({"init": "bogus"}, "init"),
    ],
)
def test_ga_config_rejects_bad_settings(kwargs: dict[str, object], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        GAConfig(**kwargs)  # type: ignore[arg-type]


def test_ga_config_boundaries_are_accepted() -> None:
    GAConfig(population=1, generations=0, tournament=1, crossover_rate=0, mutations=0)
    GAConfig(crossover_rate=1, min_rate=0, tau=0, elitism=500)  # elitism is clipped


def test_ga_with_population_of_one_runs() -> None:
    from musicai.fitness import chorale_rules  # noqa: PLC0415

    genome = ProgressionVoicing(Voice("E5q D5q C5h^"), key="C major")
    result = GeneticAlgorithm(
        genome, chorale_rules(), GAConfig(population=1, generations=2), seed=0
    )
    assert 0 <= result.run().fitness <= 1


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"population": 0}, "population"),
        ({"tournament": 0}, "tournament"),
        ({"max_depth": 0}, "max_depth"),
        ({"crossover_rate": 2.0}, "crossover_rate"),
        ({"init_depth": (3, 2)}, "init_depth"),
        ({"init_depth": (-1, 2)}, "init_depth"),
    ],
)
def test_gp_config_rejects_bad_settings(kwargs: dict[str, object], match: str) -> None:
    from musicai.evo.gp import GPConfig  # noqa: PLC0415

    with pytest.raises(ValueError, match=match):
        GPConfig(**kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("iterations", "batch", "initial"), [(-1, 5, None), (2, 0, None), (2, 5, 0)]
)
def test_map_elites_rejects_bad_budgets(iterations: int, batch: int, initial: int | None) -> None:
    from musicai.evo.qd import MapElites, harmonic_rhythm, motion  # noqa: PLC0415
    from musicai.fitness import chorale_rules  # noqa: PLC0415

    genome = ProgressionVoicing(Voice("E5q D5q C5h^"), key="C major")
    qd = MapElites(genome, chorale_rules(), [harmonic_rhythm(4), motion(4)], seed=0)
    with pytest.raises(ValueError, match="batch"):
        qd.run(iterations=iterations, batch=batch, initial=initial)


def test_map_elites_zero_iterations_keeps_the_first_batch() -> None:
    from musicai.evo.qd import MapElites, harmonic_rhythm, motion  # noqa: PLC0415
    from musicai.fitness import chorale_rules  # noqa: PLC0415

    genome = ProgressionVoicing(Voice("E5q D5q C5h^"), key="C major")
    qd = MapElites(genome, chorale_rules(), [harmonic_rhythm(4), motion(4)], seed=0)
    assert 1 <= len(qd.run(iterations=0, batch=5)) <= 5


@pytest.mark.parametrize("weight", [math.nan, math.inf, -1.0])
def test_rule_weights_must_be_finite_and_non_negative(weight: float) -> None:
    from musicai.fitness import LeapSize, RuleSet  # noqa: PLC0415

    with pytest.raises(ValueError, match="non-negative and finite"):
        RuleSet([(LeapSize(), weight)])


def test_rule_sets_with_no_weight_score_one() -> None:
    from musicai.fitness import LeapSize, RuleSet, VoiceRanges  # noqa: PLC0415

    s = Score([Voice("C4q C6q")])
    assert RuleSet([]).evaluate(s).fitness == 1
    assert RuleSet([(LeapSize(), 0.0), (VoiceRanges(), 0.0)]).evaluate(s).fitness == 1


def test_unequal_voice_lengths_are_scored() -> None:
    from musicai.fitness import chorale_rules  # noqa: PLC0415

    s = Score(Voice("C5q D5q E5q F5q") | Voice("C4h") | Voice("E3q") | Voice("C3w"), key="C major")
    assert 0 <= chorale_rules().evaluate(s).fitness <= 1


def test_melody_without_notes_is_rejected_by_genomes() -> None:
    from musicai.evo import FixedRhythmVoices  # noqa: PLC0415

    for make in (FixedRhythmVoices, ProgressionVoicing):
        with pytest.raises(ValueError, match="no notes"):
            make(Voice(), key="C major")
        with pytest.raises(ValueError, match="no notes"):
            make(Voice("rw"), key="C major")


@pytest.mark.parametrize("number", [0, -1, 372])
def test_chorale_numbers_out_of_range(number: int) -> None:
    pytest.importorskip("music21")
    from musicai.io import load_chorale  # noqa: PLC0415

    with pytest.raises(ValueError, match="1 to 371"):
        load_chorale(number)
