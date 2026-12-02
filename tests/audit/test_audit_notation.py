"""Audit: measures, ties and MusicXML structure (bug hunt, 2026-12)."""

import xml.etree.ElementTree as ET
from fractions import Fraction

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from musicai.score import ChordEvent, Note, Rest, Score, Voice
from musicai.theory import Duration, Offset
from tests.strategies import whole_pitches

ordinary = whole_pitches.filter(lambda p: abs(p.alter) <= 1 and 2 <= p.octave <= 6)
lengths = st.sampled_from(
    [
        Duration(1, 16),
        Duration(1, 8),
        Duration(3, 16),
        Duration(1, 4),
        Duration(5, 16),
        Duration(3, 8),
        Duration(1, 2),
        Duration(5, 8),
        Duration(3, 4),
        Duration(7, 8),
        Duration(1),
        Duration(5, 4),
        Duration(3, 2),
        Duration(1, 12),
        Duration(1, 6),
        Duration(1, 3),
    ]
)


@st.composite
def ev(draw: st.DrawFn) -> Note | Rest | ChordEvent:
    d = draw(lengths)
    kind = draw(st.integers(0, 5))
    if kind == 0:
        return Rest(d)
    if kind == 1:
        ps = draw(st.lists(ordinary, min_size=2, max_size=3, unique_by=lambda p: p.semitones))
        return ChordEvent(ps, d)
    return Note(draw(ordinary), d, fermata=draw(st.integers(0, 12)) == 0)


@st.composite
def scores(draw: st.DrawFn) -> Score:
    n = draw(st.integers(1, 3))
    voices = [Voice(draw(st.lists(ev(), min_size=1, max_size=10))) for _ in range(n)]
    meter = draw(st.sampled_from(["4/4", "3/4", "6/8", "2/2", "5/4", "3/8", "7/8"]))
    pickup = draw(st.sampled_from([None, Duration(1, 4), Duration(1, 8)]))
    if pickup is not None and draw(st.booleans()):
        pickup = None
    key = draw(st.sampled_from(["C major", "D major", "Bb major", "E minor", "F minor"]))
    return Score(voices, meter=meter, key=key, pickup=pickup)


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(scores())
def test_measures_fill_and_tie(s: Score) -> None:
    ms = s.measures()
    for m in ms:
        length = m.duration
        assert len(m.voices) == len(s.voices)
        for voice in m.voices:
            total = sum((e.value.duration for e in voice), Duration(0))
            assert total == length, (m, [str(e.value) for e in voice])
    # Reassembling written values gives back each voice (padded to the last bar).
    for k, v in enumerate(s.voices):
        pieces = [e for m in ms for e in m.voices[k]]
        total = sum((e.value.duration for e in pieces), Duration(0))
        assert total >= v.duration
        open_tie = False
        for e in pieces:
            tie = e.tie.value if e.tie else None
            if tie in ("stop", "continue"):
                assert open_tie, "tie stops without a start"
            if tie in ("start", "continue"):
                open_tie = True
            elif tie == "stop":
                open_tie = False
            else:
                assert not open_tie, "tie left open"
        assert not open_tie


def _durations_by_voice(measure: ET.Element) -> dict[str, Fraction]:
    out: dict[str, Fraction] = {}
    pos = Fraction(0)
    for el in measure:
        if el.tag == "note":
            if el.find("chord") is not None or el.find("grace") is not None:
                continue
            d = Fraction(int(el.findtext("duration") or 0))
            voice = el.findtext("voice") or "1"
            out[voice] = out.get(voice, Fraction(0)) + d
            pos += d
        elif el.tag == "backup":
            pos -= Fraction(int(el.findtext("duration") or 0))
        elif el.tag == "forward":
            d = Fraction(int(el.findtext("duration") or 0))
            voice = el.findtext("voice") or "1"
            out[voice] = out.get(voice, Fraction(0)) + d
            pos += d
        assert pos >= 0
    return out


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(scores())
def test_musicxml_structure(s: Score) -> None:
    root = ET.fromstring(s.to_musicxml())
    parts = root.findall("part")
    assert len(parts) == len(s.parts)
    ms = s.measures()
    for part in parts:
        divisions = None
        measures = part.findall("measure")
        assert len(measures) == len(ms)
        for xm, m in zip(measures, ms, strict=True):
            d = xm.find("attributes/divisions")
            if d is not None:
                divisions = int(d.text or "0")
            assert divisions
            expect = m.duration.value * 4 * divisions
            for voice, total in _durations_by_voice(xm).items():
                assert total == expect, (xm.get("number"), voice, total, expect)
            for note in xm.findall("note"):
                ties = [t.get("type") or "" for t in note.findall("tie")]
                tied = [t.get("type") or "" for t in note.findall("notations/tied")]
                assert sorted(ties) == sorted(tied)


def test_triplet_quarter_in_4_4() -> None:
    v = Voice([Note("C4", Duration(1, 6)), Note("D4", Duration(1, 6)), Note("E4", Duration(1, 6))])
    s = Score([v + Voice("F4h")])
    (m,) = s.measures()
    assert [str(e.value) for e in m.voices[0]][:3] == [str(m.voices[0][0].value)] * 3
    xml = s.to_musicxml()
    assert "<time-modification>" in xml


def test_note_across_barline_is_tied() -> None:
    s = Score([Voice("C4h. D4h E4h.")])
    ms = s.measures()
    assert ms[0].voices[0][-1].tie is not None
    assert ms[1].voices[0][0].tie is not None


def test_offsets_of_measures_match_meter_map() -> None:
    s = Score([Voice("C4w D4w E4w")], meter="3/4", pickup=Duration(1, 4))
    for m in s.measures():
        assert m.offset == s.meter_map.bar_start(m.number) or (
            m.is_pickup and m.offset == Offset(0)
        )
