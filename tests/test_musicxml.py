"""Tests for the built-in MusicXML writer."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from musicai.io import to_musicxml
from musicai.score import Articulation, Note, Part, Score, Voice
from musicai.theory import Duration, KeyMap, MeterMap, Offset


def _xml(score: Score) -> ET.Element:
    text = to_musicxml(score)
    assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE score-partwise')
    return ET.fromstring(text.split("\n", 2)[2])


def _notes(root: ET.Element, part: int = 0) -> list[ET.Element]:
    return root.findall("part")[part].findall(".//note")


def test_header_and_parts() -> None:
    s = Score(
        [Part("C5w", name="Soprano", abbreviation="S."), Part("C3w", name="Bass")],
        title="T",
        composer="C",
        metadata={"source": "here"},
    )
    root = _xml(s)
    assert root.get("version") == "4.0"
    assert root.findtext("work/work-title") == "T"
    assert root.findtext("identification/creator[@type='composer']") == "C"
    assert (
        root.findtext("identification/miscellaneous/miscellaneous-field[@name='source']") == "here"
    )
    assert [sp.findtext("part-name") for sp in root.iter("score-part")] == ["Soprano", "Bass"]
    assert root.find("part-list/score-part/part-abbreviation").text == "S."  # type: ignore[union-attr]


def test_clefs_by_range() -> None:
    s = Score(["C5w", "C4w", "C3w"])
    clefs = [
        (p.findtext(".//clef/sign"), p.findtext(".//clef/clef-octave-change"))
        for p in _xml(s).findall("part")
    ]
    assert clefs == [("G", None), ("G", "-1"), ("F", None)]


def test_attributes_on_change_only() -> None:
    s = Score(
        ["C4w D4w E4h. F4h."],
        meter=MeterMap("4/4", changes={3: "3/4"}),
        key=KeyMap("C major", changes={Offset(1): "G major"}),
    )
    measures = _xml(s).findall("part/measure")
    assert [m.findtext("attributes/time/beats") for m in measures] == ["4", None, "3", None]
    assert [m.findtext("attributes/key/fifths") for m in measures] == ["0", "1", None, None]
    assert measures[0].findtext("attributes/divisions") == "1"
    assert measures[-1].findtext("barline/bar-style") == "light-heavy"


def test_pickup_measure_is_implicit() -> None:
    s = Score(["G4q C5w"], pickup=Duration(1, 4))
    m = _xml(s).findall("part/measure")
    assert m[0].get("number") == "0"
    assert m[0].get("implicit") == "yes"
    assert m[1].get("implicit") is None


def test_ties_across_bar_lines() -> None:
    root = _xml(Score(["C4h. D4h. E4h"]))
    ties = [[t.get("type") for t in n.findall("tie")] for n in _notes(root)]
    assert ties == [[], ["start"], ["stop"], []]
    tied = [[t.get("type") for t in n.findall("notations/tied")] for n in _notes(root)]
    assert tied == ties


def test_accidentals_follow_key_and_bar() -> None:
    s = Score(["F#4q F#4q F4q F4q Bb4q B4q Bb4q rq"], key="G major")
    shown = [n.findtext("accidental") for n in _notes(_xml(s))]
    assert shown == [None, None, "natural", None, "flat", "natural", "flat", None]


def test_accidentals_reset_each_bar_and_octave() -> None:
    s = Score(["C#4h C#5h C#4w"])
    shown = [n.findtext("accidental") for n in _notes(_xml(s))]
    assert shown == ["sharp", "sharp", "sharp"]


def test_microtones() -> None:
    notes = _notes(_xml(Score(["Ed4q F+4q Bdb4h"])))
    assert [n.findtext("pitch/alter") for n in notes] == ["-0.5", "0.5", "-1.5"]
    assert [n.findtext("accidental") for n in notes] == [
        "quarter-flat",
        "quarter-sharp",
        "three-quarters-flat",
    ]


def test_chords_rests_and_whole_bar_rests() -> None:
    root = _xml(Score(["<C4 E4 G4>h rh rw"]))
    notes = _notes(root)
    assert [n.find("chord") is not None for n in notes[:3]] == [False, True, True]
    assert notes[3].find("rest") is not None
    assert notes[3].find("rest").get("measure") is None  # type: ignore[union-attr]
    assert notes[4].find("rest").get("measure") == "yes"  # type: ignore[union-attr]


def test_beams() -> None:
    notes = _notes(_xml(Score(["C4e D4e E4s F4s G4e A4q B4e C5e rq"])))
    beams = [[(b.get("number"), b.text) for b in n.findall("beam")] for n in notes]
    assert beams[:5] == [
        [("1", "begin")],
        [("1", "end")],
        [("1", "begin"), ("2", "begin")],
        [("1", "continue"), ("2", "end")],
        [("1", "end")],
    ]
    assert beams[5] == []  # quarter
    assert beams[6:8] == [[("1", "begin")], [("1", "end")]]


def test_beam_hooks() -> None:
    notes = _notes(_xml(Score(["C4e. D4s rh."])))
    beams = [[(b.get("number"), b.text) for b in n.findall("beam")] for n in notes]
    assert beams[:2] == [[("1", "begin")], [("1", "end"), ("2", "backward hook")]]


def test_tuplets() -> None:
    notes = _notes(_xml(Score(["C4e(3:2) D4e(3:2) E4e(3:2) F4q(3:2) G4q(3:2) A4q(3:2) rq"])))
    mods = [n.findtext("time-modification/actual-notes") for n in notes]
    assert mods == ["3"] * 6 + [None]
    brackets = [[t.get("type") for t in n.findall("notations/tuplet")] for n in notes]
    assert brackets == [["start"], [], ["stop"], ["start"], [], ["stop"], []]


def test_marks_lyrics_and_fermata() -> None:
    v = Voice(
        [
            Note("C4", "w.", articulations=[Articulation.ACCENT], lyric="Herz-", fermata=True),
            Note("D4", "h", lyric="-lich-"),
            Note("E4", "w", lyric="-keit"),
            Note("F4", "w", lyric="Ja"),
        ]
    )
    notes = _notes(_xml(Score([v])))
    first, second = notes[0], notes[1]
    assert first.find("notations/articulations/accent") is not None
    assert first.find("notations/fermata") is None  # fermata goes on the last tied piece
    assert second.find("notations/fermata") is not None
    assert second.find("notations/articulations") is None
    assert (first.findtext("lyric/syllabic"), first.findtext("lyric/text")) == ("begin", "Herz")
    assert second.find("lyric") is None
    syl = [n.findtext("lyric/syllabic") for n in notes[2:]]
    assert syl == ["middle", "end", "single"]


def test_multiple_voices_use_backup() -> None:
    root = _xml(Score([Part(["C5w", "E4h G4h"])]))
    m = root.find("part/measure")
    assert m is not None
    tags = [c.tag for c in m if c.tag in ("note", "backup")]
    assert tags == ["note", "backup", "note", "note"]
    assert m.findtext("backup/duration") == "4"
    assert [n.findtext("voice") for n in m.findall("note")] == ["1", "2", "2"]


def test_divisions_cover_tuplets() -> None:
    root = _xml(Score(["C4e(3:2) D4e(3:2) E4e(3:2) F4s G4s A4e B4h"]))
    assert root.findtext("part/measure/attributes/divisions") == "12"
    durations = [int(n.findtext("duration") or 0) for n in _notes(root)]
    assert sum(durations) == 48


def test_write_to_file(tmp_path: Path) -> None:
    path = tmp_path / "x.musicxml"
    text = Score(["C4w"]).to_musicxml(path)
    assert path.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("meter", ["6/8", "3+2+2/8", "2/2", "12/8"])
def test_other_meters_write(meter: str) -> None:
    s = Score(["C5e D5e E5e F5e G5e A5e B5e C6e D6e E6e F6e G6e"], meter=meter)
    assert _notes(_xml(s))
