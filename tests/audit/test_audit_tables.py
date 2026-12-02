"""Audit: exhaustive tables over chords, numerals, keys and meters (bug hunt, 2026-12)."""

import itertools

import pytest

from musicai.theory import (
    Chord,
    ChordQuality,
    Duration,
    Interval,
    Key,
    Meter,
    MeterMap,
    Mode,
    Offset,
    Pitch,
    PitchName,
    RomanNumeral,
)

ROOTS = [
    PitchName(n)
    for n in [
        "C",
        "C#",
        "Db",
        "D",
        "Eb",
        "E",
        "F",
        "F#",
        "Gb",
        "G",
        "Ab",
        "A",
        "Bb",
        "B",
        "Cb",
        "E#",
    ]
]
QUALITIES = list(ChordQuality)
SEVENTHS = {
    ChordQuality.DOMINANT_SEVENTH,
    ChordQuality.MAJOR_SEVENTH,
    ChordQuality.MINOR_SEVENTH,
    ChordQuality.HALF_DIMINISHED_SEVENTH,
    ChordQuality.DIMINISHED_SEVENTH,
    ChordQuality.MINOR_MAJOR_SEVENTH,
    ChordQuality.AUGMENTED_MAJOR_SEVENTH,
}
INTERVALS = {
    ChordQuality.MAJOR: ["M3", "P5"],
    ChordQuality.MINOR: ["m3", "P5"],
    ChordQuality.DIMINISHED: ["m3", "d5"],
    ChordQuality.AUGMENTED: ["M3", "A5"],
    ChordQuality.DOMINANT_SEVENTH: ["M3", "P5", "m7"],
    ChordQuality.MAJOR_SEVENTH: ["M3", "P5", "M7"],
    ChordQuality.MINOR_SEVENTH: ["m3", "P5", "m7"],
    ChordQuality.HALF_DIMINISHED_SEVENTH: ["m3", "d5", "m7"],
    ChordQuality.DIMINISHED_SEVENTH: ["m3", "d5", "d7"],
    ChordQuality.MINOR_MAJOR_SEVENTH: ["m3", "P5", "M7"],
    ChordQuality.AUGMENTED_MAJOR_SEVENTH: ["M3", "A5", "M7"],
}
SYMMETRIC = {ChordQuality.AUGMENTED, ChordQuality.DIMINISHED_SEVENTH}

KEYS = [Key.from_signature(f, m) for f in range(-6, 7) for m in (Mode.MAJOR, Mode.MINOR)]
MAJOR_FIGURES = [
    f + inv
    for f, invs in [
        ("I", ["", "6", "64"]),
        ("ii", ["", "6", "64"]),
        ("iii", ["", "6"]),
        ("IV", ["", "6", "64"]),
        ("V", ["", "6", "64"]),
        ("vi", ["", "6"]),
        ("viio", ["", "6"]),
        ("V7", ["", "65", "43", "42"]),
        ("ii7", ["", "65", "43", "42"]),
        ("IV7", ["", "65"]),
        ("viio7", ["", "65"]),
        ("vii/o7", ["", "65"]),
        ("I7", [""]),
        ("vi7", [""]),
    ]
    for inv in invs
]
MINOR_FIGURES = [
    f + inv
    for f, invs in [
        ("i", ["", "6", "64"]),
        ("iio", ["", "6"]),
        ("III", ["", "6"]),
        ("iv", ["", "6", "64"]),
        ("V", ["", "6", "64"]),
        ("VI", ["", "6"]),
        ("viio", ["", "6"]),
        ("V7", ["", "65", "43", "42"]),
        ("viio7", ["", "65", "43", "42"]),
        ("ii/o7", ["", "65"]),
        ("iv7", [""]),
        ("VII", [""]),
    ]
    for inv in invs
]
SECONDARY = ["V/V", "V7/V", "V/IV", "V7/IV", "V/ii", "V/vi", "viio/V", "viio7/V", "V65/V", "V/iii"]


@pytest.mark.parametrize(("root", "quality"), list(itertools.product(ROOTS, QUALITIES)), ids=str)
def test_chord_from_root_all_inversions(root: PitchName, quality: ChordQuality) -> None:
    n = 4 if quality in SEVENTHS else 3
    for inv in range(n):
        try:
            c = Chord.from_root(root.with_octave(3), quality, inv)
        except ValueError:
            pytest.skip("spelling overflow")
        assert c.quality == quality
        assert c.inversion == inv or quality in SYMMETRIC
        assert c.root == root or quality in SYMMETRIC
        assert len(c.pitch_names) == n
        expected = {root + Interval(i) for i in INTERVALS[quality]} | {root}
        assert set(c.pitch_names) == expected


@pytest.mark.parametrize(("root", "quality"), list(itertools.product(ROOTS, QUALITIES)), ids=str)
def test_chord_identified_from_any_voicing(root: PitchName, quality: ChordQuality) -> None:
    try:
        names = [root] + [root + Interval(i) for i in INTERVALS[quality]]
    except ValueError:
        pytest.skip("spelling overflow")
    for perm in itertools.permutations(names):
        bass, *upper = perm
        ps = [bass.with_octave(2)] + [n.with_octave(4) for n in upper] + [names[0].with_octave(5)]
        c = Chord(ps)
        assert c.quality == quality, perm
        if quality not in SYMMETRIC:
            assert c.root == root, perm
            assert c.inversion == names.index(bass), perm


@pytest.mark.parametrize("key", KEYS, ids=str)
def test_numeral_tables(key: Key) -> None:
    figures = MAJOR_FIGURES if key.mode == Mode.MAJOR else MINOR_FIGURES
    for fig in figures + SECONDARY:
        try:
            chord = key.chord(fig)
        except ValueError:
            continue
        rn = RomanNumeral.analyze(chord, key)
        assert rn is not None, (key, fig)
        assert rn.chord(key).pitch_class_set == chord.pitch_class_set, (key, fig)
        assert rn.inversion == RomanNumeral(fig).inversion, (key, fig, rn)
        if "/" not in fig:
            assert rn.figure == fig, (key, fig, rn.figure)


@pytest.mark.parametrize("key", KEYS, ids=str)
def test_numeral_roots(key: Key) -> None:
    for major, degree in [("I", 1), ("ii", 2), ("IV", 4), ("V", 5), ("vi", 6)]:
        fig = major
        if key.mode == Mode.MINOR:
            fig = {"I": "i", "ii": "iio", "IV": "iv", "vi": "VI"}.get(major, major)
        rn = RomanNumeral(fig)
        assert rn.root(key) == key.degree(degree), (key, fig)


@pytest.mark.parametrize("key", KEYS, ids=str)
def test_key_spelling_of_all_chromatic_notes(key: Key) -> None:
    for semis in range(12):
        from fractions import Fraction  # noqa: PLC0415

        p = key.spell(Fraction(semis + 60))
        assert p.semitones == semis + 60
        assert abs(p.alter) <= 2


@pytest.mark.parametrize("key", KEYS, ids=str)
def test_degree_of_every_note(key: Key) -> None:
    for octave in (3, 4):
        for d in range(1, 8):
            p = key.degree(d).with_octave(octave)
            assert key.degree_of(p).number == d
            assert key.degree_of(p).alter == 0
            for i in ("A1", "-A1"):
                try:
                    q = p + Interval(i)
                except ValueError:
                    continue
                sd = key.degree_of(q)
                assert sd.number == d
                assert sd.alter == (1 if i == "A1" else -1)


METERS = [
    "2/4",
    "3/4",
    "4/4",
    "5/4",
    "6/4",
    "2/2",
    "3/2",
    "3/8",
    "6/8",
    "9/8",
    "12/8",
    "7/8",
    "5/8",
]


@pytest.mark.parametrize("ts", METERS)
def test_meter_spelling_grid(ts: str) -> None:
    m = Meter(ts)
    unit = Duration(1, 16)
    bar = m.bar_duration
    k = 0
    while unit * k < bar:
        offset = unit * k
        for length in range(1, 33):
            d = unit * length
            values = m.spell(d, offset)
            assert sum((v.duration for v in values), Duration(0)) == d, (ts, offset, d)
            # No written value crosses a bar line.
            pos = offset
            for v in values:
                start_bar = pos // bar
                end_bar = (pos + v.duration - Duration(1, 1024)) // bar
                assert start_bar == end_bar, (ts, offset, d, values)
                pos = pos + v.duration
        k += 1


@pytest.mark.parametrize("ts", METERS)
@pytest.mark.parametrize("pickup", [None, Duration(1, 8), Duration(1, 4)])
def test_meter_map_locate_grid(ts: str, pickup: Duration | None) -> None:
    mm = MeterMap(ts, pickup=pickup)
    for k in range(0, 200):
        off = Offset(k, 16)
        bar, pos = mm.locate(off)
        full = mm.meter_at(bar).bar_duration
        if pickup and bar == 0:
            # Documented: in the pickup bar, position is measured from a notional full bar.
            assert pos - (full - pickup) == off - Offset(0)
        else:
            assert mm.bar_start(bar) + pos == off
        assert mm.bar_at(off) == bar
        assert Duration(0) <= pos < full


def test_meter_map_changes() -> None:
    mm = MeterMap("4/4", changes={3: Meter("3/4"), 5: Meter("6/8")})
    assert mm.bar_start(1) == Offset(0)
    assert mm.bar_start(3) == Offset(2)
    assert mm.bar_start(4) == Offset(11, 4)
    assert mm.bar_start(5) == Offset(7, 2)
    assert mm.bar_start(6) == Offset(7, 2) + Duration(3, 4)
    assert mm.locate(Offset(9, 4)) == (3, Duration(1, 4))
    assert mm.meter_at(4) == Meter("3/4")
    assert mm.meter_at(9) == Meter("6/8")
    assert mm.bar_count(Duration(4)) == 5


@pytest.mark.parametrize("a", ["C4", "F#3", "Bb5", "E#4", "Cb4", "G##2", "Abb4"])
@pytest.mark.parametrize("b", ["C4", "F#3", "Bb5", "E#4", "Cb4", "G##2", "Abb4"])
def test_pitch_difference_table(a: str, b: str) -> None:
    p, q = Pitch(a), Pitch(b)
    i = q - p
    assert p + i == q
    assert i.semitones == q.semitones - p.semitones
    assert i.steps == q.diatonic_number - p.diatonic_number
    assert str(i)
