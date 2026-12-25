# Input and output (`musicai.io`)

```{eval-rst}
.. automodule:: musicai.io
   :no-members:

.. currentmodule:: musicai.io

MusicXML
--------

.. autosummary::
   :toctree: generated

   to_musicxml

music21 and the Bach chorales
-----------------------------

.. autosummary::
   :toctree: generated

   from_music21
   to_music21
   load_chorale
   chorales

MIDI and other score files
--------------------------

.. autosummary::
   :toctree: generated

   read_score
   to_midi

DCML tables
-----------

.. autosummary::
   :toctree: generated

   read_dcml_table
   attach
   write_attached

The playing order (repeats and voltas unrolled) and the score marks come from
``musicai.io.dcml``:

.. currentmodule:: musicai.io.dcml

.. autosummary::
   :toctree: generated

   unroll
   read_score_marks
   AttachedNote

.. currentmodule:: musicai.io

Rendering
---------

.. autosummary::
   :toctree: generated

   to_svg

DCML export
-----------

.. automodule:: musicai.io.dcml_export
   :no-members:

.. currentmodule:: musicai.io.dcml_export

.. autosummary::
   :toctree: generated

   timed_notes
   spans
   frames
   seconds_map
   seconds
   midi_schedule
   midi_times
   read_tempo_map
   ramp_tempo_map
   read_text_spans
   tempo_for_piece
   read_tremolos
   tie_heads
   write_tsv
   write_midi
   render_audio
   write_manifest

.. data:: GRACE_QUARTERS

   ``Fraction(1, 16)``: the length in quarter notes of a grace note in the MIDI output.

.. data:: APPOGGIATURA_FRACTION

   ``Fraction(1, 2)``: the share of its principal note's value that an appoggiatura takes. It
   sounds on the beat, and the principal note starts late.

.. data:: APPOGGIATURA_DOTTED_FRACTION

   ``Fraction(2, 3)``: the share an appoggiatura takes of a dotted principal note.

.. data:: COULE_ON_BEAT_CORPORA

   ``("couperin_clavecin", "couperin_concerts")``: the DCML corpora in which a coulé sounds on
   the beat.

.. data:: TREMOLO_MODES

   ``("off", "repeat")``: the values of ``write_midi(tremolo=...)``. ``"off"`` writes each note
   once (the default). ``"repeat"`` writes single-note tremolos as repeated notes.

.. data:: GRACE_LEAD

   ``Fraction(1, 8)``: how far before its principal note, in quarter notes, a grace note starts.

.. data:: TREMOLO_STEP

   The repeat length in quarter notes of a single-note tremolo, by its written value
   (``"8"``, ``"16"``, ``"32"``, ``"64"``).

.. data:: GRADUAL_TEXT

   The text-line columns that mark a gradual tempo change, each with its direction
   (``"accel"`` or ``"rit"``).

.. data:: RAMP_LIMIT

   ``2.0``: the largest factor by which a ramp may change the tempo, in either direction.

.. data:: RAMP_REACH_QB

   ``Fraction(4)``: a ramp must reach a printed tempo marking within this many quarter notes after
   its text ends.

.. data:: RAMP_STEPS

   ``8``: the number of steps that approximate a linear ramp in the tempo map.

.. data:: RAMP_FALLBACK

   The factor of its starting tempo at which a ramp ends when no printed marking follows:
   ``1.2`` for ``"accel"`` and ``0.8`` for ``"rit"``.

.. data:: LIMITS

   Sentences that state what the export does and does not realize. :func:`write_manifest` copies
   them into the manifest.

Token matching
--------------

.. automodule:: musicai.io.ariatokens
   :no-members:

.. currentmodule:: musicai.io.ariatokens

.. autosummary::
   :toctree: generated

   tokenize_notes
   match_notes
   TokenNote
```
