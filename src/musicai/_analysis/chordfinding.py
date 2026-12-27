"""Choose each verticality's chord from its context (the harmony model behind ``analyze``).

A linear model over (candidate chord, notes sounding) and (previous chord, next chord),
decoded with Viterbi. Candidate chords are the triads and sevenths that best cover the
sounding pitch classes, plus the readings of the surrounding verticalities.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from musicai._analysis.chordweights import WEIGHTS
from musicai.fitness.context import Context
from musicai.theory import Chord, ChordQuality, Interval, Key, Mode, Pitch, PitchName, RomanNumeral

Label = tuple[int, int]  # root pitch class, index into QUALITIES

QUALITIES = tuple(ChordQuality)
_INTERVALS = tuple(tuple(int(i.semitones) % 12 for i in q.intervals) for q in QUALITIES)
_MEMBERS = ("root", "third", "fifth", "seventh")
_MAX_CANDIDATES = 10
_MINOR_THIRD = 3  # semitones
_AUGMENTED_SIXTH = Interval("A6")
# Semitones above the bass of the tones of the three augmented sixths together.
_SIXTH_FAMILY = (0, 4, 6, 7, 10)


def _minor_like(mode: Mode) -> bool:
    """Whether a mode's third degree is a minor third above its tonic.

    Dorian, Phrygian, Aeolian (minor) and Locrian keys use the weights fitted for minor
    keys, and Lydian and Mixolydian keys those for major keys.
    """
    return int(mode.intervals[2].semitones) == _MINOR_THIRD


@dataclass(frozen=True)
class Slot:
    """What the model reads at one verticality."""

    candidates: tuple[Label, ...]
    local: tuple[tuple[str, ...], ...]  # features of each candidate
    strength: int  # 0 downbeat to 3 weak
    attacked: bool  # whether any note starts here


def pcs_of(label: Label) -> frozenset[int]:
    """Return the pitch classes of a chord label."""
    root, quality = label
    return frozenset((root + i) % 12 for i in _INTERVALS[quality])


def _label_of(ctx: Context, i: int) -> Label | None:
    chord = ctx.harmonies[i]
    if chord is None or chord.root is None or chord.quality is None:
        return None
    root = next(p.midi % 12 for p in chord.pitches if p.pitch_name == chord.root)
    return root, QUALITIES.index(chord.quality)


def _sign(steps: int) -> int:
    return (steps > 0) - (steps < 0)


def _motion(before: Pitch | None, pitch: Pitch, after: Pitch | None) -> str:
    """Name how a note is approached and left, as a non-chord-tone type."""
    into = None if before is None else (pitch - before).steps
    out = None if after is None else (after - pitch).steps
    if into is None or out is None:
        return "open"
    if into == 0:
        return {-1: "suspension", 1: "retardation", 0: "held"}.get(out, "held_leap")
    if out == 0:
        return "anticipation" if abs(into) == 1 else "leap_repeat"
    if abs(into) == 1 and abs(out) == 1:
        return "passing" if _sign(into) == _sign(out) else "neighbor"
    if abs(out) == 1:
        return "appoggiatura"
    return "escape" if abs(into) == 1 else "leaps"


def _nearest(ctx: Context, i: int, voice: int, pitch: Pitch) -> Pitch | None:
    # The note of a voice's event at verticality ``i`` that lies closest to ``pitch``.
    event = ctx.verticalities[i].events[voice]
    if event is None or not event.pitches:
        return None
    return min(event.pitches, key=lambda p: abs(p.semitones - pitch.semitones))


def _beat_start(ctx: Context, i: int) -> Fraction:
    # The onset, in whole notes, of the beat that holds verticality ``i``.
    offset = ctx.verticalities[i].offset
    meter_map = ctx.score.meter_map
    index, position = meter_map.locate(offset)
    beat = meter_map.meter_at(index).beat_duration.value
    return offset.value - position.value % beat


def _later(ctx: Context, i: int, voice: int) -> int | None:
    # The next verticality at which a voice attacks.
    rest = range(i + 1, len(ctx.verticalities))
    return next((j for j in rest if ctx.verticalities[j].attacks[voice]), None)


def _heard(ctx: Context, i: int, voice: int) -> list[tuple[Pitch, str, str]]:
    # (pitch, attacked or held, motion) of a voice's event at verticality ``i``.
    event = ctx.verticalities[i].events[voice]
    if event is None or not event.pitches:
        return []
    later = _later(ctx, i, voice)
    age = "new" if ctx.verticalities[i].attacks[voice] else "old"
    out = []
    for p in event.pitches:
        before = _nearest(ctx, i - 1, voice, p) if i else None
        after = None if later is None else _nearest(ctx, later, voice, p)
        out.append((p, age, _motion(before, p, after)))
    return out


def _ringing(ctx: Context, i: int, voice: int) -> list[tuple[Pitch, str, str]]:
    # Notes a voice left by leap earlier in this beat: arpeggiated chord tones that still
    # sound to the ear (and, on a keyboard, usually to the string).
    start = _beat_start(ctx, i)
    out: list[tuple[Pitch, str, str]] = []
    after = i
    for j in range(i - 1, -1, -1):
        if ctx.verticalities[j].offset.value < start:
            break
        if not ctx.verticalities[after].attacks[voice]:
            after = j
            continue
        following = ctx.verticalities[after].events[voice]
        if following is not None and following.pitches:
            out.extend(
                (p, "old", motion)
                for p, _, motion in _heard(ctx, j, voice)
                if all(abs(p.semitones - q.semitones) > 2 for q in following.pitches)
            )
        after = j
    return out


def _notes(ctx: Context, i: int) -> list[tuple[int, str, str]]:
    # (pitch class, attacked or held, motion) of every sounding note.
    out = []
    for k in range(len(ctx.verticalities[i].events)):
        heard = _heard(ctx, i, k)
        present = {p.midi for p, _, _ in heard}
        for p, age, motion in heard + _ringing(ctx, i, k):
            if age == "old" and p.midi in present and (p, age, motion) not in heard:
                continue
            present.add(p.midi)
            out.append((p.midi % 12, age, motion))
    return out


def _candidates(
    sounding: dict[int, int], bass: int, near: list[Label], own: Label | None
) -> tuple[Label, ...]:
    scored = []
    for root in range(12):
        for quality, intervals in enumerate(_INTERVALS):
            members = {(root + i) % 12 for i in intervals}
            hit = sum(n for pc, n in sounding.items() if pc in members)
            present = len(members & sounding.keys())
            if present < min(2, len(sounding)):
                continue
            missing = len(members) - present
            scored.append((-(hit - 0.5 * missing), bass != root, quality, root))
    scored.sort()
    first = [own] if own is not None else []
    out = dict.fromkeys([*first, *near, *((r, q) for _, _, q, r in scored)])
    return tuple(out)[:_MAX_CANDIDATES]


def _features(
    label: Label,
    notes: list[tuple[int, str, str]],
    bass: int,
    strength: int,
    key: Key,
    own: Label | None,
) -> tuple[str, ...]:
    root, quality = label
    name = QUALITIES[quality].value
    member = {(root + i) % 12: _MEMBERS[n] for n, i in enumerate(_INTERVALS[quality])}
    out = [f"quality:{name}"]
    for pc, onset, motion in notes:
        if pc in member:
            out.append(f"tone:{member[pc]}")
            out.append(f"tone:{member[pc]}:{onset}")
        else:
            out.append(f"nct:{motion}")
            out.append(f"nct:{motion}:{strength}")
            out.append(f"nct:{onset}:{strength}")
    present = {pc for pc, _, _ in notes}
    out.extend(f"missing:{m}" for pc, m in member.items() if pc not in present)
    out.append(f"bass:{member.get(bass, 'outside')}")
    if present == member.keys():
        out.append("exact")
    mode = "minor" if _minor_like(key.mode) else "major"
    degree = (root - int(key.tonic.pitch_class)) % 12
    out.append(f"degree:{mode}:{degree}")
    out.append(f"degree:{mode}:{degree}:{name}")
    if own is None:
        out.append("own:none")
    else:
        same = "same" if own == label else "root" if own[0] == root else "other"
        out.append(f"own:{same}")
        out.append(f"own:{same}:{strength}")
    return tuple(out)


def _sounding(ctx: Context, i: int) -> list[Pitch]:
    # The pitches of verticality ``i``, with arpeggiated notes still ringing from the beat.
    events = ctx.verticalities[i].events
    pitches = [p for e in events if e is not None for p in e.pitches]
    if not pitches:
        return pitches
    present = {p.midi for p in pitches}
    ringing = [p for k in range(len(events)) for p, _, _ in _ringing(ctx, i, k)]
    return pitches + list({p.midi: p for p in ringing if p.midi not in present}.values())


def slots(ctx: Context, keys: Sequence[Key]) -> list[Slot | None]:
    """Describe every verticality (``None`` where nothing sounds)."""
    own = [_label_of(ctx, i) for i in range(len(ctx.verticalities))]
    meter = ctx.score.meter_map
    out: list[Slot | None] = []
    for i, v in enumerate(ctx.verticalities):
        pitches = _sounding(ctx, i)
        if not pitches:
            out.append(None)
            continue
        sounding: dict[int, int] = {}
        for p in pitches:
            sounding[p.midi % 12] = sounding.get(p.midi % 12, 0) + 1
        bass = min(pitches, key=lambda p: p.semitones).midi % 12
        near = [c for j in (i - 1, i + 1, i - 2, i + 2) if 0 <= j < len(own) and (c := own[j])]
        strength = min(meter.beat_strength(v.offset), 3)
        candidates = _candidates(sounding, bass, near, own[i])
        notes = _notes(ctx, i)
        local = tuple(_features(c, notes, bass, strength, keys[i], own[i]) for c in candidates)
        out.append(Slot(candidates, local, strength, any(v.attacks)))
    return out


def transition(prev: Label, label: Label, slot: Slot) -> tuple[str, ...]:
    """Return the features of moving from ``prev`` to ``label`` at ``slot``."""
    if prev == label:
        return ("stay", f"stay:{slot.strength}")
    interval = (label[0] - prev[0]) % 12
    shared = len(pcs_of(prev) & pcs_of(label))
    return (
        f"change:{slot.strength}",
        f"motion:{interval}",
        f"shared:{shared}",
        f"shared:{shared}:{slot.strength}",
        "change:new" if slot.attacked else "change:held",
    )


def decode(line: Sequence[Slot], weights: Mapping[str, float]) -> list[int]:
    """Return the index of the best candidate in each slot."""
    if not line:
        return []

    def total(features: tuple[str, ...]) -> float:
        return sum(weights.get(f, 0.0) for f in features)

    moves: dict[tuple[Label, Label, int, bool], float] = {}

    def move(prev: Label, label: Label, slot: Slot) -> float:
        # The weights are fixed here and the same moves recur, so compute each once.
        kind = (prev, label, slot.strength, slot.attacked)
        if kind not in moves:
            moves[kind] = total(transition(prev, label, slot))
        return moves[kind]

    score = [total(f) for f in line[0].local]
    back: list[list[int]] = []
    for n in range(1, len(line)):
        slot = line[n]
        best, new = [], []
        for label, local in zip(slot.candidates, slot.local, strict=True):
            values = [
                s + move(p, label, slot) for s, p in zip(score, line[n - 1].candidates, strict=True)
            ]
            j = values.index(max(values))
            best.append(j)
            new.append(values[j] + total(local))
        score = new
        back.append(best)
    path = [score.index(max(score))]
    for best in reversed(back):
        path.append(best[path[-1]])
    path.reverse()
    return path


def _spelled(label: Label, pitches: Sequence[Pitch]) -> Chord | None:
    """Build a label as a chord, keeping the sounding spellings and bass where possible.

    Where the sounding spellings give a chord tone no name (a third below a double flat,
    say), the chord is spelled from its root's plain name.
    """
    try:
        return _from_sounding(label, pitches)
    except ValueError:  # a chord tone would need a triple accidental
        root, quality = label
        low = Pitch.from_midi(60 + root)
        return Chord([low + i for i in QUALITIES[quality].intervals])


def _from_sounding(label: Label, pitches: Sequence[Pitch]) -> Chord | None:
    root, quality = label
    intervals = QUALITIES[quality].intervals
    members = [(root + i) % 12 for i in _INTERVALS[quality]]
    lowest: dict[int, Pitch] = {}
    for p in sorted(pitches, key=lambda p: p.semitones):
        lowest.setdefault(p.midi % 12, p)
    names: PitchName | None = None
    for pc, interval in zip(members, intervals, strict=True):
        if pc in lowest:
            names = lowest[pc].pitch_name - interval
            break
    if names is None:
        return None
    top = max((p.octave for p in pitches), default=4) + 1
    written = [
        lowest[pc] if pc in lowest else (names + interval).with_octave(top)
        for pc, interval in zip(members, intervals, strict=True)
    ]
    chord = Chord(written)
    if chord.root is not None and int((chord.root - PitchName("C")).semitones) % 12 == root:
        return chord
    # The sounding spellings do not stack in thirds (an enharmonic respelling).
    return Chord([(names + i).with_octave(top) for i in intervals])


def _by_name(pitches: Sequence[Pitch]) -> dict[PitchName, Pitch]:
    """Return the lowest sounding pitch of each pitch name, lowest first."""
    out: dict[PitchName, Pitch] = {}
    for p in sorted(pitches, key=lambda p: p.semitones):
        out.setdefault(p.pitch_name, p)
    return out


def _augmented_sixth(pitches: Sequence[Pitch], key: Key) -> Chord | None:
    """Return the sounding pitches as a chord if they are spelled as an augmented sixth.

    The pitch names must be exactly those of an Italian, French or German sixth of ``key``
    or of one of its degrees, with the lowered sixth in the bass and the raised fourth an
    augmented sixth above it. A dominant seventh written with a minor seventh is not one.
    """
    named = _by_name(pitches)
    if not named:
        return None
    bass = next(iter(named))
    if bass + _AUGMENTED_SIXTH not in named:
        return None
    try:
        chord = Chord(list(named.values()))
        numeral = RomanNumeral.analyze(chord, key, secondary=True)
    except ValueError:
        return None
    if chord.quality is not None or numeral is None or numeral.augmented_sixth is None:
        return None
    return chord


def _resolves(sounding: Sequence[Sequence[Pitch]], labels: Sequence[Label | None], i: int) -> bool:
    """Whether the augmented sixth at ``i`` moves on to its dominant.

    The next verticality with a tone outside the three augmented sixths on this bass must
    have the pitch a semitone below that bass as its bass (the dominant or a cadential
    six-four) or as its root.
    """
    low = min(sounding[i], key=lambda p: p.semitones).midi % 12
    family = {(low + n) % 12 for n in _SIXTH_FAMILY}
    target = (low - 1) % 12
    for j in range(i + 1, len(sounding)):
        if not sounding[j] or {p.midi % 12 for p in sounding[j]} <= family:
            continue
        label = labels[j]
        bass = min(sounding[j], key=lambda p: p.semitones).midi % 12
        return bass == target or (label is not None and label[0] == target)
    return False


def _with_sixths(
    chords: list[Chord | None],
    sounding: Sequence[Sequence[Pitch]],
    labels: Sequence[Label | None],
    keys: Sequence[Key],
) -> list[Chord | None]:
    """Replace the reading of each verticality that sounds a resolving augmented sixth.

    The model's labels are triads and sevenths, so it reads a German sixth as a dominant
    seventh. The written spelling and the resolution tell the two apart. A neighbor that
    sounds only tones of the augmented sixth belongs to it: any that follows, and one that
    comes before if it has the raised fourth or the model gave it the same label.
    """
    out = list(chords)
    for i, pitches in enumerate(sounding):
        chord = _augmented_sixth(pitches, keys[i])
        if chord is None or not _resolves(sounding, labels, i):
            continue
        out[i] = chord
        names = set(chord.pitch_names)
        raised = chord.bass.pitch_name + _AUGMENTED_SIXTH
        for step in (1, -1):
            j = i + step
            while 0 <= j < len(sounding) and sounding[j]:
                here = {p.pitch_name for p in sounding[j]}
                joined = step > 0 or raised in here or labels[j] == labels[i]
                if not here <= names or not joined:
                    break
                if _augmented_sixth(sounding[j], keys[j]) is None:
                    out[j] = chord
                j += step
    return out


def find_chords(
    ctx: Context, keys: Sequence[Key], weights: Mapping[str, float] = WEIGHTS
) -> tuple[Chord | None, ...]:
    """Return the chord of each verticality, read in context (``None`` where nothing sounds).

    An augmented sixth that resolves to its dominant is returned with its written pitches
    (a chord with no root or quality, which :meth:`~musicai.theory.RomanNumeral.analyze`
    names ``It6``, ``Fr43`` or ``Ger65``).
    """
    line = slots(ctx, keys)
    path = iter(decode([s for s in line if s is not None], weights))
    out: list[Chord | None] = []
    labels: list[Label | None] = []
    sounding = [_sounding(ctx, i) if slot is not None else [] for i, slot in enumerate(line)]
    for i, slot in enumerate(line):
        if slot is None:
            out.append(None)
            labels.append(None)
            continue
        label = slot.candidates[next(path)]
        labels.append(label)
        chord = _spelled(label, sounding[i])
        # A chord held over notes that are all outside it keeps its last spelling.
        out.append(chord if chord is not None or not out else out[-1])
    return tuple(_with_sixths(out, sounding, labels, keys))
