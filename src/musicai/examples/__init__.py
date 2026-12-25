"""Built-in examples: Bach chorales, a trained style model, motifs and corruptions.

Everything here works without music21 or the network, so demos, tutorials and tests can
start from real music at once.

* :func:`chorales` and :func:`chorale`: the ten four-voice Bach chorales the experiments
  hold out (none of them trained the bundled models), stored in the package.
* :func:`bach_style` and :func:`bits`: an n-gram :class:`~musicai.fitness.StyleModel`
  fitted on the other 321 chorales, for "how Bach-like is this?" (with
  :func:`~musicai.evo.bach_prior`, the numeral prior from the same chorales).
* :func:`archive`: precomputed MAP-Elites archives (many different good harmonizations
  of one melody, by harmonic rhythm and motion), too slow to compute live.
* :func:`motifs`: short, well-known motifs for genetic programming and the algebra.
* :func:`corrupt`: Bach with its lower voices damaged in controlled ways, for "spot the
  real Bach" comparisons.
* :func:`to_dict` and :func:`from_dict`: the plain-data form the chorales are stored in.

A first look:

>>> from musicai.examples import bits, chorale, corrupt
>>> bach = chorale("bwv269")
>>> bach.title, len(bach.voices), str(bach.key)
('bwv269', 4, 'G major')
>>> bits(bach) < bits(corrupt(bach, "random"))
True
"""

from __future__ import annotations

import functools
import gzip
import json
import math
import random
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from importlib import resources
from typing import Any

from musicai.fitness import Context, StyleModel
from musicai.score import Note, Part, Score, Voice
from musicai.score.ranges import SATB
from musicai.theory import (
    Duration,
    Interval,
    Key,
    KeyMap,
    Meter,
    MeterMap,
    Offset,
    Pitch,
    TimeSignature,
    TimeSymbol,
)

__all__ = [
    "CORRUPTIONS",
    "Elite",
    "archive",
    "archives",
    "bach_style",
    "bits",
    "chorale",
    "chorales",
    "corrupt",
    "from_dict",
    "motifs",
    "to_dict",
]

FORMAT = "musicai-score"
# The kinds of damage corrupt() can do, roughly from mildest to worst.
CORRUPTIONS = ("bass-octave", "alto-step", "chord-tone", "random")


# --- plain-data scores ------------------------------------------------------------------


def _meter_out(m: Meter) -> list[Any]:
    """[signature, symbol, beat groups]: ``str(m)`` alone loses common time and groups."""
    _, (ts, groups) = m.__reduce__()
    return [str(ts), ts.symbol.name, list(groups)]


def _meter_in(x: str | list[Any]) -> Meter:
    if isinstance(x, str):
        return Meter(x)
    text, symbol, groups = x
    parsed = TimeSignature.parse(text)
    ts = TimeSignature(parsed.parts, parsed.denominator, TimeSymbol[symbol])
    return Meter(ts, groups=tuple(groups))


def to_dict(score: Score) -> dict[str, Any]:
    """Return a score as plain data (JSON-ready): parts as voice strings, meter, keys.

    Notes, rests, chords, durations and fermatas are kept; lyrics and articulations are
    not. :func:`from_dict` reads it back.

    Parameters
    ----------
    score : Score
        The score.

    Returns
    -------
    dict
        Plain data: strings, numbers, lists and dicts only.

    Examples
    --------
    >>> s = Score(["C5h^ B4h", "E4h D4h"], meter="2/2", key="C major", title="x")
    >>> to_dict(s)["parts"]
    [{'name': None, 'abbreviation': None, 'voices': ['C5h^ B4h']}, {'name': None, \
'abbreviation': None, 'voices': ['E4h D4h']}]
    >>> from_dict(to_dict(s)) == s
    True
    """
    mm = score.meter_map
    km = score.key_map
    return {
        "format": FORMAT,
        "version": 1,
        "title": score.title,
        "composer": score.composer,
        "metadata": dict(score.metadata),
        "meter": _meter_out(mm.meter_at(1)),
        "pickup": str(mm.pickup.value),
        "meter_changes": {str(bar): _meter_out(m) for bar, m in mm.changes},
        "key": None if km is None else str(km.key),
        "key_changes": [] if km is None else [[str(o.value), str(k)] for o, k in km.changes],
        "parts": [
            {
                "name": p.name,
                "abbreviation": p.abbreviation,
                "voices": [str(v) for v in p.voices],
            }
            for p in score.parts
        ],
    }


def from_dict(d: Mapping[str, Any]) -> Score:
    """Build a score from :func:`to_dict`'s plain data.

    Parameters
    ----------
    d : mapping
        What :func:`to_dict` returned (or the same data read back from JSON).

    Returns
    -------
    Score
        The score.

    Raises
    ------
    ValueError
        If ``d`` is not in this format.

    Examples
    --------
    >>> s = Score(["C5h^ B4h", "E4h D4h"], meter="2/2", key="C major", title="x")
    >>> from_dict(to_dict(s)) == s
    True
    """
    if d.get("format") != FORMAT:
        msg = f"not a {FORMAT!r} dict (format {d.get('format')!r})"
        raise ValueError(msg)
    meter = MeterMap(
        _meter_in(d["meter"]),
        pickup=Duration(Fraction(d.get("pickup", "0"))),
        changes={int(b): _meter_in(m) for b, m in d.get("meter_changes", {}).items()},
    )
    key = (
        None
        if d.get("key") is None
        else KeyMap(
            d["key"],
            changes={Offset(Fraction(o)): k for o, k in d.get("key_changes", [])},
        )
    )
    parts = [
        Part(p["voices"], name=p.get("name"), abbreviation=p.get("abbreviation"))
        for p in d["parts"]
    ]
    return Score(
        parts,
        meter=meter,
        key=key,
        title=d.get("title"),
        composer=d.get("composer"),
        metadata=d.get("metadata") or None,
    )


# --- bundled data -----------------------------------------------------------------------


def _data(name: str) -> bytes:
    return resources.files("musicai.examples").joinpath("data", name).read_bytes()


@functools.cache
def _chorale_dicts() -> dict[str, dict[str, Any]]:
    data: dict[str, dict[str, Any]] = json.loads(_data("chorales.json"))
    return data


@functools.cache
def _style_dict() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(gzip.decompress(_data("bach_style.json.gz")))
    return data


def chorales() -> tuple[str, ...]:
    """Return the names of the bundled Bach chorales (BWV numbers).

    These are the ten chorales every MusicAI experiment holds out, so :func:`bach_style`
    and :func:`~musicai.evo.bach_prior` never saw them.

    Returns
    -------
    tuple of str
        Names for :func:`chorale`, such as ``"bwv269"``.

    Examples
    --------
    >>> len(chorales()), chorales()[0]
    (10, 'bwv153.1')
    """
    return tuple(_chorale_dicts())


def chorale(name: str) -> Score:
    """Return a bundled Bach chorale (soprano, alto, tenor, bass), no music21 needed.

    Parameters
    ----------
    name : str
        A name from :func:`chorales`, with or without the ``bach/`` prefix.

    Returns
    -------
    Score
        The chorale, a new object on every call.

    Raises
    ------
    KeyError
        If the chorale is not bundled.

    Examples
    --------
    >>> s = chorale("bach/bwv269")
    >>> str(s.meter_map.meter_at(1)), s.meter_map.pickup == Duration(1, 4)
    ('3/4', True)
    """
    key = name.removeprefix("bach/")
    found = _chorale_dicts().get(key)
    if found is None:
        msg = f"no bundled chorale {name!r}; choose from {', '.join(chorales())}"
        raise KeyError(msg)
    return from_dict(found)


def bach_style() -> StyleModel:
    """Return the n-gram style model fitted on Bach's chorales.

    Fitted with :meth:`~musicai.fitness.StyleModel.fit` (the default viewpoints, order 3,
    five folds for the violation thresholds) on the 321 four-voice chorales of the music21
    corpus outside :func:`chorales`. :func:`bits` gives mean
    surprisal (lower is more Bach-like), and :meth:`~musicai.fitness.StyleModel.rules`
    turns the model into located fitness rules.

    Returns
    -------
    StyleModel
        A new model (changing it does not affect later calls).

    Examples
    --------
    >>> model = bach_style()
    >>> model is bach_style()
    False
    >>> 2 < bits(chorale("bwv269"), model) < 5
    True
    """
    return StyleModel.from_dict(_style_dict())


def bits(score: Score | Context, style: StyleModel | None = None) -> float:
    """Return how surprising a score is to a style model, in mean bits per token.

    The mean over the model's viewpoints of :meth:`~musicai.fitness.StyleModel.cross_entropy`
    (the measure the experiments and :func:`musicai.evo.pymoo.surprisal` use). Lower is
    more like the music the model learned; Bach's own held-out chorales score about 3.4
    under :func:`bach_style`.

    Parameters
    ----------
    score : Score or Context
        The music to judge.
    style : StyleModel, optional
        The judge; :func:`bach_style` by default.

    Returns
    -------
    float
        Mean bits per token (``nan`` if the score gives no tokens).

    Examples
    --------
    >>> bach = chorale("bwv269")
    >>> 2 < bits(bach) < 5
    True
    """
    model = style if style is not None else _cached_style()
    x = [v for v in model.cross_entropy(score).values() if not math.isnan(v)]
    return sum(x) / len(x) if x else float("nan")


@functools.cache
def _cached_style() -> StyleModel:
    return bach_style()


@dataclass(frozen=True)
class Elite:
    """One cell of a precomputed MAP-Elites archive (see :func:`archive`).

    Parameters
    ----------
    cell : tuple of int
        The grid cell (harmonic-rhythm bin, motion bin).
    descriptors : dict of str to float
        The measured descriptors (``harmonic-rhythm``: share of changes of harmony;
        ``motion``: mean move of the lower voices, in semitones).
    fitness : float
        Chorale-rule fitness (:func:`~musicai.fitness.chorale_rules`, 1 is perfect).
    violations : int
        Located rule violations.
    numerals : tuple of str
        The chord chosen under each melody note (``"="`` holds the previous one).
    score : Score
        The harmonization.

    Examples
    --------
    >>> elite = archive("bwv269")[0]
    >>> len(elite.cell), 0 <= elite.fitness <= 1
    (2, True)
    """

    cell: tuple[int, ...]
    descriptors: dict[str, float]
    fitness: float
    violations: int
    numerals: tuple[str, ...]
    score: Score


@functools.cache
def _archive_dicts() -> dict[str, dict[str, Any]]:
    data: dict[str, dict[str, Any]] = json.loads(gzip.decompress(_data("archives.json.gz")))
    return data


def archives() -> tuple[str, ...]:
    """Return the chorales that have a precomputed archive (see :func:`archive`).

    Returns
    -------
    tuple of str
        Names for :func:`archive`.

    Examples
    --------
    >>> archives()
    ('bwv269', 'bwv281')
    """
    return tuple(_archive_dicts())


def archive(name: str) -> list[Elite]:
    """Return a precomputed MAP-Elites archive of harmonizations of a bundled chorale.

    Each elite is the best harmonization found for its cell of an 8 x 8 grid over
    harmonic rhythm and lower-voice motion: :class:`~musicai.evo.qd.MapElites` with the
    chords-first genome (:class:`~musicai.evo.ProgressionVoicing` with
    :func:`~musicai.evo.bach_prior`, harmonic initialization), the nineteen chorale rules,
    1,500 iterations of 20 (about ten minutes, so it is stored rather than run live).
    ``tools/build_examples.py`` records the exact settings.

    Parameters
    ----------
    name : str
        A name from :func:`archives`, with or without the ``bach/`` prefix.

    Returns
    -------
    list of Elite
        One per filled cell, in grid order.

    Raises
    ------
    KeyError
        If there is no archive for that chorale.

    Examples
    --------
    >>> elites = archive("bwv269")
    >>> len(elites) > 10, sorted(elites[0].descriptors)
    (True, ['harmonic-rhythm', 'motion'])
    """
    key = name.removeprefix("bach/")
    found = _archive_dicts().get(key)
    if found is None:
        msg = f"no archive for {name!r}; choose from {', '.join(archives())}"
        raise KeyError(msg)
    return [
        Elite(
            cell=tuple(c["cell"]),
            descriptors=dict(zip(found["descriptors"], c["descriptors"], strict=True)),
            fitness=c["fitness"],
            violations=c["violations"],
            numerals=tuple(c["numerals"]),
            score=from_dict(c["score"]),
        )
        for c in found["cells"]
    ]


def motifs() -> dict[str, tuple[Voice, Key]]:
    """Return short, well-known motifs with their keys, for GP and the algebra.

    Returns
    -------
    dict of str to (Voice, Key)
        Six motifs by name, each with the key its transformations should use.

    Examples
    --------
    >>> voice, key = motifs()["BACH"]
    >>> str(voice), str(key)
    ('Bb4q A4q C5q B4q', 'F major')
    """
    return {
        "BACH": (Voice("Bb4q A4q C5q B4q"), Key("F major")),
        "Beethoven 5": (Voice("re G4e G4e G4e Eb4h"), Key("C minor")),
        "Ode to Joy": (Voice("E4q E4q F4q G4q G4q F4q E4q D4q"), Key("C major")),
        "Frere Jacques": (Voice("C4q D4q E4q C4q"), Key("C major")),
        "Old Hundredth": (Voice("G4h G4q F#4q E4q D4q G4q A4q B4h"), Key("G major")),
        "Dies irae": (Voice("F4q E4q F4q D4q E4q C4q D4h"), Key("D dorian")),
    }


# --- corruptions ------------------------------------------------------------------------


def _midi_pitch(m: int) -> Pitch:
    names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    return Pitch(f"{names[m % 12]}{m // 12 - 1}")


def _map_notes(voice: Voice, f: Any) -> Voice:
    out = []
    offset = Offset(0)
    for e in voice.events:
        out.append(Note(f(e, offset), e.duration, fermata=e.fermata) if isinstance(e, Note) else e)
        offset = offset + e.duration
    return Voice(out)


def corrupt(score: Score, kind: str, *, seed: int = 0) -> Score:
    """Return a four-voice score with its lower voices damaged; the melody is kept.

    Every rhythm is kept, so only pitch choices differ from the original.

    Parameters
    ----------
    score : Score
        Four voices, soprano first (a chorale).
    kind : str
        One of ``CORRUPTIONS`` (mildest first): ``"bass-octave"`` (the bass an octave higher),
        ``"alto-step"`` (the alto a whole step higher), ``"chord-tone"`` (each lower note
        swapped for another pitch class sounding at that moment, near the old note: right
        harmony, wrong voicing) or ``"random"`` (each lower note a random pitch in its
        voice's range).
    seed : int
        Seeds the random choices of ``"chord-tone"`` and ``"random"``.

    Returns
    -------
    Score
        The damaged score, with ``metadata["corruption"]`` set to ``kind``.

    Raises
    ------
    ValueError
        If ``kind`` is unknown or the score does not have four voices.

    Examples
    --------
    >>> bach = chorale("bwv269")
    >>> bad = corrupt(bach, "alto-step")
    >>> bad.voices[0] == bach.voices[0], bad.voices[1] == bach.voices[1]
    (True, False)
    """
    if kind not in CORRUPTIONS:
        msg = f"unknown corruption {kind!r}; choose from {', '.join(CORRUPTIONS)}"
        raise ValueError(msg)
    if len(score.voices) != 4:
        msg = f"corrupt needs four voices, got {len(score.voices)}"
        raise ValueError(msg)
    rng = random.Random(seed)
    s, a, t, b = score.voices
    if kind == "bass-octave":
        lower = [a, t, _map_notes(b, lambda n, _: n.pitch + Interval("P8"))]
    elif kind == "alto-step":
        lower = [_map_notes(a, lambda n, _: n.pitch + Interval("M2")), t, b]
    elif kind == "random":
        lower = []
        for voice, rng_ in zip((a, t, b), SATB[1:], strict=True):
            lo, hi = int(rng_.low.semitones), int(rng_.high.semitones)
            lower.append(
                _map_notes(voice, lambda _n, _o, lo=lo, hi=hi: _midi_pitch(rng.randint(lo, hi)))
            )
    else:
        ctx = Context(score)
        sounding = [
            (v.offset, {p.pitch_class.value for p in ps if p is not None})
            for v, ps in zip(ctx.verticalities, ctx.pitches, strict=True)
        ]

        def other_tone(n: Note, at: Offset) -> Pitch:
            pcs = next((pc for o, pc in reversed(sounding) if o <= at), set())
            own = n.pitch.pitch_class.value
            pc = rng.choice(sorted(pcs - {own}) or [own])
            base = int(n.pitch.semitones)
            return _midi_pitch(
                next(base + d for d in sorted(range(-6, 6), key=abs) if (base + d) % 12 == pc)
            )

        lower = [_map_notes(v, other_tone) for v in (a, t, b)]
    parts = [
        Part(v, name=p.name, abbreviation=p.abbreviation)
        for v, p in zip([s, *lower], score.parts, strict=True)
    ]
    return Score(
        parts,
        meter=score.meter_map,
        key=score.key_map,
        title=score.title,
        composer=score.composer,
        metadata={**score.metadata, "corruption": kind},
    )
