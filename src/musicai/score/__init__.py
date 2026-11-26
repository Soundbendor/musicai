"""Scores as immutable values: events, voices, textures, parts and scores (milestone M2).

A :class:`Voice` is a sequence of events whose offsets are derived from their durations.
Voices combine with the same algebra as the theory layer: ``v + Interval`` transposes,
``v1 + v2`` concatenates, ``v1 | v2`` stacks into a :class:`Texture` and ``v * k`` scales
durations. A :class:`Score` adds named parts, a meter map, a key map and metadata, and
derives measures and verticalities on demand.

For example:

>>> from musicai.score import Voice, Score
>>> from musicai.theory import Interval
>>> melody = Voice("C4q D4q E4h")
>>> canon = melody.repeat(2) | (Voice("rh") + melody + Interval("-P8"))
>>> [str(v) for v in canon]
['C4q D4q E4h C4q D4q E4h', 'rh C3q D3q E3h']
>>> Score(canon, meter="4/4").bar_count
2
"""

from musicai.score.events import Articulation, ChordEvent, Event, Note, Rest
from musicai.score.notation import Measure, NotatedEvent, Tie
from musicai.score.ranges import ALTO, BASS, SATB, SOPRANO, TENOR, VoiceRange
from musicai.score.score import Part, Score, ScoreBuilder
from musicai.score.texture import Texture
from musicai.score.verticality import Verticality
from musicai.score.voice import Voice, VoiceBuilder

__all__ = [
    "ALTO",
    "BASS",
    "SATB",
    "SOPRANO",
    "TENOR",
    "Articulation",
    "ChordEvent",
    "Event",
    "Measure",
    "NotatedEvent",
    "Note",
    "Part",
    "Rest",
    "Score",
    "ScoreBuilder",
    "Texture",
    "Tie",
    "Verticality",
    "Voice",
    "VoiceBuilder",
    "VoiceRange",
]
