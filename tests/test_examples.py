"""Tests for musicai.examples: bundled chorales, style model, archives, motifs, corruptions."""

from __future__ import annotations

import math

import pytest

from musicai.evo.gp import motif_primitives
from musicai.examples import (
    CORRUPTIONS,
    archive,
    archives,
    bach_style,
    bits,
    chorale,
    chorales,
    corrupt,
    from_dict,
    motifs,
    to_dict,
)
from musicai.fitness import Context, RuleSet, StyleModel, chorale_rules
from musicai.score import Note, Rest, Score, Voice
from musicai.theory import (
    Duration,
    KeyMap,
    Meter,
    MeterMap,
    Offset,
    RomanNumeral,
    TimeSignature,
    TimeSymbol,
)

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


@pytest.fixture(scope="module")
def bach() -> Score:
    return chorale("bwv269")


# --- chorales ---------------------------------------------------------------------------


def test_ten_held_out_chorales() -> None:
    names = chorales()
    assert len(names) == 10
    assert len(set(names)) == 10
    assert all(not n.startswith("bach/") for n in names)


@pytest.mark.parametrize("name", chorales())
def test_every_chorale_is_satb_with_a_key(name: str) -> None:
    s = chorale(name)
    assert len(s.parts) == 4
    assert s.key is not None
    assert s.metadata.get("source") == f"bach/{name}"
    # the voices last equally long
    assert len({v.duration for v in s.voices}) == 1


@pytest.mark.parametrize("name", chorales())
def test_every_chorale_round_trips(name: str) -> None:
    s = chorale(name)
    assert from_dict(to_dict(s)) == s


def test_prefix_is_optional(bach: Score) -> None:
    assert chorale("bach/bwv269") == bach


def test_unknown_chorale_names_the_choices() -> None:
    with pytest.raises(KeyError, match="bwv269"):
        chorale("bwv1")


def test_chorales_are_fresh_objects(bach: Score) -> None:
    assert chorale("bwv269") is not bach


def test_pickups_survive(bach: Score) -> None:
    assert bach.meter_map.pickup == Duration(1, 4)


def test_common_time_survives() -> None:
    common = [
        n
        for n in chorales()
        if chorale(n).meter_map.meter_at(1).time_signature.symbol is TimeSymbol.COMMON
    ]
    assert common  # music21 marks some chorales in common time


# --- plain data -------------------------------------------------------------------------


def test_to_dict_is_json_ready(bach: Score) -> None:
    import json  # noqa: PLC0415

    assert from_dict(json.loads(json.dumps(to_dict(bach)))) == bach


def test_round_trip_without_key_and_with_changes() -> None:
    s = Score(["C5q D5q E5h F5w", "C4w C4w"], meter="2/4", key=None)
    assert from_dict(to_dict(s)) == s
    s2 = Score(
        ["C5h D5h E5h F5h G5h A5h"],
        meter=MeterMap("2/4", changes={3: "3/4"}),
        key=KeyMap("C major", changes={Offset(1): "G major"}),
    )
    assert from_dict(to_dict(s2)) == s2


def test_round_trip_keeps_chords_rests_and_fermatas() -> None:
    s = Score(["<C4 E4 G4>h r4 C5q^"], meter="4/4", key="C major")
    assert from_dict(to_dict(s)) == s


@pytest.mark.parametrize(
    "meter",
    [
        Meter("3+2+2/8"),
        Meter(TimeSignature(4, 4, TimeSymbol.COMMON)),
        Meter(TimeSignature(2, 2, TimeSymbol.CUT)),
        Meter("6/8"),
        Meter("4/4", groups=(1, 1, 1, 1)),
    ],
)
def test_meter_groups_and_symbols_survive(meter: Meter) -> None:
    s = Score([Voice([Rest(meter.bar_duration)])], meter=meter)
    assert from_dict(to_dict(s)).meter_map.meter_at(1) == meter


def test_plain_meter_strings_are_read() -> None:
    d = to_dict(Score(["C5w"], meter="4/4"))
    d["meter"] = "4/4"
    assert str(from_dict(d).meter_map.meter_at(1)) == "4/4"


def test_from_dict_rejects_other_formats() -> None:
    with pytest.raises(ValueError, match="musicai-score"):
        from_dict({"format": "musicai-style-model"})
    with pytest.raises(ValueError, match="musicai-score"):
        from_dict({})


# --- style model ------------------------------------------------------------------------


def test_bach_style_is_a_fresh_style_model() -> None:
    a, b = bach_style(), bach_style()
    assert isinstance(a, StyleModel)
    assert a is not b


def test_bach_style_matches_the_viewpoints_it_scores(bach: Score) -> None:
    x = bach_style().cross_entropy(Context(bach))
    assert len(x) == 5
    assert all(math.isfinite(v) for v in x.values())


@pytest.mark.parametrize("name", chorales())
def test_held_out_bach_scores_like_bach(name: str) -> None:
    assert 2.5 < bits(chorale(name)) < 4.5


def test_bits_accepts_a_context_and_a_model(bach: Score) -> None:
    assert bits(Context(bach)) == pytest.approx(bits(bach))
    assert bits(bach, bach_style()) == pytest.approx(bits(bach))


def test_style_rules_find_located_violations(bach: Score) -> None:
    worse = corrupt(bach, "random")
    rules = RuleSet(bach_style().rules())
    assert len(rules.evaluate(worse).violations) > len(rules.evaluate(bach).violations)


# --- corruptions ------------------------------------------------------------------------


@pytest.mark.parametrize("name", chorales())
def test_bach_beats_every_corruption(name: str) -> None:
    s = chorale(name)
    real = bits(s)
    assert all(real < bits(corrupt(s, k)) for k in CORRUPTIONS)


@pytest.mark.parametrize("kind", CORRUPTIONS)
def test_corruptions_keep_melody_rhythm_and_layout(bach: Score, kind: str) -> None:
    bad = corrupt(bach, kind)
    assert bad.voices[0] == bach.voices[0]
    assert [p.name for p in bad.parts] == [p.name for p in bach.parts]
    assert bad.meter_map == bach.meter_map
    assert bad.key_map == bach.key_map
    assert bad.metadata["corruption"] == kind
    for a, b in zip(bad.voices, bach.voices, strict=True):
        assert [e.duration for e in a.events] == [e.duration for e in b.events]
        assert [getattr(e, "fermata", False) for e in a.events] == [
            getattr(e, "fermata", False) for e in b.events
        ]
    assert bad.voices[1:] != bach.voices[1:]


def _moves(a: Voice, b: Voice) -> set[int]:
    return {
        int(x.pitch.semitones) - int(y.pitch.semitones)
        for x, y in zip(a.events, b.events, strict=True)
        if isinstance(x, Note) and isinstance(y, Note)
    }


def test_bass_octave_and_alto_step_are_exact(bach: Score) -> None:
    up = corrupt(bach, "bass-octave")
    assert _moves(up.voices[3], bach.voices[3]) == {12}
    step = corrupt(bach, "alto-step")
    assert _moves(step.voices[1], bach.voices[1]) == {2}
    assert step.voices[2:] == bach.voices[2:]


def test_chord_tone_keeps_notes_near_and_in_the_harmony(bach: Score) -> None:
    bad = corrupt(bach, "chord-tone", seed=3)
    assert all(abs(m) <= 6 for m in _moves(bad.voices[1], bach.voices[1]))


def test_random_stays_in_range(bach: Score) -> None:
    from musicai.score.ranges import SATB  # noqa: PLC0415

    bad = corrupt(bach, "random", seed=5)
    for voice, r in zip(bad.voices[1:], SATB[1:], strict=True):
        for e in voice.events:
            if isinstance(e, Note):
                assert r.low.semitones <= e.pitch.semitones <= r.high.semitones


def test_corrupt_is_seeded(bach: Score) -> None:
    assert corrupt(bach, "random", seed=1) == corrupt(bach, "random", seed=1)
    assert corrupt(bach, "random", seed=1) != corrupt(bach, "random", seed=2)


def test_corrupt_rejects_bad_input(bach: Score) -> None:
    with pytest.raises(ValueError, match="unknown corruption"):
        corrupt(bach, "transpose")
    with pytest.raises(ValueError, match="four voices"):
        corrupt(Score(["C5w", "C4w"]), "random")


def test_corruptions_break_more_rules_on_average() -> None:
    rules = chorale_rules()
    real = sum(len(rules.evaluate(chorale(n)).violations) for n in chorales())
    rand = sum(len(rules.evaluate(corrupt(chorale(n), "random")).violations) for n in chorales())
    assert rand > real


# --- archives ---------------------------------------------------------------------------


def test_archives_cover_bundled_chorales() -> None:
    assert archives()
    assert set(archives()) <= set(chorales())


@pytest.mark.parametrize("name", archives())
def test_archive_elites_are_consistent(name: str) -> None:
    elites = archive(name)
    assert len(elites) > 10
    cells = [e.cell for e in elites]
    assert len(set(cells)) == len(cells)
    melody = chorale(name).voices[0]
    rules = chorale_rules()
    for e in elites[:: max(1, len(elites) // 6)]:
        assert set(e.descriptors) == {"harmonic-rhythm", "motion"}
        assert all(0 <= c < 8 for c in e.cell)
        assert 0 < e.fitness <= 1
        assert e.violations >= 0
        assert e.score.voices[0] == melody
        assert e.numerals
        assert rules.evaluate(e.score).fitness == pytest.approx(e.fitness)


def test_archive_prefix_and_unknown() -> None:
    first = archives()[0]
    assert archive(f"bach/{first}")[0].cell == archive(first)[0].cell
    with pytest.raises(KeyError, match="no archive"):
        archive("bwv1")


# --- motifs -----------------------------------------------------------------------------


def test_motifs_are_in_key_and_work_with_gp() -> None:
    for name, (voice, key) in motifs().items():
        assert voice.events, name
        pset = motif_primitives(key)
        out = pset.parse("concat(motif, retrograde(motif))").evaluate(motif=voice)
        assert out.duration == voice.duration * 2


def test_bach_motif_spells_bach() -> None:
    voice, _ = motifs()["BACH"]
    assert str(voice) == "Bb4q A4q C5q B4q"  # B-flat, A, C, B natural (German H)


def test_motifs_are_short() -> None:
    # A typo once made Beethoven's opening rest a maxima ("r8"): no motif has a long rest.
    for name, (voice, _) in motifs().items():
        assert voice.duration <= Duration(4), name
        assert all(e.duration <= Duration(1, 2) for e in voice.events if isinstance(e, Rest)), name
    voice, _ = motifs()["Beethoven 5"]
    assert str(voice) == "re G4e G4e G4e Eb4h"


def test_harmonies_analyze_without_error() -> None:
    """Every bundled chorale's harmonies can be analyzed, including ``None`` entries."""
    nones = 0
    for name in chorales():
        ctx = Context(chorale(name))
        for chord, key in zip(ctx.harmonies, ctx.keys, strict=True):
            RomanNumeral.analyze(chord, key)
            nones += chord is None
    assert nones > 0
