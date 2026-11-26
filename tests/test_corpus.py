"""Round trips over the 371 Bach chorales in the music21 corpus (milestone M2's criterion).

Slow (a few minutes), so it runs only with ``MUSICAI_CORPUS=1``:

    MUSICAI_CORPUS=1 pytest tests/test_corpus.py -n auto
"""

import os
from fractions import Fraction
from typing import Any

import pytest

music21 = pytest.importorskip("music21")

from musicai.io import chorales, from_music21, load_chorale  # noqa: E402
from musicai.theory import Offset, Pitch  # noqa: E402

pytestmark = pytest.mark.skipif(
    os.environ.get("MUSICAI_CORPUS") != "1", reason="set MUSICAI_CORPUS=1 to run corpus tests"
)

NAMES = chorales() if os.environ.get("MUSICAI_CORPUS") == "1" else []


def _part_onsets(m21part: Any) -> list[tuple[Fraction, tuple[Pitch, ...]]]:
    """Attacks of a part, voice by voice when its measures hold several voices."""
    has_voices = any(m.voices for m in m21part.getElementsByClass("Measure"))
    streams = list(m21part.voicesToParts()) if has_voices else [m21part]
    return sorted(x for st in streams for x in _onsets(st))


def _onsets(m21part: Any) -> list[tuple[Fraction, tuple[Pitch, ...]]]:
    """Attacks of a music21 part as (offset in whole notes, pitches), merging real ties.

    A note continues a tie only if it is marked stop/continue *and* directly follows a note
    with the same pitches marked start/continue (the corpus has a few stray tie stops).
    """
    out = []
    prev = None
    for n in sorted(m21part.flatten().notes, key=lambda x: x.offset):
        if n.duration.quarterLength == 0:
            continue
        pitches = tuple(sorted(Pitch(p.nameWithOctave.replace("-", "b")) for p in n.pitches))
        start = Fraction(n.offset)
        continues = (
            prev is not None
            and n.tie is not None
            and n.tie.type in ("stop", "continue")
            and prev[0] == pitches
            and prev[1] == start
            and prev[2]
        )
        if not continues:
            out.append((start / 4, pitches))
        tied_on = n.tie is not None and n.tie.type in ("start", "continue")
        prev = (pitches, start + Fraction(n.duration.quarterLength), tied_on)
    return sorted(out)


@pytest.mark.parametrize("name", NAMES)
def test_chorale_round_trip(name: str) -> None:
    original = music21.corpus.parse(name)
    score = load_chorale(name)
    # 1. Faithful import: every attack in music21 is an attack in MusicAI, same pitches.
    for m21part, part in zip(original.parts, score.parts, strict=True):
        ours = sorted(
            (o.value, tuple(sorted(e.pitches)))
            for voice in part.voices
            for o, e in voice.timed()
            if not e.is_rest
        )
        assert ours == _part_onsets(m21part), part.name
    # Trailing rests are implied (measures pad to the end), so the score ends with its last note.
    last_note = max(
        Fraction(n.getOffsetInHierarchy(original)) + Fraction(n.duration.quarterLength)
        for n in original.recurse().notes
    )
    assert score.duration.value == last_note / 4
    # 2. Export and re-import give the same score.
    again = from_music21(
        music21.converter.parse(score.to_musicxml(), format="musicxml"), title=score.title
    )
    assert again.parts == score.parts
    assert again.meter_map == score.meter_map
    assert again.key_map == score.key_map
    # 3. Measures cover the score exactly.
    measures = score.measures()
    assert sum((m.duration for m in measures), start=measures[0].duration * 0) == score.duration
    assert measures[0].offset == Offset(0)
