"""Textures: several voices sounding in parallel."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import overload

from musicai.score.verticality import Verticality, iter_verticalities
from musicai.score.voice import Voice
from musicai.theory._immutable import Immutable, Rational, is_exact
from musicai.theory.duration import Duration, Offset
from musicai.theory.interval import Interval

__all__ = ["Texture"]


def _as_voice(v: object) -> Voice:
    if isinstance(v, Voice):
        return v
    if isinstance(v, str):
        return Voice.parse(v)
    msg = f"a texture holds voices, not {type(v).__name__}"
    raise TypeError(msg)


class Texture(Immutable):
    """Voices in parallel, all starting at offset 0. Usually made with ``v1 | v2``.

    A texture is a score without parts, meter or key: the plain algebraic object for
    stacking and sequencing lines.

    Parameters
    ----------
    voices : iterable of Voice or str
        The voices, top to bottom by convention (strings are parsed by :meth:`Voice.parse`).

    Raises
    ------
    TypeError
        If an item is not a voice.

    See Also
    --------
    Voice : One line.
    Score : Voices in named parts, with meter and key.

    Notes
    -----
    ``t1 + t2`` concatenates voice by voice, padding each voice of ``t1`` with a rest to the
    length of ``t1`` first, so the voices stay aligned. Both textures need the same number
    of voices. ``t + Interval`` transposes and ``t * k`` scales durations, as for voices.

    Examples
    --------
    >>> t = Voice("E4h D4h") | Voice("C4h B3h")
    >>> len(t), t.duration
    (2, Duration(1, 1))
    >>> (t + Interval("P4"))[1]
    Voice('F4h E4h')
    >>> t + (Voice("C4w") | Voice("A3w"))
    Texture(['E4h D4h C4w', 'C4h B3h A3w'])
    """

    __slots__ = ("_voices",)
    _voices: tuple[Voice, ...]

    def __init__(self, voices: Iterable[Voice | str] = ()) -> None:
        self._set("_voices", tuple(_as_voice(v) for v in voices))

    @property
    def voices(self) -> tuple[Voice, ...]:
        """The voices."""
        return self._voices

    @property
    def duration(self) -> Duration:
        """Length of the longest voice."""
        return max((v.duration for v in self._voices), default=Duration(0))

    def padded(self) -> Texture:
        """Return the texture with every voice padded by a rest to the longest voice's length.

        Returns
        -------
        Texture
            The aligned texture.

        Examples
        --------
        >>> (Voice("C4w") | Voice("A3h")).padded()
        Texture(['C4w', 'A3h rh'])
        """
        d = self.duration
        return Texture(v.padded(d) for v in self._voices)

    def between(self, start: Offset, end: Offset) -> Texture:
        """Return the time slice ``[start, end)`` of every voice.

        Parameters
        ----------
        start, end : Offset
            The span.

        Returns
        -------
        Texture
            The sliced texture, starting at offset 0.

        Examples
        --------
        >>> (Voice("C4h D4h") | Voice("A3w")).between(Offset(1, 4), Offset(3, 4))
        Texture(['C4q D4q', 'A3h'])
        """
        return Texture(v.between(start, end) for v in self._voices)

    def with_voice(self, index: int, voice: Voice | str) -> Texture:
        """Return the texture with one voice replaced.

        Parameters
        ----------
        index : int
            Which voice.
        voice : Voice or str
            The replacement.

        Returns
        -------
        Texture
            The edited texture.

        Examples
        --------
        >>> (Voice("C4w") | Voice("A3w")).with_voice(1, "F3w")
        Texture(['C4w', 'F3w'])
        """
        vs = list(self._voices)
        vs[index] = _as_voice(voice)
        return Texture(vs)

    def verticalities(self) -> tuple[Verticality, ...]:
        """Return the vertical slices between consecutive onsets in any voice.

        Returns
        -------
        tuple of Verticality
            In time order. Texture slices carry no beat strength or key (a
            :class:`Score` adds them).

        Examples
        --------
        >>> t = Voice("G4q A4q") | Voice("C4h")
        >>> [v.pitches for v in t.verticalities()]
        [(Pitch('G4'), Pitch('C4')), (Pitch('A4'), Pitch('C4'))]
        """
        return tuple(iter_verticalities(self._voices))

    @overload
    def __getitem__(self, index: int) -> Voice: ...
    @overload
    def __getitem__(self, index: slice) -> Texture: ...
    def __getitem__(self, index: int | slice) -> Voice | Texture:
        if isinstance(index, slice):
            return Texture(self._voices[index])
        return self._voices[index]

    def __len__(self) -> int:
        return len(self._voices)

    def __iter__(self) -> Iterator[Voice]:
        return iter(self._voices)

    def __add__(self, other: object) -> Texture:
        if isinstance(other, Interval):
            return Texture(v + other for v in self._voices)
        if isinstance(other, Texture):
            if len(other) != len(self):
                msg = f"cannot join textures of {len(self)} and {len(other)} voices"
                raise ValueError(msg)
            d = self.duration
            return Texture(
                a.padded(d) + b for a, b in zip(self._voices, other._voices, strict=True)
            )
        return NotImplemented

    def __sub__(self, other: Interval) -> Texture:
        if isinstance(other, Interval):
            return Texture(v - other for v in self._voices)
        return NotImplemented

    def __mul__(self, other: Rational) -> Texture:
        if is_exact(other):
            return Texture(v * other for v in self._voices)
        return NotImplemented

    def __rmul__(self, other: Rational) -> Texture:
        return self.__mul__(other)

    def __or__(self, other: object) -> Texture:
        if isinstance(other, Voice):
            return Texture((*self._voices, other))
        if isinstance(other, Texture):
            return Texture(self._voices + other._voices)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Texture):
            return self._voices == other._voices
        return NotImplemented

    def __hash__(self) -> int:
        return hash((Texture, self._voices))

    def __repr__(self) -> str:
        return f"Texture({[str(v) for v in self._voices]!r})"

    def __reduce__(self) -> tuple[type[Texture], tuple[tuple[Voice, ...]]]:
        return (Texture, (self._voices,))
