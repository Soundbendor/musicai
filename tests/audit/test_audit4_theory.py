"""Audit 4: edge cases of musicai.theory missed by the first three passes (2026-12).

Tests marked ``xfail`` assert the correct behavior of a confirmed defect. The reason
gives the finding id in ``logs/audit4/theory.md``.
"""

import copy
import math
import pickle
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.theory import (
    Accidental,
    Chord,
    ChordQuality,
    Duration,
    Interval,
    Key,
    KeyMap,
    Meter,
    MeterMap,
    Mode,
    Offset,
    PCInterval,
    PCSet,
    Pitch,
    PitchClass,
    PitchName,
    RomanNumeral,
    Scale,
    ScaleDegree,
    Spelling,
    TimeSignature,
)
from musicai.theory.duration import NotatedValue, NoteType, Tuplet
from musicai.theory.tuning import (
    TWELVE_TET,
    EqualTemperament,
    JustIntonation,
    RegularTemperament,
    ScalaTuning,
    WellTemperament,
)
from tests.strategies import pitch_names

SCL = "! test.scl\nA test scale\n3\n!\n9/8\n5/4\n2/1\n"

VALUES = [
    Pitch("C#4"),
    PitchName("Bb"),
    Interval("-m3"),
    Duration(3, 8),
    Offset(5, 4),
    PitchClass(7),
    PCInterval(5),
    PCSet([0, 4, 7]),
    Key("f# minor"),
    Key("D dorian").scale,
    ScaleDegree(4, 1),
    Chord("C4 E4 G4"),
    RomanNumeral("V7/V"),
    TimeSignature(6, 8),
    Meter("3+2/8"),
    MeterMap("4/4", changes={3: "3/4"}),
    Tuplet(3, 2),
    NotatedValue(NoteType.QUARTER, 1, Tuplet(3, 2)),
    KeyMap("F major", changes={Offset(2): "C major"}),
]

TUNINGS = [
    TWELVE_TET,
    EqualTemperament(19),
    JustIntonation("C4"),
    RegularTemperament.pythagorean(),
    WellTemperament.vallotti(),
    ScalaTuning(SCL),
]

ROOTS = [s + a for s in "CDEFGAB" for a in ("b", "", "#")]
TRIADS = [
    ChordQuality.MAJOR,
    ChordQuality.MINOR,
    ChordQuality.DIMINISHED,
    ChordQuality.AUGMENTED,
]


def _round_trips(chord: Chord, key: Key) -> bool:
    """True when the label of *chord* in *key* is absent or renders the same pitch names."""
    numeral = RomanNumeral.analyze(chord, key)
    return numeral is None or numeral.chord(key).pitch_names == chord.pitch_names


class TestValueTypes:
    @pytest.mark.parametrize("value", VALUES, ids=lambda v: type(v).__name__)
    def test_pickle_round_trip(self, value: object) -> None:
        clone = pickle.loads(pickle.dumps(value))
        assert clone == value
        assert hash(clone) == hash(value)
        assert repr(clone) == repr(value)

    @pytest.mark.parametrize("value", VALUES + TUNINGS, ids=lambda v: type(v).__name__)
    def test_copies_are_the_same_object(self, value: object) -> None:
        assert copy.copy(value) is value
        assert copy.deepcopy(value) is value

    @pytest.mark.parametrize("tuning", TUNINGS, ids=lambda v: type(v).__name__)
    def test_tunings_pickle(self, tuning: object) -> None:
        clone = pickle.loads(pickle.dumps(tuning))
        pitch = Pitch("E5")
        assert clone.frequency(pitch) == tuning.frequency(pitch)  # type: ignore[attr-defined]


class TestRomanNumeral:
    @pytest.mark.parametrize("tonic", ["C", "G", "F", "Eb", "A", "F#", "Bb"])
    def test_triad_labels_round_trip_in_major(self, tonic: str) -> None:
        key = Key(f"{tonic} major")
        for root in ROOTS:
            for quality in TRIADS:
                chord = Chord.from_root(Pitch(f"{root}4"), quality)
                assert _round_trips(chord, key), (root, quality)

    @pytest.mark.parametrize("name", ["D dorian", "E phrygian", "F lydian", "G mixolydian"])
    def test_diatonic_triads_round_trip_in_modes(self, name: str) -> None:
        key = Key(name)
        for degree in range(7):
            a, b, c = (key.pitch_name_of(ScaleDegree((degree + k) % 7 + 1)) for k in (0, 2, 4))
            chord = Chord(f"{a}3 {b}4 {c}5")
            numeral = RomanNumeral.analyze(chord, key)
            assert numeral is not None
            assert numeral.chord(key).pitch_names == chord.pitch_names

    def test_subtonic_and_raised_submediant_in_minor(self) -> None:
        key = Key("c minor")
        assert str(RomanNumeral.analyze(Chord("Bb3 D4 F4"), key)) == "VII"
        assert _round_trips(Chord("A3 C4 Eb4"), key)
        assert str(RomanNumeral.analyze(Chord("B3 D4 F4"), key)) == "viio"

    @pytest.mark.parametrize("text", ["Bb3 Db4 Fb4", "Bb3 Db4 Fb4 Ab4", "Bb3 Db4 Fb4 Abb4"])
    def test_diminished_on_subtonic_round_trips_in_minor(self, text: str) -> None:
        assert _round_trips(Chord(text), Key("c minor"))

    def test_diminished_on_sharp_seven_round_trips_in_minor(self) -> None:
        assert _round_trips(Chord("B#3 D#4 F#4"), Key("c minor"))

    def test_candidates_in_mixolydian_name_real_targets(self) -> None:
        found = [str(c) for c in RomanNumeral.candidates(Chord("E4 G#4 B4"), Key("G mixolydian"))]
        assert "V/ii" in found
        assert "V/iio" not in found

    @pytest.mark.parametrize(
        ("a", "b"),
        [
            ("V2", "V42"),
            ("viiø7", "vii/o7"),
            ("Io", "io"),
            ("I+", "i+"),
            ("Iø7", "iø7"),
            ("V2/V", "V42/V"),
            ("V7/viio", "V7/VIIo"),
            (" V7 ", "V7"),
        ],
    )
    def test_equal_numerals_with_different_spelling(self, a: str, b: str) -> None:
        key = Key("C major")
        first, second = RomanNumeral(a), RomanNumeral(b)
        assert first.chord(key) == second.chord(key)
        assert first == second
        assert hash(first) == hash(second)
        assert len({first, second}) == 1
        assert first.figure == a.strip()
        assert str(second) == b.strip()

    @pytest.mark.parametrize(
        ("a", "b"),
        [("V", "v"), ("V", "V7"), ("V6", "V64"), ("V", "bV"), ("V/V", "V/ii"), ("V", "V/V")],
    )
    def test_different_functions_are_unequal(self, a: str, b: str) -> None:
        assert RomanNumeral(a) != RomanNumeral(b)
        assert RomanNumeral(a) != a

    def test_pickle_keeps_the_text_as_written(self) -> None:
        numeral = pickle.loads(pickle.dumps(RomanNumeral("V2")))
        assert numeral.figure == "V2"
        assert numeral == RomanNumeral("V42")

    def test_augmented_major_seventh_is_labeled(self) -> None:
        chord = Chord("C4 E4 G#4 B4")
        key = Key("C major")
        assert chord.quality is ChordQuality.AUGMENTED_MAJOR_SEVENTH
        assert RomanNumeral.analyze(chord, key) == RomanNumeral("I+M7")
        assert RomanNumeral("I+M7").chord(key, octave=4) == chord
        assert RomanNumeral("I+M").quality is ChordQuality.AUGMENTED_MAJOR_SEVENTH

    @pytest.mark.parametrize("inversion", [0, 1, 2, 3])
    def test_augmented_major_seventh_round_trips_in_every_inversion(self, inversion: int) -> None:
        key = Key("a minor")
        chord = Chord.from_root(Pitch("C4"), ChordQuality.AUGMENTED_MAJOR_SEVENTH, inversion)
        numeral = RomanNumeral.analyze(chord, key)
        assert numeral is not None
        assert numeral.figure == "III+M" + ("7", "65", "43", "42")[inversion]
        assert numeral.chord(key).pitch_names == chord.pitch_names

    def test_augmented_triad_figures_are_unchanged(self) -> None:
        assert RomanNumeral("I+6").quality is ChordQuality.AUGMENTED
        with pytest.raises(ValueError, match="does not fit"):
            RomanNumeral("I+M6")
        with pytest.raises(ValueError, match="unsupported seventh-chord numeral"):
            RomanNumeral("I+7")

    def test_a_quality_sign_wins_over_case(self) -> None:
        assert RomanNumeral("Io").quality is ChordQuality.DIMINISHED
        assert RomanNumeral("i+").quality is ChordQuality.AUGMENTED
        assert RomanNumeral("Io7").quality is ChordQuality.DIMINISHED_SEVENTH
        assert RomanNumeral("Iø7").quality is ChordQuality.HALF_DIMINISHED_SEVENTH
        assert RomanNumeral("VII/o65").quality is ChordQuality.HALF_DIMINISHED_SEVENTH
        assert RomanNumeral("IM7").quality is not RomanNumeral("iM7").quality

    @pytest.mark.parametrize("text", ["", "VIII", "V/", "/V", "V6/4", "Vb", "5", "V77"])
    def test_junk_numerals_raise_value_error(self, text: str) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            RomanNumeral(text)

    @pytest.mark.parametrize(("text", "hint"), [("V6/4", "'64'"), ("I/6", "'6'"), ("V4/3", "'43'")])
    def test_slashed_figures_get_a_hint(self, text: str, hint: str) -> None:
        with pytest.raises(ValueError, match="without a slash") as error:
            RomanNumeral(text)
        assert hint in str(error.value)
        assert repr(text) in str(error.value)


class TestChord:
    def test_microtonal_chord_has_no_quality(self) -> None:
        chord = Chord("C+4 E4 G4")
        assert chord.quality is None
        assert chord.root is None

    def test_microtonal_chord_has_no_pitch_class_set(self) -> None:
        assert Chord("C+4 E4 G4").pitch_class_set is None
        assert Chord("C4 E4 G4").pitch_class_set == PCSet([0, 4, 7])

    def test_contains_takes_pitches_and_names(self) -> None:
        chord = Chord("C4 E4 G4")
        assert Pitch("E4") in chord
        assert Pitch("E5") not in chord
        assert 4 not in chord


class TestPCSet:
    def test_prime_form_is_invariant_under_transposition_and_inversion(self) -> None:
        classes: dict[str, set[tuple[int, ...]]] = {"rahn": set(), "forte": set()}
        for size in range(13):
            for members in combinations(range(12), size):
                pcs = PCSet(members)
                for method in ("rahn", "forte"):
                    prime = pcs.prime_form(method)
                    classes[method].add(prime)
                    assert len(prime) == size
                    assert not prime or prime[0] == 0
                    assert pcs.transpose(5).prime_form(method) == prime
                    assert pcs.invert(3).prime_form(method) == prime
        # 224 set classes under transposition and inversion, the empty set included.
        assert len(classes["rahn"]) == 224
        assert len(classes["forte"]) == 224

    @pytest.mark.parametrize(
        ("rahn", "forte"),
        [
            ((0, 1, 5, 6, 8), (0, 1, 3, 7, 8)),
            ((0, 2, 3, 6, 7, 9), (0, 1, 3, 6, 8, 9)),
            ((0, 1, 4, 5, 7, 9), (0, 1, 3, 5, 8, 9)),
            ((0, 1, 2, 5, 6, 7, 9), (0, 1, 2, 4, 7, 8, 9)),
            ((0, 1, 4, 5, 6, 7, 9), (0, 1, 2, 3, 5, 8, 9)),
            ((0, 1, 3, 4, 5, 7, 8, 10), (0, 1, 2, 4, 5, 7, 9, 10)),
        ],
    )
    def test_the_six_classes_where_rahn_and_forte_differ(
        self, rahn: tuple[int, ...], forte: tuple[int, ...]
    ) -> None:
        pcs = PCSet(rahn)
        assert pcs.prime_form("rahn") == rahn
        assert pcs.prime_form("forte") == forte

    def test_rahn_and_forte_differ_in_exactly_six_classes(self) -> None:
        differing = set()
        for size in range(13):
            for members in combinations(range(12), size):
                pcs = PCSet(members)
                if pcs.prime_form("rahn") != pcs.prime_form("forte"):
                    differing.add(pcs.prime_form("rahn"))
        assert len(differing) == 6

    def test_normal_form_is_a_rotation_of_the_members(self) -> None:
        for size in range(1, 13):
            for members in combinations(range(12), size):
                normal = [pc.value for pc in PCSet(members).normal_form()]
                start = members.index(normal[0])
                assert normal == list(members[start:] + members[:start])

    def test_empty_set(self) -> None:
        empty = PCSet()
        assert empty.prime_form() == ()
        assert empty.normal_form() == ()
        assert empty.interval_vector == (0, 0, 0, 0, 0, 0)
        assert empty.complement().values == tuple(range(12))

    @given(st.sets(st.integers(0, 11)), st.integers(-30, 30))
    def test_integer_transposition_keeps_integer_members(self, members: set[int], n: int) -> None:
        moved = PCSet(members).transpose(n)
        assert moved.values == tuple(sorted((m + n) % 12 for m in members))
        assert moved.interval_vector == PCSet(members).interval_vector

    @pytest.mark.parametrize("n", [1.9, Fraction(1, 2), 12.0])
    @pytest.mark.parametrize("op", ["transpose", "invert", "multiply"])
    def test_non_integer_operands_are_rejected(self, op: str, n: object) -> None:
        with pytest.raises(TypeError):
            getattr(PCSet([0, 4, 7]), op)(n)

    @pytest.mark.parametrize("value", [2.7, "3", True])
    def test_pitch_class_rejects_non_integers(self, value: object) -> None:
        with pytest.raises(TypeError):
            PitchClass(value)  # type: ignore[arg-type]

    def test_unknown_packing_method_is_rejected(self) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            PCSet([0, 4, 7]).prime_form("xyz")  # type: ignore[arg-type]


class TestPitch:
    @given(st.integers(-40, 300), st.sampled_from([Spelling.SHARPS, Spelling.FLATS]))
    def test_quarter_tone_midi_round_trip(self, halves: int, spelling: Spelling) -> None:
        midi = Fraction(halves, 2)
        assert Pitch.from_midi(midi, spelling).semitones == midi

    @given(pitch_names, pitch_names)
    def test_pitch_name_difference_round_trips(self, a: PitchName, b: PitchName) -> None:
        assert b + (a - b) == a

    @pytest.mark.parametrize(("a", "b"), [("C", "C#"), ("Cb", "B#")])
    def test_pitch_name_difference_ascends_in_letter_steps(self, a: str, b: str) -> None:
        # The difference ascends by letter (0 to 6 steps); its semitone size can be negative.
        diff = PitchName(a) - PitchName(b)
        assert 0 <= diff.steps <= 6
        assert PitchName(b) + diff == PitchName(a)

    def test_pitch_name_difference_can_be_a_diminished_unison(self) -> None:
        assert (PitchName("C") - PitchName("C#")).semitones == -1

    def test_accidental_from_alter_rejects_floats(self) -> None:
        with pytest.raises(TypeError, match="alter"):
            Accidental.from_alter(0.5)  # type: ignore[arg-type]

    def test_falsy_speller_is_still_used(self) -> None:
        class Flat:
            def __bool__(self) -> bool:
                return False

            def spell(self, semitones: Fraction) -> Pitch:
                return Spelling.FLATS.spell(semitones)

        assert Pitch.from_midi(61, Flat()) == Pitch("Db4")

    def test_bool_octave_is_rejected(self) -> None:
        with pytest.raises(TypeError):
            Pitch("C", True)

    def test_float_octave_is_rejected(self) -> None:
        with pytest.raises(TypeError):
            Pitch("C", 4.5)  # type: ignore[arg-type]

    def test_text_octave_raises_type_error(self) -> None:
        with pytest.raises(TypeError):
            Pitch("C", "4")  # type: ignore[arg-type]

    def test_from_steps_rejects_float_steps(self) -> None:
        with pytest.raises(TypeError):
            Interval.from_steps(2.9, 4)  # type: ignore[arg-type]

    @pytest.mark.parametrize("text", ["", "M", "3", "M0", "P3", "M5", "X2", "--M3", "m 3"])
    def test_junk_intervals_raise_value_error(self, text: str) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            Interval(text)


class TestDuration:
    @pytest.mark.parametrize("note_type", list(NoteType))
    @pytest.mark.parametrize("dots", [0, 1, 4])
    @pytest.mark.parametrize("tuplet", [None, Tuplet(3, 2), Tuplet(7, 4)])
    def test_parse_reads_back_notated_values(
        self, note_type: NoteType, dots: int, tuplet: Tuplet | None
    ) -> None:
        value = NotatedValue(note_type, dots, tuplet)
        assert Duration.parse(str(value)) == value.duration

    @pytest.mark.parametrize(
        ("duration", "expected"),
        [
            (Duration(5, 12), ["h(3:2)", "e(3:2)"]),
            (Duration(2, 3), ["w(3:2)"]),
            (Duration(7, 12), ["h..(3:2)"]),
            (Duration(3, 5), ["h.(5:4)"]),
            (Duration(1, 1536), ["1024th(3:2)"]),
        ],
    )
    def test_tuplet_spellings(self, duration: Duration, expected: list[str]) -> None:
        spelled = duration.spell()
        assert [str(v) for v in spelled] == expected
        assert sum((v.duration for v in spelled), Duration(0)) == duration

    def test_too_short_to_write(self) -> None:
        with pytest.raises(ValueError, match="too short"):
            Duration(1, 3072).spell()

    @pytest.mark.parametrize("text", ["", "q+", "q.....", "1.5", "1e3", "x", "3//8"])
    def test_junk_durations_raise_value_error(self, text: str) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            Duration.parse(text)

    def test_zero_denominator_raises_value_error(self) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            Duration.parse("3/0")

    def test_negative_max_dots_is_rejected(self) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            Duration(3, 8).spell(max_dots=-1)

    def test_max_dots_above_four_is_rejected_up_front(self) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            Duration(1, 4).spell(max_dots=5)

    @pytest.mark.parametrize("actual", [3.5, Fraction(7, 2), True])
    def test_tuplet_rejects_non_integers(self, actual: object) -> None:
        with pytest.raises(TypeError):
            Tuplet(actual, 2)  # type: ignore[arg-type]

    @pytest.mark.parametrize("dots", [True, 1.0])
    def test_notated_value_rejects_non_integer_dots(self, dots: object) -> None:
        with pytest.raises(TypeError):
            NotatedValue(NoteType.QUARTER, dots)  # type: ignore[arg-type]


class TestMeter:
    def test_additive_signature_repr_round_trips(self) -> None:
        meter = Meter("3+2/8")
        assert eval(repr(meter)) == meter

    @pytest.mark.parametrize("meter", [Meter("5/4", groups=(2, 3)), Meter("C")], ids=repr)
    def test_repr_round_trips(self, meter: Meter) -> None:
        assert eval(repr(meter)) == meter

    def test_meter_map_repr_round_trips(self) -> None:
        meters = MeterMap("4/4", changes={3: Meter("5/4", groups=(2, 3))})
        assert eval(repr(meters)) == meters

    def test_common_time_after_four_four_is_a_meter_change(self) -> None:
        # Decided (A4-T24): the display symbol is part of the meter, so 4/4 to C is a change.
        meters = MeterMap("4/4", changes={3: "C"})
        assert meters != MeterMap("4/4")
        assert len(meters.changes) == 1
        assert meters.meter_at(3).bar_duration == meters.meter_at(2).bar_duration
        assert MeterMap("4/4", changes={3: "4/4"}) == MeterMap("4/4")
        assert MeterMap("C", changes={3: "C"}) == MeterMap("C")

    @pytest.mark.parametrize("bar", [-1, -7])
    def test_negative_bars_raise_everywhere(self, bar: int) -> None:
        meters = MeterMap("4/4", pickup=Duration(1, 4), changes={3: "3/4"})
        for method in (meters.meter_at, meters.bar_start, meters.starting_at):
            with pytest.raises(ValueError, match="non-negative"):
                method(bar)

    @pytest.mark.parametrize("bar", [True, 1.0, "1", None, Fraction(1)])
    def test_bar_numbers_must_be_integers(self, bar: object) -> None:
        meters = MeterMap("4/4", changes={3: "3/4"})
        for method in (meters.meter_at, meters.bar_start, meters.starting_at):
            with pytest.raises((TypeError, ValueError)):
                method(bar)  # type: ignore[arg-type]

    def test_bar_zero_is_the_pickup(self) -> None:
        meters = MeterMap("4/4", pickup=Duration(1, 4), changes={3: "3/4"})
        assert meters.meter_at(0) == Meter("4/4")
        assert meters.bar_start(0) == Offset(0)
        assert meters.starting_at(0) is meters
        plain = MeterMap("3/4")
        assert plain.meter_at(0) == Meter("3/4")
        assert plain.bar_start(0) == plain.bar_start(1) == Offset(0)
        assert plain.starting_at(0) is plain
        assert plain.starting_at(1) == plain

    @pytest.mark.parametrize("bar", [Fraction(5, 2), 2.5])
    def test_change_bars_must_be_integers(self, bar: object) -> None:
        with pytest.raises((TypeError, ValueError)):
            MeterMap("4/4", changes={bar: "3/4"})  # type: ignore[dict-item]

    @pytest.mark.parametrize("args", [(True, 4), (3, True), ((1.5, 2), 4)])
    def test_time_signature_rejects_non_integers(self, args: tuple[object, object]) -> None:
        with pytest.raises((TypeError, ValueError)):
            TimeSignature(*args)  # type: ignore[arg-type]

    def test_changes_from_bar_two_on_only(self) -> None:
        for bar in (1, 0, -3):
            with pytest.raises(ValueError):  # noqa: PT011
                MeterMap("4/4", changes={bar: "3/4"})

    def test_bar_starts_across_a_change_and_pickup(self) -> None:
        meters = MeterMap("4/4", pickup=Duration(1, 4), changes={3: "3/4"})
        starts = [meters.bar_start(bar) for bar in (1, 2, 3, 4)]
        assert starts == [Offset(1, 4), Offset(5, 4), Offset(9, 4), Offset(3)]
        for bar, start in zip((1, 2, 3, 4), starts, strict=True):
            assert meters.locate(start) == (bar, Duration(0))


class TestKey:
    @pytest.mark.parametrize("mode", ["major", "minor"])
    def test_keys_spell_their_own_notes(self, mode: str) -> None:
        for step in "CDEFGAB":
            for accidental in ("bb", "b", "", "#"):
                key = Key(f"{step}{accidental} {mode}")
                for degree in range(1, 8):
                    name = key.pitch_name_of(ScaleDegree(degree))
                    if abs(name.alter) > 2:
                        continue  # A4-T9
                    pitch = Pitch(f"{name}4")
                    assert key.spell(pitch.semitones) == pitch, (key, degree)

    @pytest.mark.parametrize(("name", "degree"), [("Gx major", 7), ("Fbb major", 4)])
    def test_keys_spell_triple_accidentals(self, name: str, degree: int) -> None:
        key = Key(name)
        pitch = Pitch(f"{key.pitch_name_of(ScaleDegree(degree))}4")
        assert key.spell(pitch.semitones).pitch_name == pitch.pitch_name

    @pytest.mark.parametrize("number", [2.5, True])
    def test_scale_degree_rejects_non_integers(self, number: object) -> None:
        with pytest.raises(TypeError):
            ScaleDegree(number)  # type: ignore[arg-type]

    def test_adding_zero_steps_is_the_identity(self) -> None:
        assert ScaleDegree(4, 1) + 0 == ScaleDegree(4, 1)
        assert ScaleDegree(7, Fraction(-1, 2)) + 0 == ScaleDegree(7, Fraction(-1, 2))

    def test_a_real_move_drops_the_alteration(self) -> None:
        assert ScaleDegree(4, 1) + 1 == ScaleDegree(5)
        assert ScaleDegree(4, 1) + 7 == ScaleDegree(4)
        assert ScaleDegree(4, 1) + -1 == ScaleDegree(3)

    def test_scale_subtracts_an_interval(self) -> None:
        scale = Key("D major").scale
        assert (scale - Interval("M2")) + Interval("M2") == scale

    def test_conflicting_mode_is_rejected(self) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            Key("C minor", Mode.MAJOR)

    def test_key_map_names_arguments_that_are_not_offsets(self) -> None:
        with pytest.raises(TypeError, match="changes offset must be an Offset"):
            KeyMap("F major", changes={2: "C major"})  # type: ignore[dict-item]
        keys = KeyMap("F major", changes={Offset(2): "C major"})
        with pytest.raises(TypeError, match="offset must be an Offset"):
            keys.key_at(2)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="start must be an Offset"):
            keys.shifted(Duration(-8))  # type: ignore[arg-type]

    def test_key_spells_its_own_notes_first(self) -> None:
        assert Key("c minor").spell(Fraction(70)).name == "Bb4"
        assert Key("c minor").spell(Fraction(71)).name == "B4"

    def test_key_map_shift_and_repr(self) -> None:
        keys = KeyMap("F major", changes={Offset(2): "C major"})
        assert eval(repr(keys)) == keys
        shifted = keys.shifted(Offset(-4))
        assert shifted.key_at(Offset(5)) == Key("F major")
        assert shifted.key_at(Offset(6)) == Key("C major")
        assert KeyMap("F major", changes={Offset(2): "F major"}) == KeyMap("F major")

    def test_scale_constructors_agree_with_keys(self) -> None:
        assert Scale.harmonic_minor("A").tonic == PitchName("A")
        assert Key("a minor").scale.tonic == PitchName("A")


class TestTuning:
    def test_well_temperament_rejects_quarter_tones(self) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            WellTemperament.vallotti().frequency(Pitch("C+4"))

    def test_pythagorean_ratios_are_exact(self) -> None:
        assert RegularTemperament.pythagorean().ratio(Pitch("E5")) == Fraction(3, 2)

    def test_just_intonation_equality_ignores_ratio_order(self) -> None:
        third, fifth = Interval("M3"), Interval("P5")
        a = JustIntonation("C4", ratios={third: Fraction(81, 64), fifth: Fraction(3, 2)})
        b = JustIntonation("C4", ratios={fifth: Fraction(3, 2), third: Fraction(81, 64)})
        assert a == b
        assert hash(a) == hash(b)
        assert a != JustIntonation("C4")

    def test_just_intonation_rejects_keys_that_are_not_intervals(self) -> None:
        with pytest.raises(TypeError, match="ratios"):
            JustIntonation("C4", ratios={"E": Fraction(5, 4)})  # type: ignore[dict-item]

    def test_temperaments_that_behave_differently_are_not_equal(self) -> None:
        exact = RegularTemperament.pythagorean()
        approx = RegularTemperament(fifth_cents=1200 * math.log2(1.5))
        assert exact != approx
        assert exact == RegularTemperament.pythagorean()
        assert hash(exact) == hash(RegularTemperament.pythagorean())
        assert exact.ratio(Pitch("E5")) == Fraction(3, 2)
        with pytest.raises(ValueError):  # noqa: PT011
            approx.ratio(Pitch("E5"))

    def test_scala_tunings_from_the_same_text_are_equal(self) -> None:
        assert ScalaTuning(SCL) == ScalaTuning(SCL)

    def test_repr_shows_the_reference(self) -> None:
        assert "415" in repr(EqualTemperament(12, reference_frequency=415))

    @pytest.mark.parametrize("frequency", [0, -440, math.nan])
    def test_reference_frequency_must_be_positive(self, frequency: float) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            EqualTemperament(12, reference_frequency=frequency)

    @pytest.mark.parametrize("divisions", [2.5, True])
    def test_divisions_must_be_an_integer(self, divisions: object) -> None:
        with pytest.raises(TypeError):
            EqualTemperament(divisions)  # type: ignore[arg-type]

    def test_missing_scala_file_is_reported_as_missing(self) -> None:
        with pytest.raises((FileNotFoundError, ValueError), match="nonexistent"):
            ScalaTuning("nonexistent.scl")

    def test_scala_path_given_as_text_is_read(self, tmp_path: Path) -> None:
        path = tmp_path / "scale.scl"
        path.write_text(SCL)
        assert ScalaTuning(str(path)) == ScalaTuning(SCL) == ScalaTuning(path)
        assert hash(ScalaTuning(str(path))) == hash(ScalaTuning(SCL))

    @pytest.mark.parametrize("text", ["３/４", "٣/٤"])
    def test_only_ascii_digits_parse(self, text: str) -> None:
        with pytest.raises(ValueError):  # noqa: PT011
            Duration.parse(text)
        with pytest.raises(ValueError):  # noqa: PT011
            TimeSignature.parse(text)

    @pytest.mark.parametrize("bad", [float("inf"), float("nan"), 0, -1, "700"])
    def test_fifth_sizes_must_be_positive_and_finite(self, bad: object) -> None:
        with pytest.raises((TypeError, ValueError), match="fifth_cents"):
            RegularTemperament(fifth_cents=bad)  # type: ignore[arg-type]


class TestAugmentedSixths:
    """A4-A24: ``It6``, ``Fr43`` and ``Ger65``, and no diminished secondary targets."""

    CASES = (("It6", "Ab3 C4 F#4"), ("Fr43", "Ab3 C4 D4 F#4"), ("Ger65", "Ab3 C4 Eb4 F#4"))

    @pytest.mark.parametrize(("figure", "text"), CASES)
    @pytest.mark.parametrize("key", ["C major", "c minor"])
    def test_both_ways_in_major_and_minor(self, figure: str, text: str, key: str) -> None:
        numeral = RomanNumeral(figure)
        assert numeral.chord(Key(key)) == Chord(text)
        for secondary in (False, True):
            found = RomanNumeral.analyze(Chord(text), Key(key), secondary=secondary)
            assert found == numeral
            assert str(found) == figure
        assert RomanNumeral.candidates(Chord(text), Key(key)) == []

    def test_any_voicing_over_the_lowered_sixth(self) -> None:
        chord = Chord("Ab2 F#3 C4 Eb4 C5")
        assert str(RomanNumeral.analyze(chord, Key("C major"))) == "Ger65"

    def test_other_bass_has_no_name(self) -> None:
        assert RomanNumeral.analyze(Chord("F#3 Ab3 C4"), Key("C major"), secondary=True) is None
        assert RomanNumeral.candidates(Chord("F#3 Ab3 C4"), Key("C major")) == []

    def test_fields(self) -> None:
        ger, fr, it = RomanNumeral("Ger65"), RomanNumeral("Fr43"), RomanNumeral("It6")
        assert (ger.augmented_sixth, fr.augmented_sixth, it.augmented_sixth) == ("Ger", "Fr", "It")
        assert ger.quality is None
        assert (str(ger.degree), ger.inversion) == ("#4", 1)
        assert (str(fr.degree), fr.inversion) == ("2", 2)
        assert ger.root(Key("C major")) == PitchName("F#")
        assert fr.root(Key("C major")) == PitchName("D")
        assert RomanNumeral("V7").augmented_sixth is None
        assert len({ger, fr, it, RomanNumeral("Ger65")}) == 3
        assert it != RomanNumeral("#ivo6")
        assert pickle.loads(pickle.dumps(ger)) == ger

    def test_secondary(self) -> None:
        key = Key("F major")
        chord = Chord("Ab3 C4 Eb4 F#4")  # the German sixth of C, the dominant of F
        assert RomanNumeral.analyze(chord, key) is None
        found = RomanNumeral.analyze(chord, key, secondary=True)
        assert str(found) == "Ger65/V"
        assert RomanNumeral.candidates(chord, key) == [RomanNumeral("Ger65/V")]
        assert RomanNumeral("Ger65/V").chord(key) == chord
        assert RomanNumeral("Ger65/V").local_key(key) == Key("C major")

    @pytest.mark.parametrize("text", ["It", "It64", "Fr6", "Ger6", "Ger7", "V/Ger65", "ger65"])
    def test_rejected_spellings(self, text: str) -> None:
        with pytest.raises(ValueError, match=r"Roman numeral|augmented sixth"):
            RomanNumeral(text)

    def test_key_builds_one(self) -> None:
        assert Key("a minor").chord("It6") == Chord("F3 A3 D#4")

    def test_no_diminished_targets(self) -> None:
        minor = [str(c) for c in RomanNumeral.candidates(Chord("E3 G#3 B3"), Key("e minor"))]
        assert minor == ["V/iv", "IV/V"]
        major = RomanNumeral.candidates(Chord("F#3 A#3 C#4 E4"), Key("C major"))
        assert all("/viio" not in str(c) for c in major)
        for key in ("C major", "c minor", "D dorian", "G mixolydian", "E phrygian"):
            for root in ("C", "D", "E", "F#", "G#", "A", "B", "Bb", "Eb"):
                chord = Chord.from_root(Pitch(root + "3"), ChordQuality.DOMINANT_SEVENTH)
                for c in RomanNumeral.candidates(chord, Key(key)):
                    assert c.secondary is not None
                    assert c.secondary.quality in {ChordQuality.MAJOR, ChordQuality.MINOR}
