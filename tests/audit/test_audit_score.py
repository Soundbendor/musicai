"""Audit: laws and round trips of musicai.score and musicai.io (bug hunt, 2026-12)."""

import itertools
from fractions import Fraction

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from musicai.score import Note, Rest, Score, Texture, Voice
from musicai.theory import Duration, Interval, Key, Offset, Pitch
from tests.strategies import (
    event_durations,
    events,
    monophonic_voices,
    named_intervals,
    notes,
    voices,
    whole_pitches,
)

nonempty_voices = st.lists(events, min_size=1, max_size=12).map(Voice)
textures = st.lists(nonempty_voices, min_size=1, max_size=4).map(Texture)
factors = st.sampled_from([Fraction(1, 2), Fraction(2), Fraction(3, 2), Fraction(1, 3), 3])
meters = st.sampled_from(["4/4", "3/4", "2/4", "6/8", "3/8", "2/2", "5/4"])
key_names = st.sampled_from(["C major", "G major", "F major", "D minor", "Bb major", "E minor"])


def sounding(v: Voice, at: Offset) -> tuple[Pitch, ...]:
    e = v.at(at)
    return () if e is None else tuple(e.pitches)


# ---------------------------------------------------------------- Voice


class TestVoiceText:
    @given(voices)
    def test_str_round_trip(self, v: Voice) -> None:
        assert Voice(str(v)) == v
        assert Voice.parse(str(v)) == v
        assert eval(repr(v)) == v

    @given(voices)
    def test_hash_eq(self, v: Voice) -> None:
        w = Voice(str(v))
        assert hash(v) == hash(w)


class TestVoiceStructure:
    @given(voices)
    def test_duration_and_offsets(self, v: Voice) -> None:
        assert v.duration == sum((e.duration for e in v), Duration(0))
        assert len(v.offsets) == len(v)
        t = Offset(0)
        for o, e in zip(v.offsets, v, strict=True):
            assert o == t
            t = t + e.duration
        assert list(v.timed()) == list(zip(v.offsets, v.events, strict=True))

    @given(voices)
    def test_notes_and_pitches(self, v: Voice) -> None:
        assert all(isinstance(n, Note) for n in v.notes)
        assert v.pitches == tuple(p for e in v for p in e.pitches)
        assert v.is_monophonic == all(len(e.pitches) <= 1 for e in v)

    @given(nonempty_voices, st.data())
    def test_at_and_index_at(self, v: Voice, data: st.DataObject) -> None:
        i = data.draw(st.integers(0, len(v) - 1))
        start = v.offsets[i]
        mid = start + v[i].duration * Fraction(1, 2)
        for o in (start, mid):
            assert v.index_at(o) == i
            assert v.at(o) == v[i]
        assert v.at(Offset(0) + v.duration) is None
        assert v.at(Offset(-1, 4)) is None

    @given(voices, voices, voices)
    def test_concatenation_monoid(self, a: Voice, b: Voice, c: Voice) -> None:
        assert (a + b) + c == a + (b + c)
        assert a + Voice() == a == Voice() + a
        assert (a + b).duration == a.duration + b.duration
        assert (a + b)[: len(a)] == a
        assert (a + b)[len(a) :] == b

    @given(voices, st.integers(0, 4))
    def test_repeat(self, v: Voice, n: int) -> None:
        total = Voice()
        for _ in range(n):
            total = total + v
        assert v.repeat(n) == total

    @given(voices, voices)
    def test_retrograde(self, a: Voice, b: Voice) -> None:
        assert a.retrograde().retrograde() == a
        assert a.retrograde().duration == a.duration
        assert (a + b).retrograde() == b.retrograde() + a.retrograde()

    @given(voices, factors)
    def test_scaling(self, v: Voice, k: Fraction) -> None:
        w = v * k
        assert w.duration == v.duration * k
        assert w * (1 / Fraction(k)) == v
        assert k * v == w

    @given(voices, named_intervals(max_number=9))
    def test_transposition(self, v: Voice, i: Interval) -> None:
        try:
            w = v + i
        except ValueError:
            return
        assert w - i == v
        assert v.transpose(i) == w
        assert w.duration == v.duration
        assert [p - q for p, q in zip(w.pitches, v.pitches, strict=True)] == [i] * len(v.pitches)

    @given(voices, st.integers(-3, 3))
    def test_chromatic_transposition(self, v: Voice, n: int) -> None:
        w = v.transpose(n)
        assert [p.semitones for p in w.pitches] == [p.semitones + n for p in v.pitches]

    @given(monophonic_voices, whole_pitches)
    def test_inversion_involution(self, v: Voice, axis: Pitch) -> None:
        try:
            w = v.invert(axis)
        except ValueError:
            return
        assert w.invert(axis) == v
        for p, q in zip(v.pitches, w.pitches, strict=True):
            assert (p - axis).semitones == -(q - axis).semitones

    @given(
        st.lists(st.integers(1, 7), max_size=8), st.integers(3, 5), key_names, st.integers(-9, 9)
    )
    def test_diatonic_operations(self, degrees: list[int], octave: int, kn: str, n: int) -> None:
        key = Key(kn)
        v = Voice([Note(key.degree(d).with_octave(octave), Duration(1, 4)) for d in degrees])
        assert v.transpose_diatonic(n, key).transpose_diatonic(-n, key) == v
        if v.pitches:
            axis = v.pitches[0]
            w = v.invert_diatonic(axis, key)
            assert w.invert_diatonic(axis, key) == v
            assert all(p.pitch_name in key.scale for p in w.pitches)

    @given(voices)
    def test_map_identity(self, v: Voice) -> None:
        assert v.map(lambda e: e) == v
        assert v.map_pitches(lambda p: p) == v


class TestVoiceEditing:
    @given(nonempty_voices, st.data(), notes)
    def test_insert_delete(self, v: Voice, data: st.DataObject, e: Note) -> None:
        i = data.draw(st.integers(0, len(v)))
        w = v.insert(i, e)
        assert len(w) == len(v) + 1
        assert w[i] == e
        assert w.delete(i) == v

    @given(nonempty_voices, st.data(), notes)
    def test_with_event(self, v: Voice, data: st.DataObject, e: Note) -> None:
        i = data.draw(st.integers(0, len(v) - 1))
        w = v.with_event(i, e)
        assert w[i] == e
        assert w.with_event(i, v[i]) == v

    @given(nonempty_voices, st.data())
    def test_negative_index(self, v: Voice, data: st.DataObject) -> None:
        i = data.draw(st.integers(1, len(v)))
        assert v[-i] == v[len(v) - i]
        assert v.with_event(-i, v[-i]) == v

    @given(voices)
    def test_merge_rests(self, v: Voice) -> None:
        w = v.merge_rests()
        assert w.duration == v.duration
        assert w.merge_rests() == w
        assert w.notes == v.notes
        for a, b in itertools.pairwise(w):
            assert not (isinstance(a, Rest) and isinstance(b, Rest))

    @given(voices, event_durations)
    def test_padded(self, v: Voice, extra: Duration) -> None:
        target = v.duration + extra
        assert v.padded(target).duration == target
        assert v.padded(target)[: len(v)] == v
        assert v.padded(v.duration) == v


class TestBetween:
    @given(voices)
    def test_whole(self, v: Voice) -> None:
        assert v.between(Offset(0), Offset(0) + v.duration) == v

    @given(nonempty_voices, st.data())
    def test_window(self, v: Voice, data: st.DataObject) -> None:
        n = int((v.duration * 16).value)
        a, b = sorted(data.draw(st.lists(st.integers(0, n), min_size=2, max_size=2)))
        start, end = Offset(Fraction(a, 16)), Offset(Fraction(b, 16))
        w = v.between(start, end)
        assert w.duration == end - start
        for k in range(a, b):
            o = Offset(Fraction(k, 16))
            assert sounding(w, Offset(0) + (o - start)) == sounding(v, o)

    @given(nonempty_voices, st.data())
    def test_split_join(self, v: Voice, data: st.DataObject) -> None:
        n = int((v.duration * 16).value)
        a, b, c = sorted(data.draw(st.lists(st.integers(0, n), min_size=3, max_size=3)))
        at = [Offset(Fraction(x, 16)) for x in (a, b, c)]
        joined = v.between(at[0], at[1]) + v.between(at[1], at[2])
        assert joined.duration == v.between(at[0], at[2]).duration


# ---------------------------------------------------------------- Texture and Score


class TestTexture:
    @given(textures)
    def test_padded(self, t: Texture) -> None:
        p = t.padded()
        assert len({v.duration for v in p.voices}) == 1
        assert p.duration == t.duration == max(v.duration for v in t.voices)

    @given(textures)
    def test_verticalities_tile_time(self, t: Texture) -> None:
        vs = t.verticalities()
        onsets = sorted({o for v in t.voices for o in v.offsets})
        assert set(onsets) <= {x.offset for x in vs}
        assert [x.offset for x in vs] == sorted({x.offset for x in vs})
        for x, y in itertools.pairwise(vs):
            assert x.offset + x.duration == y.offset
        if vs:
            assert vs[-1].offset + vs[-1].duration == Offset(0) + t.duration

    @given(textures)
    def test_verticality_contents(self, t: Texture) -> None:
        for x in t.verticalities():
            for k, v in enumerate(t.voices):
                assert x.events[k] == v.at(x.offset)

    @given(textures, textures)
    def test_or(self, a: Texture, b: Texture) -> None:
        assert (a | b).voices == a.voices + b.voices


def _score(t: Texture, meter: str, key: str) -> Score:
    return Score(t, meter=meter, key=key)


class TestScore:
    @settings(deadline=None)  # slow under coverage with parallel workers
    @given(textures, meters, key_names)
    def test_measures_cover_score(self, t: Texture, meter: str, key: str) -> None:
        s = _score(t, meter, key)
        ms = s.measures()
        assert len(ms) == s.bar_count
        assert sum((m.duration for m in ms), Duration(0)) >= s.duration
        for a, b in itertools.pairwise(ms):
            assert a.offset + a.duration == b.offset
        for m in ms:
            for voice in m.voices:
                assert sum((e.value.duration for e in voice), Duration(0)) == m.duration

    @given(textures, meters, key_names)
    def test_bars_slicing(self, t: Texture, meter: str, key: str) -> None:
        s = _score(t, meter, key)
        n = s.bar_count
        assume(n >= 2)
        first = s.bars(1, 1)
        rest = s.bars(2, n)
        assert first.duration + rest.duration >= s.duration
        assert s.bars(1, n).duration >= s.duration

    @given(textures, key_names, named_intervals(max_number=8))
    def test_transposition(self, t: Texture, key: str, i: Interval) -> None:
        s = Score(t, key=key)
        try:
            u = s + i
        except ValueError:
            return
        assert u - i == s
        assert s.key is not None
        assert u.key == s.key + i

    @given(textures)
    def test_with_voice(self, t: Texture) -> None:
        s = Score(t)
        v = Voice("C4w")
        u = s.with_voice(0, v)
        assert u.voices[0] == v
        assert u.voices[1:] == s.voices[1:]

    def test_pickup(self) -> None:
        s = Score([Voice("G4q C5w")], meter="4/4", pickup=Duration(1, 4))
        ms = s.measures()
        assert ms[0].is_pickup
        assert ms[0].duration == Duration(1, 4)
        assert ms[1].offset == Offset(1, 4)
        assert s.bar_count == 2

    def test_metadata(self) -> None:
        s = Score([Voice("C4w")], title="T", composer="C")
        assert s.title == "T"
        assert s.composer == "C"
        assert s.with_metadata(title="U").title == "U"


# ---------------------------------------------------------------- io


def _canonical(v: Voice) -> Voice:
    """What the music21 import promises: rests merged, trailing rests dropped.

    A one-pitch chord event is read back as a note (finding S1), so it is compared as one.
    """
    w = v.map(lambda e: Note(e.pitches[0], e.duration) if len(e.pitches) == 1 else e)
    w = w.merge_rests()
    while len(w) and isinstance(w[-1], Rest):
        w = w[:-1]
    return w


@settings(deadline=None, max_examples=40)
@given(st.lists(nonempty_voices, min_size=1, max_size=3), meters, key_names)
def test_musicxml_round_trip(vs: list[Voice], meter: str, key: str) -> None:
    pytest.importorskip("music21")
    import music21  # noqa: PLC0415

    from musicai.io import from_music21, to_musicxml  # noqa: PLC0415

    vs = [_canonical(v) for v in vs]
    assume(all(len(v) for v in vs))
    s = Score(vs, meter=meter, key=key)
    back = from_music21(music21.converter.parse(to_musicxml(s), format="musicxml"))
    assert [_canonical(v) for v in back.voices] == vs
    assert back.meter == s.meter
    assert back.key == s.key


@settings(deadline=None, max_examples=40)
@given(st.lists(nonempty_voices, min_size=1, max_size=3), meters, key_names)
def test_music21_round_trip(vs: list[Voice], meter: str, key: str) -> None:
    pytest.importorskip("music21")
    from musicai.io import from_music21, to_music21  # noqa: PLC0415

    vs = [_canonical(v) for v in vs]
    assume(all(len(v) for v in vs))
    s = Score(vs, meter=meter, key=key)
    back = from_music21(to_music21(s))
    assert [_canonical(v) for v in back.voices] == vs
