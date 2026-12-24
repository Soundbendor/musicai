"""Read scores from files and write them as Standard MIDI Files, through music21.

Reading accepts anything music21 can parse (MusicXML, MIDI, Humdrum/kern, ABC, MuseData).
Writing goes ``Score`` -> MusicXML -> music21 -> MIDI, so the MIDI file has the rhythms and
pitches of the score's notation (the same path the MusicXML round trip uses). Synthesis to audio
is not included.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from musicai.io.music21 import _require, from_music21, to_music21

if TYPE_CHECKING:
    from musicai.score import Score

__all__ = ["read_score", "to_midi"]


def read_score(path: str | Path, *, title: str | None = None) -> Score:
    """Read a score file into a :class:`~musicai.score.Score`.

    Parameters
    ----------
    path : str or Path
        A file music21 can parse, such as ``.musicxml``, ``.mid``, ``.krn`` or ``.abc``.
    title : str, optional
        The score title. Defaults to the title music21 finds in the file.

    Returns
    -------
    Score
        The score as read by music21.

    Raises
    ------
    ImportError
        If music21 is not installed.

    Examples
    --------
    >>> score = read_score("tune.mid")          # doctest: +SKIP
    >>> len(score.parts)                        # doctest: +SKIP
    1
    """
    music21 = _require()
    m21score = music21.converter.parse(str(path))
    return from_music21(m21score, title=title)


def to_midi(score: Score, path: str | Path) -> Path:
    """Write a score as a Standard MIDI File.

    Parameters
    ----------
    score : Score
        The score to write.
    path : str or Path
        The output file, usually ending in ``.mid``.

    Returns
    -------
    Path
        The path written.

    Raises
    ------
    ImportError
        If music21 is not installed.

    Examples
    --------
    >>> import tempfile, pathlib
    >>> from musicai.score import Score
    >>> out = pathlib.Path(tempfile.mkdtemp()) / "c.mid"   # doctest: +SKIP
    >>> to_midi(Score(["C4w"]), out).read_bytes()[:4]      # doctest: +SKIP
    b'MThd'
    """
    out = Path(path)
    to_music21(score).write("midi", fp=str(out))
    return out
