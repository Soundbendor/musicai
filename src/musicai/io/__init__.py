"""Input and output: MusicXML export, music21 conversion and the chorale corpus, rendering.

MusicXML export is built in. Everything else wraps an optional package and imports it only
when called:

==============================================  ===========  ======================
Function                                        Needs        Extra
==============================================  ===========  ======================
:func:`to_musicxml`                             nothing
:func:`from_music21`, :func:`to_music21`        music21      ``musicai[io]``
:func:`load_chorale`, :func:`chorales`          music21      ``musicai[io]``
:func:`read_score`, :func:`to_midi`             music21      ``musicai[io]``
:func:`read_dcml_table`, :func:`attach`         nothing      DCML TSV tables
:func:`write_attached`                          nothing      DCML TSV tables
:func:`to_svg`                                  Verovio      ``musicai[render]``
:func:`~musicai.io.dcml_export.render_audio`    FluidSynth   none (a program)
:mod:`musicai.io.ariatokens`                    ariautils    none (see below)
==============================================  ===========  ======================

ariautils is not on PyPI and has no extra here: install it from the aria-utils GitHub
repository. Only :func:`musicai.io.ariatokens.tokenize_notes` calls it.
FluidSynth is a program, not a Python package: install it and a SoundFont yourself.

For example:

>>> from musicai.score import Score
>>> from musicai.io import to_musicxml
>>> to_musicxml(Score(["C4w"])).count("<note>")
1
"""

from musicai.io.dcml import attach, write_attached
from musicai.io.dcml import read_table as read_dcml_table
from musicai.io.midi import read_score, to_midi
from musicai.io.music21 import chorales, from_music21, load_chorale, to_music21
from musicai.io.musicxml import to_musicxml
from musicai.io.render import to_svg

__all__ = [
    "attach",
    "chorales",
    "from_music21",
    "load_chorale",
    "read_dcml_table",
    "read_score",
    "to_midi",
    "to_music21",
    "to_musicxml",
    "to_svg",
    "write_attached",
]
