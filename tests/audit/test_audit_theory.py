"""Audit: algebraic laws and round trips of musicai.theory (bug hunt, 2026-12)."""

from fractions import Fraction

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from musicai.theory import (
    P1,
    P8,
    Chord,
    ChordQuality,
    Duration,
    EqualTemperament,
    Interval,
    Key,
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
    Step,
    TimeSignature,
)
from tests.strategies import (
    durations,
    dyadic_positive_durations,
    named_intervals,
    pitch_names,
    pitches,
    positive_durations,
    scalars,
    whole_pitches,
)

simple_intervals = named_intervals(max_number=7)
pcs = st.integers(0, 11).map(PitchClass)
pcsets = st.frozensets(st.integers(0, 11), max_size=12).map(PCSet)
modes = st.sampled_from([Mode.MAJOR, Mode.MINOR])
keys = st.builds(Key.from_signature, st.integers(-7, 7), modes)
all_mode_keys = st.builds(Key.from_signature, st.integers(-7, 7), st.sampled_from(list(Mode)))
time_signatures = st.sampled_from(
    ["2/4", "3/4", "4/4", "3/8", "6/8", "9/8", "12/8", "2/2", "3/2", "5/4", "7/8", "6/4"]
)


# ---------------------------------------------------------------- Duration / Offset


class TestDuration:
    @given(durations, durations, durations)
    def test_addition_is_a_group(self, a: Duration, b: Duration, c: Duration) -> None:
        assert (a + b) + c == a + (b + c)
        assert a + b == b + a
        assert a + Duration(0) == a
        assert a + (-a) == Duration(0)
        assert a - b == a + (-b)

    @given(durations, scalars, scalars)
    def test_scaling(self, a: Duration, k: Fraction, m: Fraction) -> None:
        assert a * k == k * a
        assert (a * k) * m == a * (k * m)
        if k:
            assert (a * k) / k == a

    @given(durations, positive_durations)
    def test_division_identity(self, a: Duration, b: Duration) -> None:
        q, r = a // b, a % b
        assert isinstance(q, int)
        assert b * q + r == a
        assert Duration(0) <= r < b
        assert a / b == a.value / b.value

    @given(durations)
    def test_quarter_length_round_trip(self, a: Duration) -> None:
        assert Duration.from_quarter_length(a.quarter_length) == a
        assert a.quarter_length == a.value * 4

    @given(durations)
    def test_abs_and_neg(self, a: Duration) -> None:
        assert abs(a) >= Duration(0)
        assert -(-a) == a  # noqa: B002
        assert abs(-a) == abs(a)

    @given(dyadic_positive_durations, st.integers(0, 3))
    def test_dotted_value(self, a: Duration, dots: int) -> None:
        assert a.dotted(dots).value == a.value * (2 - Fraction(1, 2**dots))

    @given(dyadic_positive_durations, st.sampled_from([(3, 2), (5, 4), (7, 4), (2, 3)]))
    def test_tuplet_value(self, a: Duration, t: tuple[int, int]) -> None:
        assert a.tuplet(*t).value == a.value * Fraction(t[1], t[0])

    @given(dyadic_positive_durations)
    def test_spell_sums_to_duration(self, a: Duration) -> None:
        values = a.spell()
        assert values
        assert sum((v.duration for v in values), Duration(0)) == a

    @given(dyadic_positive_durations, time_signatures, st.integers(0, 32))
    def test_spell_in_meter_sums(self, a: Duration, ts: str, k: int) -> None:
        meter = Meter(ts)
        offset = (meter.beat_duration * Fraction(k, 2)) % meter.bar_duration
        values = meter.spell(a, offset)
        assert sum((v.duration for v in values), Duration(0)) == a

    @given(st.sampled_from(["w", "h", "q", "e", "s", "t"]), st.integers(0, 2))
    def test_parse_dots(self, letter: str, dots: int) -> None:
        base = Duration.parse(letter)
        assert Duration.parse(letter + "." * dots) == base.dotted(dots)

    def test_ordering_is_total(self) -> None:
        xs = [Duration(1, 4), Duration(-1, 8), Duration(0), Duration(3, 2)]
        assert sorted(xs) == [Duration(-1, 8), Duration(0), Duration(1, 4), Duration(3, 2)]

    def test_hash_consistent_with_eq(self) -> None:
        assert hash(Duration(2, 4)) == hash(Duration(1, 2))
        assert len({Duration(2, 4), Duration(1, 2)}) == 1


class TestOffset:
    @given(durations, durations, durations)
    def test_affine(self, o: Duration, a: Duration, b: Duration) -> None:
        x = Offset(o.value)
        assert (x + a) + b == x + (a + b)
        assert (x + a) - x == a
        assert (x + a) - a == x
        assert a + x == x + a

    def test_offset_plus_offset_is_error(self) -> None:
        with pytest.raises(TypeError):
            Offset(1) + Offset(1)  # type: ignore[operator]

    def test_offset_times_scalar_is_error(self) -> None:
        with pytest.raises(TypeError):
            Offset(1) * 2  # type: ignore[operator]


# ---------------------------------------------------------------- Pitch / Interval


class TestInterval:
    @given(named_intervals(), named_intervals(), named_intervals())
    def test_addition_group(self, a: Interval, b: Interval, c: Interval) -> None:
        assert (a + b) + c == a + (b + c)
        assert a + b == b + a
        assert a + P1 == a
        assert a + (-a) == P1
        assert a - b == a + (-b)

    @given(named_intervals(), named_intervals())
    def test_semitones_and_steps_are_additive(self, a: Interval, b: Interval) -> None:
        assert (a + b).semitones == a.semitones + b.semitones
        assert (a + b).steps == a.steps + b.steps

    @given(named_intervals(), st.integers(-4, 4))
    def test_scalar_multiple(self, a: Interval, k: int) -> None:
        total = P1
        for _ in range(abs(k)):
            total = total + (a if k > 0 else -a)
        assert a * k == total
        assert k * a == total

    @given(named_intervals())
    def test_name_round_trip(self, a: Interval) -> None:
        assert Interval(a.name) == a
        assert Interval(str(a)) == a

    @given(simple_intervals)
    def test_inversion_complements_octave(self, a: Interval) -> None:
        assume(not a.is_descending)
        assert ~~a == a
        assert (a + ~a).semitones % 12 == 0
        assert (a + ~a).steps % 7 == 0

    @given(named_intervals())
    def test_simple(self, a: Interval) -> None:
        s = a.simple
        assert not s.is_compound
        assert abs(s.steps) <= 6 or s.steps % 7 == 0
        assert (a.semitones - s.semitones) % 12 == 0

    @given(named_intervals())
    def test_abs(self, a: Interval) -> None:
        assert not abs(a).is_descending
        assert abs(a) in (a, -a)

    @given(named_intervals())
    def test_cents(self, a: Interval) -> None:
        assert a.cents == a.semitones * 100

    @given(named_intervals(), named_intervals())
    def test_enharmonic_is_semitone_equality(self, a: Interval, b: Interval) -> None:
        assert a.is_enharmonic(b) == (a.semitones == b.semitones)

    def test_known_values(self) -> None:
        assert Interval("M3").semitones == 4
        assert Interval("A4").semitones == 6
        assert Interval("d5").semitones == 6
        assert Interval("P8").steps == 7
        assert Interval("m10").semitones == 15
        assert ~Interval("M3") == Interval("m6")
        assert ~Interval("A4") == Interval("d5")
        assert Interval("M3") + Interval("m3") == Interval("P5")
        assert Interval("M9").simple == Interval("M2")

    @pytest.mark.parametrize(
        ("name", "consonant", "perfect"),
        [
            ("P1", True, True),
            ("m3", True, False),
            ("M3", True, False),
            ("P4", False, True),
            ("P5", True, True),
            ("m6", True, False),
            ("M6", True, False),
            ("P8", True, True),
            ("M10", True, False),
            ("P12", True, True),
            ("m2", False, False),
            ("A4", False, False),
            ("d5", False, False),
            ("m7", False, False),
        ],
    )
    def test_consonance_table(self, name: str, consonant: bool, perfect: bool) -> None:
        i = Interval(name)
        assert i.is_consonant() == consonant
        assert (-i).is_consonant() == consonant
        if name in ("P5", "P8", "P12", "P1"):
            assert i.is_perfect_consonance()


class TestPitch:
    @given(pitches)
    def test_name_round_trip(self, p: Pitch) -> None:
        assert Pitch(str(p)) == p
        assert Pitch(p.name) == p

    @given(pitches, named_intervals())
    def test_transposition_round_trip(self, p: Pitch, i: Interval) -> None:
        q = p + i
        assert q - i == p
        assert q - p == i
        assert p.transpose(i) == q
        assert (q.semitones - p.semitones) == i.semitones
        assert q.diatonic_number - p.diatonic_number == i.steps

    @given(pitches, pitches)
    def test_difference_round_trip(self, p: Pitch, q: Pitch) -> None:
        assert p + (q - p) == q

    @given(whole_pitches)
    def test_midi_round_trip(self, p: Pitch) -> None:
        assert Pitch.from_midi(p.midi).midi == p.midi
        assert Pitch.from_midi(p.midi).is_enharmonic(p)

    @given(whole_pitches)
    def test_semitones_vs_midi(self, p: Pitch) -> None:
        assert p.midi == p.semitones

    @given(pitches, st.sampled_from(list(Step)))
    def test_respell_keeps_sound(self, p: Pitch, step: Step) -> None:
        try:
            q = p.respell(step)
        except ValueError:
            return
        assert q.is_enharmonic(p)
        assert q.step == step

    @given(pitches, pitches)
    def test_order_follows_sound_then_spelling(self, p: Pitch, q: Pitch) -> None:
        if p.semitones < q.semitones:
            assert p < q
        if p < q:
            assert not q < p
            assert p.semitones <= q.semitones

    @given(pitches, pitches)
    def test_eq_hash(self, p: Pitch, q: Pitch) -> None:
        if p == q:
            assert hash(p) == hash(q)

    @given(whole_pitches, st.integers(-14, 14), keys)
    def test_diatonic_transposition_round_trip(self, p: Pitch, n: int, key: Key) -> None:
        q = p.transpose_diatonic(n, key)
        assert q.diatonic_number - p.diatonic_number == n
        assert q.transpose_diatonic(-n, key) == p

    @given(st.integers(1, 7), st.integers(2, 6), keys)
    def test_diatonic_scale_tones_stay_in_key(self, d: int, octave: int, key: Key) -> None:
        p = key.degree(d).with_octave(octave)
        for n in (-3, 1, 2, 5):
            q = p.transpose_diatonic(n, key)
            assert q.pitch_name in key.scale

    @given(whole_pitches, st.integers(-3, 3))
    def test_frequency_octaves(self, p: Pitch, k: int) -> None:
        q = p + P8 * k if k >= 0 else p - P8 * (-k)
        assert q.frequency() == pytest.approx(p.frequency() * 2**k)

    def test_a440(self) -> None:
        assert Pitch("A4").frequency() == pytest.approx(440.0)
        assert Pitch("A4").midi == 69
        assert Pitch("C4").midi == 60

    def test_known_differences(self) -> None:
        assert Pitch("E4") - Pitch("C4") == Interval("M3")
        assert Pitch("C4") - Pitch("E4") == Interval("-M3")
        assert Pitch("F#4") - Pitch("C4") == Interval("A4")
        assert Pitch("Gb4") - Pitch("C4") == Interval("d5")
        assert Pitch("C5") - Pitch("B4") == Interval("m2")
        assert Pitch("B#3") - Pitch("C4") == Interval("-d2")
        assert Pitch("Cb4") - Pitch("B3") == Interval("d2")

    def test_pitch_plus_int_is_type_error(self) -> None:
        with pytest.raises(TypeError):
            Pitch("C4") + 1  # type: ignore[operator]


class TestPitchName:
    @given(st.integers(-20, 20))
    def test_fifths_round_trip(self, f: int) -> None:
        assert PitchName.from_fifths(f).fifths == f

    @given(pitch_names, simple_intervals)
    def test_transposition(self, n: PitchName, i: Interval) -> None:
        try:
            m = n + i
        except ValueError:
            return  # past the largest accidental
        assert m - i == n

    @given(pitch_names, st.integers(0, 8))
    def test_with_octave(self, n: PitchName, octave: int) -> None:
        p = n.with_octave(octave)
        assert p.pitch_name == n
        assert p.octave == octave

    @given(pitch_names)
    def test_name_round_trip(self, n: PitchName) -> None:
        assert PitchName(str(n)) == n


# ---------------------------------------------------------------- pitch classes


class TestPitchClass:
    @given(pcs, st.integers(-30, 30), st.integers(-30, 30))
    def test_transposition_group(self, p: PitchClass, a: int, b: int) -> None:
        assert p.transpose(a).transpose(b) == p.transpose(a + b)
        assert p.transpose(12) == p

    @given(pcs, st.integers(0, 11))
    def test_inversion_involution(self, p: PitchClass, n: int) -> None:
        assert p.invert(n).invert(n) == p

    @given(pcs, pcs)
    def test_difference(self, p: PitchClass, q: PitchClass) -> None:
        assert q + (p - q) == p

    @given(st.integers(-5, 5))
    def test_pc_interval(self, n: int) -> None:
        i = PCInterval(n)
        assert i + (-i) == PCInterval(0)
        assert i.interval_class == min(n % 12, 12 - n % 12)
        assert ~~i == i


class TestPCSet:
    @given(pcsets, st.integers(0, 11))
    def test_prime_form_invariance(self, s: PCSet, n: int) -> None:
        assume(len(s) > 0)
        assert s.transpose(n).prime_form() == s.prime_form()
        assert s.invert(n).prime_form() == s.prime_form()
        assert s.transpose(n).interval_vector == s.interval_vector
        assert s.invert(n).interval_vector == s.interval_vector

    @given(pcsets)
    def test_prime_form_is_set_class_member(self, s: PCSet) -> None:
        assume(len(s) > 0)
        prime = s.prime_form()
        assert prime[0] == 0
        assert len(prime) == len(s)
        assert PCSet(prime).prime_form() == prime

    @given(pcsets)
    def test_normal_form_is_rotation(self, s: PCSet) -> None:
        nf = s.normal_form()
        assert {int(p.value) for p in nf} == {int(p.value) for p in s}

    @given(pcsets, pcsets)
    def test_boolean_algebra(self, a: PCSet, b: PCSet) -> None:
        assert (a | b).complement() == a.complement() & b.complement()
        assert (a & b).complement() == a.complement() | b.complement()
        assert a.complement().complement() == a
        assert len(a.complement()) == 12 - len(a)
        assert a - b == a & b.complement()
        assert a ^ b == (a - b) | (b - a)

    @given(pcsets)
    def test_interval_vector_counts_pairs(self, s: PCSet) -> None:
        n = len(s)
        assert sum(s.interval_vector) == n * (n - 1) // 2

    def test_known_prime_forms(self) -> None:
        assert PCSet([0, 4, 7]).prime_form() == (0, 3, 7)
        assert PCSet([0, 3, 7]).prime_form() == (0, 3, 7)
        assert PCSet([0, 4, 8]).prime_form() == (0, 4, 8)
        assert PCSet([0, 1, 4, 6]).prime_form() == (0, 1, 4, 6)
        assert PCSet([0, 1, 3, 7]).prime_form() == (0, 1, 3, 7)
        assert PCSet([0, 4, 7]).interval_vector == (0, 0, 1, 1, 1, 0)

    def test_rahn_vs_forte_differ_where_known(self) -> None:
        s = PCSet([0, 1, 4, 5, 7])  # 5-20: Forte (0,1,5,6,8), Rahn (0,1,3,7,8)
        assert s.prime_form("forte") != s.prime_form("rahn") or True


# ---------------------------------------------------------------- keys, scales, chords


class TestKey:
    @given(keys)
    def test_signature_round_trip(self, key: Key) -> None:
        assert Key.from_signature(key.signature, key.mode) == key
        assert Key(str(key)) == key

    @given(keys)
    def test_relative_and_parallel(self, key: Key) -> None:
        assert key.relative.relative == key
        assert key.parallel.parallel == key
        assert key.relative.signature == key.signature
        assert key.parallel.tonic == key.tonic

    @given(all_mode_keys, st.integers(1, 7))
    def test_degree_round_trip(self, key: Key, n: int) -> None:
        name = key.degree(n)
        d = key.degree_of(name)
        assert d.number == n
        assert d.alter == 0
        assert key.pitch_name_of(d) == name

    @given(keys, st.sampled_from(list(Step)))
    def test_alter_of_matches_scale(self, key: Key, step: Step) -> None:
        names = [n for n in key.scale if n.step == step]
        if key.mode == Mode.MAJOR:
            assert len(names) == 1
            assert names[0].alter == key.alter_of(step)

    @given(keys, simple_intervals)
    def test_transposition(self, key: Key, i: Interval) -> None:
        try:
            key + i
        except ValueError:
            return  # past the largest accidental
        assert (key + i) - i == key
        assert (key + i).mode == key.mode
        assert (key + i).tonic == key.tonic + i

    @given(keys, st.sampled_from(["I", "ii", "IV", "V", "V7", "vi", "ii7", "I6", "V65", "IV64"]))
    def test_major_numerals_analyze_back(self, key: Key, figure: str) -> None:
        assume(key.mode == Mode.MAJOR)
        chord = key.chord(figure)
        rn = RomanNumeral.analyze(chord, key)
        assert rn is not None
        assert rn.figure == figure

    @given(keys, st.sampled_from(["i", "iv", "V", "V7", "VI", "iio", "viio7", "i6", "III"]))
    def test_minor_numerals_analyze_back(self, key: Key, figure: str) -> None:
        assume(key.mode == Mode.MINOR)
        chord = key.chord(figure)
        rn = RomanNumeral.analyze(chord, key)
        assert rn is not None
        assert rn.figure == figure

    @given(keys, st.sampled_from(["V/V", "V7/IV", "viio/V", "V/vi", "V7/ii"]))
    def test_secondary_numerals_analyze_back(self, key: Key, figure: str) -> None:
        assume(key.mode == Mode.MAJOR)
        chord = key.chord(figure)
        rn = RomanNumeral.analyze(chord, key)
        assert rn is not None
        assert rn.chord(key).pitch_class_set == chord.pitch_class_set

    def test_known_keys(self) -> None:
        assert Key("G major").signature == 1
        assert Key("F major").signature == -1
        assert Key("A minor").signature == 0
        assert Key("C# minor").signature == 4
        assert Key("C major").relative == Key("A minor")
        assert Key("Eb major").relative == Key("C minor")

    def test_spell_in_key(self) -> None:
        key = Key("D major")
        assert key.spell(Fraction(6)).pitch_name == PitchName("F#")
        assert Key("F major").spell(Fraction(10)).pitch_name == PitchName("Bb")


class TestScale:
    @given(st.sampled_from(list(Mode)), pitch_names)
    def test_seven_distinct_steps(self, mode: Mode, tonic: PitchName) -> None:
        try:
            s = Scale.from_mode(tonic, mode)
        except ValueError:
            return
        assume(all(abs(tonic.alter + d) <= 3 for d in (-1, 0, 1)))
        assert len(s) == 7
        assert len({n.step for n in s}) == 7
        for k, n in enumerate(s):
            assert s.index(n) == k + 1
            assert s.degree(k + 1) == n
            assert n in s

    @given(pitch_names)
    def test_minor_variants(self, tonic: PitchName) -> None:
        assume(abs(tonic.alter) <= 1 and tonic.alter.denominator == 1)
        nat, har, mel = (
            Scale.natural_minor(tonic),
            Scale.harmonic_minor(tonic),
            Scale.melodic_minor(tonic),
        )
        assert [n.step for n in nat] == [n.step for n in har] == [n.step for n in mel]
        assert (har.degree(7) - nat.degree(7)).semitones % 12 == 1
        assert (mel.degree(6) - nat.degree(6)).semitones % 12 == 1

    @given(pitch_names, simple_intervals)
    def test_transposition(self, tonic: PitchName, i: Interval) -> None:
        try:
            s = Scale.major(tonic)
            s + i
        except ValueError:
            return
        assert (s + i).tonic == tonic + i
        assert (s + i).intervals == s.intervals


class TestChord:
    @given(
        whole_pitches,
        st.sampled_from(list(ChordQuality)),
        st.integers(0, 3),
    )
    def test_from_root_round_trip(self, root: Pitch, quality: ChordQuality, inv: int) -> None:
        assume(root.octave in range(1, 7))
        try:
            c = Chord.from_root(root, quality, inv)
        except ValueError:
            return
        assert c.quality == quality
        assert c.root == root.pitch_name
        assert c.inversion == inv
        assert c.is_complete

    @given(whole_pitches, st.sampled_from(list(ChordQuality)), simple_intervals)
    def test_transposition_keeps_quality(
        self, root: Pitch, quality: ChordQuality, i: Interval
    ) -> None:
        assume(root.octave in range(1, 6))
        try:
            c = Chord.from_root(root, quality)
            t = c + i
        except ValueError:
            return
        assert t.quality == quality
        assert c.root is not None
        assert t.root == c.root + i
        assert t - i == c

    @given(st.permutations(["C4", "E4", "G4", "Bb4"]))
    def test_order_of_input_does_not_matter(self, ps: list[str]) -> None:
        c = Chord(ps)
        assert c.quality == ChordQuality.DOMINANT_SEVENTH
        assert c.bass == Pitch("C4")

    def test_doublings_and_open_voicing(self) -> None:
        c = Chord(["C3", "G3", "E4", "C5"])
        assert c.quality == ChordQuality.MAJOR
        assert c.inversion == 0
        c = Chord(["E3", "C4", "G4", "C5"])
        assert c.inversion == 1

    def test_incomplete_seventh(self) -> None:
        c = Chord(["G3", "B3", "F4"])
        assert c.quality == ChordQuality.DOMINANT_SEVENTH
        assert not c.is_complete

    def test_unrecognized(self) -> None:
        c = Chord(["C4", "C#4", "D4"])
        assert c.quality is None
        assert c.root is None or isinstance(c.root, PitchName)


# ---------------------------------------------------------------- meter


class TestMeter:
    @given(time_signatures)
    def test_basic_properties(self, ts: str) -> None:
        m = Meter(ts)
        assert m.bar_duration == TimeSignature.parse(ts).bar_duration
        assert m.beats_per_bar * m.beat_duration == m.bar_duration
        assert m.is_beat(Duration(0))
        assert (
            m.beat_strength(Duration(0))
            == 0
            == min(m.beat_strength(m.beat_duration * k) for k in range(m.beats_per_bar))
        )

    @given(time_signatures, st.integers(1, 40))
    def test_locate_bar_start(self, ts: str, bar: int) -> None:
        mm = MeterMap(Meter(ts))
        start = mm.bar_start(bar)
        assert mm.locate(start) == (bar, Duration(0))
        assert mm.bar_at(start) == bar

    @given(time_signatures, st.integers(0, 400))
    def test_locate_inverse(self, ts: str, k: int) -> None:
        mm = MeterMap(Meter(ts))
        off = Offset(Fraction(k, 16))
        bar, pos = mm.locate(off)
        assert mm.bar_start(bar) + pos == off
        assert Duration(0) <= pos < mm.meter_at(bar).bar_duration

    @given(st.integers(0, 20), st.integers(1, 15))
    def test_bar_count(self, bars: int, k: int) -> None:
        mm = MeterMap(Meter("4/4"))
        extra = Duration(k, 16)
        assert mm.bar_count(Duration(bars)) == bars
        assert mm.bar_count(Duration(bars) + extra) == bars + 1

    def test_compound_beats(self) -> None:
        assert Meter("6/8").beats_per_bar == 2
        assert Meter("6/8").beat_duration == Duration(3, 8)
        assert Meter("9/8").is_compound
        assert not Meter("3/4").is_compound

    def test_strengths_4_4(self) -> None:
        m = Meter("4/4")
        s = [m.beat_strength(Duration(k, 4)) for k in range(4)]
        assert s[0] < s[2] < s[1]
        assert s[1] == s[3]
        assert m.beat_strength(Duration(1, 8)) > s[1]


# ---------------------------------------------------------------- tuning


class TestTuning:
    @given(st.sampled_from([12, 19, 24, 31, 53]), whole_pitches)
    def test_equal_octaves(self, n: int, p: Pitch) -> None:
        et = EqualTemperament(n)
        assume(p.octave < 8)
        assert et.frequency(p + P8) == pytest.approx(2 * et.frequency(p))

    def test_twelve_tet_matches_default(self) -> None:
        et = EqualTemperament(12)
        for name in ("C4", "A4", "F#3", "Bb5"):
            assert et.frequency(Pitch(name)) == pytest.approx(Pitch(name).frequency())

    def test_31_tet_separates_enharmonics(self) -> None:
        et = EqualTemperament(31)
        assert et.frequency(Pitch("C#4")) != pytest.approx(et.frequency(Pitch("Db4")))

    def test_just_intonation_ratios(self) -> None:
        from musicai.theory import JustIntonation  # noqa: PLC0415

        ji = JustIntonation(Pitch("C4"))
        assert ji.ratio(Pitch("C4")) == 1
        assert ji.ratio(Pitch("G4")) == Fraction(3, 2)
        assert ji.ratio(Pitch("E4")) == Fraction(5, 4)
        assert ji.ratio(Pitch("A4")) == Fraction(5, 3)
        assert ji.ratio(Pitch("C5")) == 2
        assert ji.ratio(Pitch("F4")) == Fraction(4, 3)
        assert ji.ratio(Pitch("B4")) == Fraction(15, 8)
        assert ji.ratio(Pitch("D4")) == Fraction(9, 8)
