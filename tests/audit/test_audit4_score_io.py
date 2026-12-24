"""Audit, fourth pass: edge cases of musicai.score and its MusicXML, music21 and token I/O.

Tests marked ``xfail`` assert the correct behavior for a confirmed finding (ids A4-S<n>, see
``logs/audit4/score_io.md``). Tests that need music21 skip when it is not installed.
"""

import pickle
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.io import from_music21, to_music21, to_musicxml
from musicai.io import midi as midi_module
from musicai.io.ariatokens import TokenNote, match_notes
from musicai.score import (
    SOPRANO,
    Articulation,
    ChordEvent,
    Note,
    Part,
    Rest,
    Score,
    ScoreBuilder,
    Texture,
    Tie,
    Voice,
    VoiceBuilder,
    VoiceRange,
)
from musicai.theory import Duration, Interval, Key, KeyMap, Meter, MeterMap, Offset, Pitch
from tests.strategies import event_durations, whole_pitches

plain_notes = st.builds(Note, whole_pitches, event_durations)
plain_rests = st.builds(Rest, event_durations)
plain_voices = st.lists(st.one_of(plain_notes, plain_notes, plain_rests), min_size=1, max_size=10)
meters = st.sampled_from(["4/4", "3/4", "2/4", "6/8", "5/4"])


def _xml_root(score: Score) -> ET.Element:
    return ET.fromstring(to_musicxml(score).split("\n", 2)[2])


def _round_trip(score: Score) -> Score:
    pytest.importorskip("music21")
    return from_music21(to_music21(score))


def _voices(score: Score) -> list[tuple[Voice, ...]]:
    return [p.voices for p in score.parts]


# ---------------------------------------------------------------- events and voices


def test_event_scaling_rejects_bad_factors() -> None:
    n = Note("C4", "q")
    assert 2 * n == n * 2 == Note("C4", "h")
    for bad in (0, -1):
        with pytest.raises(ValueError, match="positive"):
            n * bad
    for wrong in (True, 0.5, "2"):
        with pytest.raises(TypeError):
            n * wrong  # type: ignore[operator]
    with pytest.raises(TypeError):
        Voice("C4q") * True


def test_empty_lyric_is_no_lyric() -> None:
    assert Note("C4", "q", lyric="") == Note("C4", "q")
    assert Note("C4", "q", lyric="a") != Note("C4", "q")


def test_tokens_with_negative_octave_chord_and_rest_fermata() -> None:
    v = Voice("C-1q <C4 E4>h^ rq^")
    assert Voice(str(v)) == v
    assert v[0].pitches == (Pitch("C-1"),)
    assert [e.fermata for e in v] == [False, True, True]  # type: ignore[attr-defined]
    for bad in ("<C4 E4 q", "r", "c4"):
        with pytest.raises(ValueError, match="cannot parse"):
            Voice(bad)


def test_chord_event_is_ordered_by_pitch() -> None:
    assert ChordEvent("E4 C4", "q") == ChordEvent("C4 E4", "q")
    assert Voice("<C4 E4>q") + Interval("m2") == Voice("<Db4 F4>q")


@pytest.mark.parametrize(
    "obj",
    [
        Note("C4", "q", fermata=True, lyric="a", articulations=[Articulation.ACCENT]),
        Rest("q", fermata=True),
        ChordEvent("C4 E4", "q"),
        Voice("C4q rq <C4 G4>h"),
        Part(["C4w", "E4w"], name="S", abbreviation="S."),
        Score(["C4w D4w"], key="G major", meter="2/4", title="T"),
        Texture(["C4w", "E4w"]),
        SOPRANO,
    ],
)
def test_pickle_round_trip(obj: Any) -> None:
    back = pickle.loads(pickle.dumps(obj))
    assert back == obj
    assert hash(back) == hash(obj)


def test_pickle_round_trip_of_views() -> None:
    s = Score(["C4w. D4h", "E4w"])
    assert pickle.loads(pickle.dumps(s.measures())) == s.measures()
    verts = list(s.verticalities())
    assert pickle.loads(pickle.dumps(verts)) == verts


def test_voice_between_edges() -> None:
    v = Voice("C4q D4q E4h")
    assert v.between(Offset(1, 4), Offset(1, 4)) == Voice([])
    assert v.between(Offset(2), Offset(3)) == Voice([])
    assert v.between(Offset(1, 2), Offset(3)) == Voice("E4h")
    assert v.between(Offset(1, 8), Offset(5, 8)) == Voice("C4e D4q E4e")
    assert v.index_at(Offset(1)) is None
    assert v.at(Offset(1)) is None


def test_voice_insert_delete_edges() -> None:
    v = Voice("C4q D4q E4h")
    assert v.insert(3, "rq") == Voice("C4q D4q E4h rq")
    assert v.delete(-1) == Voice("C4q D4q")
    assert v.repeat(0) == Voice([])
    assert v.padded(Duration(1, 2)) == v
    with pytest.raises(IndexError):
        v.delete(5)


def test_voice_builder_builds_all_event_kinds() -> None:
    v = VoiceBuilder().note("C4", "q").rest("q").chord(["C4", "E4"], "h").build()
    assert v == Voice("C4q rq <C4 E4>h")


def test_merge_rests_stops_at_a_fermata() -> None:
    assert Voice("C4h rq^ rq D4h").merge_rests() == Voice("C4h rq^ rq D4h")


@pytest.mark.xfail(reason="A4-S14: ChordEvent accepts the same pitch twice")
def test_chord_event_rejects_duplicate_pitches() -> None:
    with pytest.raises(ValueError, match="pitch"):
        ChordEvent("C4 C4", "q")


# ---------------------------------------------------------------- textures, verticalities, ranges


def test_texture_join_pads_the_shorter_voice() -> None:
    t = Texture(["C4w", "E4h"]) + Texture(["D4h", "F4h"])
    assert t == Texture(["C4w D4h", "E4h rh F4h"])
    with pytest.raises(ValueError, match="2 and 1 voices"):
        Texture(["C4w", "E4h"]) + Texture(["D4h"])
    assert Voice("C4w") | Texture(["E4w"]) == Texture(["C4w", "E4w"])
    assert Texture(["E4w"]) | Voice("C4w") == Texture(["E4w", "C4w"])


def test_empty_textures_and_voices() -> None:
    assert Texture([]).duration == Duration(0)
    assert list(Texture([Voice([])]).verticalities()) == []
    (only,) = Texture([Voice([]), "C4w"]).verticalities()
    assert only.events == (None, Note("C4", "w"))


def test_verticality_after_a_voice_has_ended() -> None:
    last = list(Score(["C4w D4w", "E4h"]).verticalities())[-1]
    assert last.offset == Offset(1)
    assert last.events[0] == Note("D4", "w")
    assert last.events[1] is None or last.events[1].is_rest


def test_verticality_pitches_refuses_chords() -> None:
    (v,) = Texture(["<C4 E4>w"]).verticalities()
    with pytest.raises(ValueError, match="chord"):
        _ = v.pitches
    assert v.sounding == ((Pitch("C4"), Pitch("E4")),)


def test_range_pitches_raise_the_leading_tone_in_minor_only() -> None:
    r = VoiceRange(Pitch("A3"), Pitch("A5"))
    minor = r.pitches(Key("A minor"))
    assert Pitch("G#4") in minor
    assert Pitch("G#5") in minor
    assert Pitch("G4") not in minor
    assert Pitch("G4") in r.pitches(Key("A minor"), leading_tone=False)
    dorian = VoiceRange(Pitch("C4"), Pitch("C5")).pitches(Key("D dorian"))
    assert [str(p) for p in dorian] == ["C4", "D4", "E4", "F4", "G4", "A4", "B4", "C5"]


def test_range_rejects_inverted_bounds_and_compares_by_spelling() -> None:
    with pytest.raises(ValueError, match="above"):
        VoiceRange(Pitch("E4"), Pitch("C4"))
    r = VoiceRange(Pitch("C4"), Pitch("E4"))
    assert r == VoiceRange(Pitch("C4"), Pitch("E4"))
    assert r != VoiceRange(Pitch("B#3"), Pitch("E4"))
    assert Pitch("Fb4") in r
    assert Pitch("B#3") in r


@pytest.mark.xfail(reason="A4-S13: clamp leaves a range narrower than an octave")
def test_clamp_result_is_in_a_narrow_range_or_raises() -> None:
    r = VoiceRange(Pitch("C4"), Pitch("E4"))
    try:
        p = r.clamp(Pitch("G5"))
    except ValueError:
        return
    assert p in r


# ---------------------------------------------------------------- scores


def test_score_needs_parts_but_allows_empty_voices() -> None:
    with pytest.raises(ValueError, match="at least one part"):
        ScoreBuilder().build()
    with pytest.raises(ValueError, match="at least one part"):
        Score(["C4w"]).with_parts([])
    with pytest.raises(ValueError, match="at least one voice"):
        Part([])
    empty = Score([Voice([])])
    assert empty.duration == Duration(0)
    assert empty.bar_count == 0
    assert empty.measures() == ()
    assert list(empty.verticalities()) == []


def test_part_lookup_by_name() -> None:
    s = Score([Part("C4w", name="S"), Part("D4w", name="S"), Part("E4w", name="B")])
    assert s["S"] == Part("C4w", name="S")  # the first of two parts with one name
    assert s[1:] == (Part("D4w", name="S"), Part("E4w", name="B"))
    with pytest.raises(KeyError):
        s["Z"]


def test_with_voice_indices() -> None:
    s = Score([Part(["C4w", "E4w"])])
    assert s.with_voice(-1, "D4w").parts == (Part(["C4w", "D4w"]),)
    with pytest.raises(IndexError, match="out of range"):
        s.with_voice(5, "D4w")


def test_transposing_a_score_moves_every_key() -> None:
    s = Score(["C4w"], key=KeyMap("C major", changes={Offset(1, 2): Key("A minor")}))
    up = s + Interval("M2")
    assert up.key_map == KeyMap("D major", changes={Offset(1, 2): Key("B minor")})
    assert up.parts[0].voices == (Voice("D4w"),)


def test_bars_with_pickup_and_changes() -> None:
    s = Score(["G4q C5w D5h."], meter=MeterMap("4/4", pickup=Duration(1, 4)))
    assert s.bars(0, 0).parts[0].voices == (Voice("G4q"),)
    assert s.bars(0, 0).meter_map == MeterMap("4/4", pickup=Duration(1, 4))
    assert s.bars(1, 1).parts[0].voices == (Voice("C5w"),)
    assert s.bars(1, 1).meter_map == MeterMap("4/4")
    assert s.bars(1, 7).parts[0].voices == (Voice("C5w D5h."),)
    assert [m.number for m in s.measures(1, 1)] == [1]
    assert s.measures(9) == ()
    k = Score(
        ["C4w D4w E4w"],
        key=KeyMap("C major", changes={Offset(1): Key("D major")}),
        meter=MeterMap("4/4", changes={3: Meter("3/4")}),
    )
    assert k.bars(2).key_map == KeyMap("D major")
    assert k.bars(2).meter_map == MeterMap("4/4", changes={2: Meter("3/4")})
    assert k.bars(3).meter_map == MeterMap("3/4")


@given(plain_voices, meters)
def test_bars_tile_the_score(events: list[Note | Rest], meter: str) -> None:
    s = Score([Voice(events)], meter=meter)
    pieces = [s.bars(k, k).parts[0].voices[0] for k in range(1, s.bar_count + 1)]
    assert sum((p.duration for p in pieces), Duration(0)) == s.duration
    pos = Offset(0)
    for piece in pieces:
        for start, e in zip(piece.offsets, piece.events, strict=True):
            original = s.parts[0].voices[0].at(pos + (start - Offset(0)))
            assert original is not None
            assert original.pitches == e.pitches
        pos = pos + piece.duration


def test_join_keeps_meter_changes_and_first_metadata() -> None:
    joined = Score(["C4w"], meter="4/4", title="A") + Score(["D4h."], meter="3/4", title="B")
    assert joined.meter_map == MeterMap("4/4", changes={2: Meter("3/4")})
    assert joined.title == "A"
    with pytest.raises(ValueError, match="bar line"):
        Score(["C4h"]) + Score(["D4w"])


def test_join_keeps_the_key_of_the_second_score() -> None:
    joined = Score(["C4w"]) + Score(["D4w"], key="D major")
    assert joined.key_map is not None
    assert joined.key_map.key_at(Offset(1)) == Key("D major")


def test_bars_past_the_end_are_an_empty_score() -> None:
    assert Score(["C4w D4w"]).bars(9).duration == Duration(0)


@pytest.mark.xfail(reason="A4-S10: slicing a held note repeats its fermata on the first piece")
def test_bars_keep_a_fermata_on_the_last_piece_only() -> None:
    s = Score(["C4w^ D4w"], meter="2/4")
    assert s.bars(1, 1).parts[0].voices == (Voice("C4h"),)
    assert s.bars(2, 2).parts[0].voices == (Voice("C4h^"),)


# ---------------------------------------------------------------- notation


def test_tie_flags_of_split_notes_and_rests() -> None:
    pieces = [ne for m in Score(["C4w. D4h"]).measures() for ne in m.voices[0]]
    assert [(ne.is_first, ne.is_last, ne.tie) for ne in pieces] == [
        (True, False, Tie.START),
        (False, True, Tie.STOP),
        (True, True, None),
    ]
    rests = [ne for m in Score(["C4h rw D4h"]).measures() for ne in m.voices[0]]
    assert [ne.tie for ne in rests] == [None] * 4
    assert [ne.value.duration for ne in rests] == [Duration(1, 2)] * 4


def test_measures_pad_short_voices_and_mark_a_short_last_bar() -> None:
    ms = Score(["C4w D4w", "E4h"]).measures()
    assert [sum((ne.value.duration for ne in m.voices[1]), Duration(0)) for m in ms] == [
        Duration(1),
        Duration(1),
    ]
    assert all(ne.event.is_rest for ne in ms[1].voices[1])
    short = Score(["C4q D4q"], meter="3/4").measures()
    assert [m.is_complete for m in short] == [False]


@given(plain_voices, plain_voices, meters)
def test_measure_voices_fill_their_bar(a: list[Note | Rest], b: list[Note | Rest], m: str) -> None:
    s = Score([Voice(a), Voice(b)], meter=m)
    for measure in s.measures():
        for voice in measure.voices:
            assert sum((ne.value.duration for ne in voice), Duration(0)) == measure.duration
            assert [ne.position for ne in voice] == sorted(ne.position for ne in voice)


def test_pickup_bar_keeps_its_length_when_the_music_is_shorter() -> None:
    s = Score(["C4e"], meter=MeterMap("4/4", pickup=Duration(1, 4)))
    assert s.measures()[0].duration == Duration(1, 4)


# ---------------------------------------------------------------- MusicXML export


def test_musicxml_escapes_text_and_writes_utf8(tmp_path: Path) -> None:
    v = Voice([Note("C4", "h", lyric="a<b&c"), Note("D4", "h", lyric="Fröh")])
    s = Score([Part(v, name="Vln & <1>", abbreviation="V.")], title="T & <x> ♪", composer='"q"')
    out = tmp_path / "s.musicxml"
    text = to_musicxml(s, out)
    assert out.read_text(encoding="utf-8") == text
    root = ET.fromstring(out.read_bytes())
    assert root.findtext("work/work-title") == "T & <x> ♪"
    assert root.findtext("part-list/score-part/part-name") == "Vln & <1>"
    assert root.findtext("part-list/score-part/part-abbreviation") == "V."
    assert [t.text for t in root.iter("text")] == ["a<b&c", "Fröh"]


def test_musicxml_metadata_fields_are_stringified() -> None:
    root = _xml_root(Score(["C4w"], metadata={"opus": 5, "source": "x"}))  # type: ignore[dict-item]
    fields = {f.get("name"): f.text for f in root.iter("miscellaneous-field")}
    assert fields == {"opus": "5", "source": "x"}


def test_musicxml_durations_sum_to_each_bar() -> None:
    v = Voice([Rest("e")] + [Note("C4", Duration(1, 6))] * 6 + [Note("D4", Duration(1, 20))] * 5)
    root = _xml_root(Score([v, "C3w"], meter="2/4"))
    divisions = int(root.findtext("part/measure/attributes/divisions") or 0)
    for part in root.iter("part"):
        for measure in list(part.iter("measure"))[:-1]:
            total = sum(int(n.findtext("duration") or 0) for n in measure.iter("note"))
            assert total == 2 * divisions


def test_musicxml_accidentals_inside_a_chord_and_across_voices() -> None:
    xml = to_musicxml(Score(["<C4 C#4>h <C4 C#4>h"]))
    assert re.findall(r"<accidental>([\w-]+)", xml) == ["sharp", "natural", "sharp"]
    xml = to_musicxml(Score([Part(["C#4h C4h", "E4q C#4q E4h"])]))
    assert re.findall(r"<accidental>([\w-]+)", xml) == ["sharp", "natural"]


def test_musicxml_fermata_of_a_tied_note_is_on_its_last_piece() -> None:
    root = _xml_root(Score(["C4h C4w^ D4h"]))
    marked = [n for n in root.iter("note") if n.find("notations/fermata") is not None]
    assert len(marked) == 1
    assert [t.get("type") for t in marked[0].iter("tie")] == ["stop"]


def test_musicxml_accidental_after_a_tie_across_the_bar_line() -> None:
    root = _xml_root(Score(["rh. C#4h C#4q rh"]))
    second_bar = list(root.iter("measure"))[1]
    tied, struck = list(second_bar.iter("note"))[:2]
    assert tied.find("accidental") is None
    assert struck.findtext("accidental") == "sharp"


def test_musicxml_fermata_rest_across_a_bar_line_has_one_fermata() -> None:
    assert to_musicxml(Score(["C4h rw^ D4h"])).count("<fermata") == 1


@pytest.mark.xfail(reason="A4-S8: a key change inside a bar is not written")
def test_musicxml_writes_a_key_change_inside_a_bar() -> None:
    s = Score(["F#4h F4h"], key=KeyMap("C major", changes={Offset(1, 2): Key("G major")}))
    assert to_musicxml(s).count("<fifths>") == 2


def test_musicxml_lone_hyphen_lyric_is_a_single_syllable() -> None:
    root = _xml_root(Score([Voice([Note("C4", "w", lyric="-")])]))
    assert root.findtext("part/measure/note/lyric/syllabic") == "single"


def test_musicxml_with_control_characters_is_well_formed() -> None:
    _xml_root(Score(["C4w"], title="a\x01b"))


def test_musicxml_of_an_empty_score_has_a_measure() -> None:
    root = _xml_root(Score([Voice([])]))
    assert len(list(root.iter("measure"))) >= 1


# ---------------------------------------------------------------- music21 round trips

ROUND_TRIPS = {
    "pickup and meter change": Score(
        ["G4q C5w D5h. E5h."],
        meter=MeterMap("4/4", pickup=Duration(1, 4), changes={2: Meter("3/4")}),
    ),
    "pickup and key change": Score(
        ["G4q C5w D5w"],
        meter=MeterMap("4/4", pickup=Duration(1, 4)),
        key=KeyMap("C major", changes={Offset(5, 4): Key("Eb major")}),
    ),
    "tuplets across bar lines": Score(
        [Voice([Rest("e")] + [Note("C4", Duration(1, 6))] * 6 + [Note("C4", "e")])], meter="2/4"
    ),
    "quintuplet": Score([Voice([Note("C4", Duration(1, 20))] * 5 + [Note("C4", "h.")])]),
    "three voices in a part": Score([Part(["C5w", "E4h G4h", "rh C4h"])]),
    "voices of unequal length": Score([Part(["C5w D5w", "E4h"], name="RH"), Part("C3w C3w")]),
    "chords with accidentals": Score(["<C#4 E4 G#4>h <C4 Eb4>h <C#4 E4>w"], key="A major"),
    "fermata rest": Score(["C4h rh^ D4w"]),
    "tied note with fermata": Score(["C4h D4w^ E4h"]),
    "repeated and tied pitch": Score(["C4w C4w C4h C4h"]),
    "leading rest": Score(["rw C4w"]),
    "compound meter in minor": Score(["C4q. D4e E4q F4h."], meter="6/8", key="D minor"),
    "modal key": Score(["D4w"], key="D dorian"),
    "double accidentals": Score(["C##4h Dbb4h B#3h Fb4h"]),
    "double dots": Score(["C4h.. D4e E4w"]),
    "short last bar": Score(["C4h D4q"], meter="2/4"),
    "marks on a tied note": Score(
        [
            Voice(
                [
                    Note("C4", Duration(3, 2), articulations=[Articulation.STACCATO], lyric="la-"),
                    Note("C4", "h", lyric="-la"),
                ]
            )
        ]
    ),
}


@pytest.mark.parametrize("name", sorted(ROUND_TRIPS))
def test_music21_round_trip(name: str) -> None:
    s = ROUND_TRIPS[name]
    back = _round_trip(s)
    assert _voices(back) == _voices(s)
    assert back.meter_map == s.meter_map
    assert back.key_map == s.key_map
    assert [p.name for p in back.parts] == [p.name for p in s.parts]


def test_score_to_music21_method() -> None:
    pytest.importorskip("music21")
    m21 = Score(["C4w"], title="T").to_music21()
    assert [n.nameWithOctave for n in m21.parts[0].flatten().notes] == ["C4"]


def test_music21_import_drops_trailing_rests_and_merges_rests() -> None:
    assert _voices(_round_trip(Score(["C4h rh rw"]))) == [(Voice("C4h"),)]
    back = _round_trip(Score([Part(["C5w D5w E5w", "rw rw G4w"])]))
    assert back.parts[0].voices[1] == Voice([Rest(Duration(2)), Note("G4", "w")])


def test_music21_round_trip_of_an_additive_meter() -> None:
    s = Score(["C4q. D4q E4q. F4q"], meter="3+2/8")
    assert _round_trip(s).meter_map == s.meter_map


def test_music21_round_trip_of_one_short_bar() -> None:
    s = Score(["C4q D4q E4q"])
    assert _round_trip(s).meter_map == s.meter_map


def test_from_music21_reads_the_meter_of_a_part_without_measures() -> None:
    music21 = pytest.importorskip("music21")
    part = music21.stream.Part()
    part.append(music21.meter.TimeSignature("3/4"))
    part.append(music21.note.Note("C4", quarterLength=3))
    assert from_music21(part).meter_map == MeterMap("3/4")


def test_from_music21_accepts_a_plain_stream() -> None:
    music21 = pytest.importorskip("music21")
    stream = music21.stream.Stream()
    stream.append(music21.note.Note("C4", quarterLength=4))
    assert _voices(from_music21(stream)) == [(Voice("C4w"),)]


# ---------------------------------------------------------------- token matching


def test_match_notes_with_nothing_to_match() -> None:
    assert match_notes([], []) == (
        [],
        {
            "matched": 0,
            "matched_onset_pitch": 0,
            "unmatched_rows": 0,
            "unmatched_tokens": 0,
            "ambiguous": 0,
        },
    )
    matches, counts = match_notes([{"onset_s": 0, "offset_s": 1, "midi": 60}], [])
    assert matches == [None]
    assert counts["unmatched_rows"] == 1


def test_match_notes_tie_continuation_takes_the_head_token() -> None:
    held = {"midi_onset_s": 0.0, "midi_offset_s": 2.0, "midi": 60}
    rows = [
        {"onset_s": 0.0, "offset_s": 1.0, **held},
        {"onset_s": 1.0, "offset_s": 2.0, "tie_continuation": 1, **held},
        {"onset_s": 2.0, "offset_s": 3.0, "midi": 62},
    ]
    tokens = [TokenNote(0, 2000, 62, 1000), TokenNote(1, 0, 60, 2000)]
    matches, counts = match_notes(rows, tokens)
    assert matches == [1, 1, 0]
    assert counts["unmatched_tokens"] == 0
    assert counts["ambiguous"] == 0


def test_match_notes_unisons_use_each_token_once() -> None:
    rows = [{"onset_s": 0.0, "offset_s": 1.0, "midi": 60}] * 2
    tokens = [TokenNote(0, 0, 60, 1000), TokenNote(1, 0, 60, 1000)]
    matches, counts = match_notes(rows, tokens)
    assert sorted(m for m in matches if m is not None) == [0, 1]
    assert counts["ambiguous"] == 1
    assert counts["unmatched_tokens"] == 0


# ---------------------------------------------------------------- audit 4 fix regressions


def test_delete_out_of_range_names_the_index() -> None:
    with pytest.raises(IndexError, match="index 3 is out of range for a voice of 1 events"):
        Voice("C4q").delete(3)
    with pytest.raises(IndexError, match="index -2"):
        Voice("C4q").delete(-2)


def test_merge_rests_keeps_a_fermata_at_the_end_of_the_joined_rest() -> None:
    assert Voice("rq rq^ rq").merge_rests() == Voice("rh^ rq")
    assert Voice("rq rq rq^").merge_rests() == Voice("rh.^")


def test_bars_reject_negative_numbers_and_clamp_reversed_spans() -> None:
    s = Score(["C4w D4w"])
    with pytest.raises(ValueError, match="first must be a bar number"):
        s.bars(-1)
    with pytest.raises(ValueError, match="last must be a bar number"):
        s.bars(1, -1)
    assert s.bars(2, 1).duration == Duration(0)
    assert s.bars(2, 9).parts[0].voices == (Voice("D4w"),)


def test_join_keeps_key_changes_of_the_second_score() -> None:
    b = Score(["D4w E4w"], key=KeyMap("D major", changes={Offset(1): Key("A major")}))
    joined = Score(["C4w"]) + b
    assert joined.key_map == KeyMap("D major", changes={Offset(2): Key("A major")})
    assert (Score(["C4w"], key="C major") + Score(["D4w"])).key_map == KeyMap("C major")


def test_short_pickup_is_padded_with_a_rest() -> None:
    s = Score(["C4e"], meter=MeterMap("4/4", pickup=Duration(1, 4)))
    (bar,) = s.measures()
    assert bar.is_pickup
    assert [ne.event.is_rest for ne in bar.voices[0]] == [False, True]
    assert Score([Voice([])], meter=MeterMap("4/4", pickup=Duration(1, 4))).measures() == ()


def test_musicxml_fermata_rest_in_one_bar_and_before_another_rest() -> None:
    assert to_musicxml(Score(["C4h rh^ rw"])).count("<fermata") == 1
    assert to_musicxml(Score(["rw^ rw^"])).count("<fermata") == 2


def test_musicxml_empty_score_measure_is_a_whole_bar_rest() -> None:
    root = _xml_root(Score([Voice([])], meter="3/8"))
    (measure,) = root.iter("measure")
    assert measure.find("note/rest").get("measure") == "yes"  # type: ignore[union-attr]
    assert measure.findtext("attributes/divisions") == "2"
    assert measure.findtext("note/duration") == "3"


def test_musicxml_drops_control_characters_in_names_and_lyrics() -> None:
    s = Score([Part([Voice([Note("C4", "w", lyric="la\x00")])], name="S\x02op")], title="a\x01b")
    root = _xml_root(s)
    assert root.findtext("work/work-title") == "ab"
    assert root.findtext("part-list/score-part/part-name") == "Sop"
    assert root.findtext("part/measure/note/lyric/text") == "la"


def test_midi_module_declares_its_public_names() -> None:
    assert midi_module.__all__ == ["read_score", "to_midi"]
