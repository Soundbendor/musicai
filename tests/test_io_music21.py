"""Tests for the music21 adapter and Verovio rendering (skipped without the packages)."""

from fractions import Fraction

import pytest

from musicai.score import Articulation, ChordEvent, Note, Part, Rest, Score, Voice
from musicai.theory import Duration, Key, KeyMap, MeterMap, Mode, Offset

music21 = pytest.importorskip("music21")

from musicai.io import chorales, from_music21, load_chorale, to_music21  # noqa: E402


def _round_trip(score: Score) -> Score:
    return from_music21(to_music21(score), title=score.title)


def test_round_trip_of_built_score() -> None:
    s = Score(
        [
            Part(
                [
                    Voice(
                        [
                            Note("C5", "q", articulations=[Articulation.STACCATO], lyric="La"),
                            Note("D5", "h."),
                            Note("Ed5", "e"),
                            Rest("e"),
                            ChordEvent("C4 E4 G4", "h", fermata=True),
                            Note("B4", "w"),
                        ]
                    )
                ],
                name="Top",
            ),
            Part("C3w C3w C3h", name="Bottom"),
        ],
        meter=MeterMap("4/4", changes={3: "2/4"}),
        key="F major",
        title="Built",
    )
    again = _round_trip(s)
    assert again.parts == s.parts
    assert again.meter_map == s.meter_map
    assert again.key_map == s.key_map
    assert again.title == "Built"


def test_round_trip_pickup_tuplets_and_voices() -> None:
    s = Score(
        [Part(["G4q C5q(3:2) D5q(3:2) E5q(3:2) F5h", "G4q E4w"], name="Piano")],
        pickup=Duration(1, 4),
        key=KeyMap("C major", changes={Offset(5, 4): "G major"}),
    )
    again = _round_trip(s)
    assert again.parts == s.parts
    assert again.meter_map == s.meter_map
    assert again.key == Key("C major")


def test_from_music21_part_and_mode_inference() -> None:
    stream = music21.converter.parse("tinyNotation: 4/4 d4 e f g a1 d1", makeNotation=True)
    stream.insert(0, music21.key.KeySignature(0))
    s = from_music21(stream)
    assert s.key == Key("D", Mode.DORIAN)  # ends on D with no sharps or flats
    assert s.parts[0].voice.pitches[0].name == "D4"


def test_grace_notes_are_dropped() -> None:
    m = music21.stream.Measure()
    m.append(music21.note.Note("C4", quarterLength=4))
    g = music21.note.Note("D4").getGrace()
    m.insert(0, g)
    p = music21.stream.Part([m])
    assert from_music21(p).voices[0] == Voice("C4w")


def test_ties_merge_into_one_note() -> None:
    p = music21.stream.Part()
    a = music21.note.Note("C4", quarterLength=2)
    a.tie = music21.tie.Tie("start")
    b = music21.note.Note("C4", quarterLength=1)
    b.tie = music21.tie.Tie("stop")
    p.append([a, b])
    assert from_music21(p).voices[0] == Voice("C4h.")


def test_chorales_corpus() -> None:
    names = chorales()
    assert len(names) == 371
    s = load_chorale(1)
    assert s.metadata["source"] == names[0]
    assert [p.name for p in s.parts] == ["Soprano", "Alto", "Tenor", "Bass"]
    assert s.key == Key("G major")
    assert s.meter_map.pickup == Duration(1, 4)
    assert load_chorale(names[0].split("/")[1]) == s
    with pytest.raises(ValueError, match="Riemenschneider"):
        load_chorale(0)


def test_chorale_verticalities_are_four_part() -> None:
    s = load_chorale(1)
    vs = s.verticalities()
    assert all(len(v.pitches) == 4 for v in vs)
    assert vs[0].chord is not None
    assert vs[0].chord.root is not None
    assert sum((v.duration.value for v in vs), Fraction(0)) == s.duration.value


def test_to_svg() -> None:
    pytest.importorskip("verovio")
    pages = Score(["C4q D4q E4h"], title="SVG").to_svg()
    assert len(pages) == 1
    assert "<svg" in pages[0]


def test_to_svg_in_other_threads() -> None:
    # Verovio sets its font path for the importing thread only (found by a Streamlit app).
    pytest.importorskip("verovio")
    import threading  # noqa: PLC0415

    out: list[str] = []
    for _ in range(2):
        t = threading.Thread(target=lambda: out.extend(Score(["C4w"]).to_svg()))
        t.start()
        t.join()
    out.extend(Score(["C4w"]).to_svg())
    assert len(out) == 3
    assert all("<svg" in p for p in out)
