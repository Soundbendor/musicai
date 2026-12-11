"""Tests for DCML harmony and note tables: unrolling repeats and attaching labels to notes.

The fixtures are written here, not copied from the DCML corpora (their data are CC BY-NC-SA).
A test against the real corpus runs only when ``MUSICAI_DCML_DIR`` points at a local clone of
DCMLab/mozart_piano_sonatas.
"""

import os
from fractions import Fraction
from pathlib import Path

import pytest

from musicai.io.dcml import attach, read_table, unroll


def _tsv(*rows: list[str]) -> str:
    return "".join("\t".join(row) + "\n" for row in rows)


MEASURES = _tsv(
    ["mc", "mn", "quarterbeats", "duration_qb", "repeats", "next"],
    ["1", "1", "0", "4.0", "firstMeasure", "2"],
    ["2", "2", "4", "4.0", "end", "1, 3"],
    ["3", "3", "8", "4.0", "", "4"],
    ["4", "4", "12", "4.0", "", "-1"],
)
HARMONIES = _tsv(
    ["mc", "mn", "quarterbeats", "duration_qb", "mc_onset", "numeral", "form", "figbass"],
    ["1", "1", "0", "4.0", "0", "I", "", ""],
    ["1", "1", "2", "2.0", "1/2", "V", "", "7"],
    ["2", "2", "4", "4.0", "0", "V", "", ""],
)
NOTES = _tsv(
    ["mc", "mn", "quarterbeats", "duration_qb", "mc_onset", "staff", "voice", "midi"],
    ["1", "1", "0", "1.0", "0", "1", "1", "60"],
    ["1", "1", "1", "3.0", "1/4", "1", "1", "64"],
    ["2", "2", "4", "4.0", "0", "1", "1", "67"],
)


@pytest.fixture
def tables(tmp_path: Path) -> tuple[Path, Path, Path]:
    paths = []
    for name, text in (("measures", MEASURES), ("harmonies", HARMONIES), ("notes", NOTES)):
        p = tmp_path / f"{name}.tsv"
        p.write_text(text, encoding="utf-8")
        paths.append(p)
    return paths[0], paths[1], paths[2]


def test_read_table_converts_positions(tables: tuple[Path, Path, Path]) -> None:
    rows = read_table(tables[1])
    assert rows[1]["mc_onset"] == Fraction(1, 2)
    assert rows[0]["figbass"] is None
    assert rows[1]["figbass"] == "7"
    assert rows[0]["mc"] == 1


def test_unroll_plays_repeat_once_back_then_exits(tables: tuple[Path, Path, Path]) -> None:
    measures = read_table(tables[0])
    assert unroll(measures) == [1, 2, 1, 2, 3, 4]


def test_attach_unrolls_notes_into_every_playthrough(tables: tuple[Path, Path, Path]) -> None:
    measures, harmonies, notes = (read_table(p) for p in tables)
    attached = attach(measures, harmonies, notes)
    # Playing order 1, 2, 1, 2: measure 1 (two notes) plays twice, measure 2 (one note) twice.
    assert len(attached) == 6
    first = [a for a in attached if a.playthrough == 1]
    assert [a.note["midi"] for a in first] == ["60", "64"]
    assert [a.quarterbeats_playthrough for a in first] == [Fraction(0), Fraction(1)]
    second_measure = [a for a in attached if a.playthrough == 2]
    assert [a.note["midi"] for a in second_measure] == ["67"]
    assert second_measure[0].quarterbeats_playthrough == Fraction(4)


def test_attach_labels_use_the_harmony_in_force_at_the_onset(
    tables: tuple[Path, Path, Path],
) -> None:
    measures, harmonies, notes = (read_table(p) for p in tables)
    first = [a for a in attach(measures, harmonies, notes) if a.playthrough == 1]
    assert first[0].harmony is not None
    assert first[0].harmony["numeral"] == "I"
    assert first[1].harmony is not None
    assert first[1].harmony["numeral"] == "I"  # onset 1 quarter is still inside I (V starts at 2)
    assert first[1].crosses_change is True  # 64 sounds from 1 to 4 quarters, past V at 2
    assert first[0].crosses_change is False


def test_second_playthrough_gets_the_same_labels_at_new_times(
    tables: tuple[Path, Path, Path],
) -> None:
    measures, harmonies, notes = (read_table(p) for p in tables)
    second = [a for a in attach(measures, harmonies, notes) if a.playthrough == 4]
    assert second[0].mc == 2
    assert second[0].quarterbeats_playthrough == Fraction(12)  # measures 1, 2, 1, 2 come first
    assert second[0].harmony is not None
    assert second[0].harmony["numeral"] == "V"


def test_unroll_takes_alternative_endings_in_order(tmp_path: Path) -> None:
    text = _tsv(
        ["mc", "duration_qb", "volta", "repeats", "next"],
        ["1", "4.0", "", "firstMeasure", "2"],
        ["2", "4.0", "", "start", "3, 4"],
        ["3", "4.0", "1", "end", "1"],
        ["4", "4.0", "2", "", "5"],
        ["5", "4.0", "", "lastMeasure", "-1"],
    )
    path = tmp_path / "volta.tsv"
    path.write_text(text, encoding="utf-8")
    assert unroll(read_table(path)) == [1, 2, 3, 1, 2, 4, 5]


def test_unroll_rejects_a_walk_that_never_ends(tmp_path: Path) -> None:
    text = _tsv(
        ["mc", "duration_qb", "repeats", "next"], ["1", "4.0", "", "2"], ["2", "4.0", "", "1, 1"]
    )
    path = tmp_path / "loop.tsv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="does not end"):
        unroll(read_table(path))


@pytest.mark.skipif("MUSICAI_DCML_DIR" not in os.environ, reason="needs a local DCML clone")
def test_unroll_and_labels_match_dcml_unfolded_harmonies() -> None:
    root = Path(os.environ["MUSICAI_DCML_DIR"])
    measures = read_table(root / "measures" / "K279-2.measures.tsv")
    harmonies = read_table(root / "harmonies" / "K279-2.harmonies.tsv")
    truth = read_table(root / "unfolded_harmonies" / "K279-2_unfolded.harmonies.tsv")
    order = unroll(measures)
    probes = [{"mc": r["mc"], "mc_onset": r["mc_onset"], "duration_qb": 0} for r in truth]
    attached = attach(measures, harmonies, probes)
    for i, row in enumerate(truth):
        assert order[int(row["mc_playthrough"]) - 1] == int(row["mc"])
        found = [
            a for a in attached if a.note_id == i and a.playthrough == int(row["mc_playthrough"])
        ]
        assert found
        label = found[0].harmony
        assert (label["numeral"] if label else None) == row["numeral"]
        assert found[0].quarterbeats_playthrough == row["quarterbeats_playthrough"]


def test_write_attached_writes_one_row_per_note_per_playthrough(
    tables: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    from musicai.io.dcml import write_attached  # noqa: PLC0415

    measures, harmonies, notes = (read_table(p) for p in tables)
    out = write_attached(attach(measures, harmonies, notes), tmp_path / "notes_labeled.tsv")
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 + 6
    header = lines[0].split("\t")
    assert header[:5] == [
        "note_id",
        "playthrough",
        "mc",
        "quarterbeats_playthrough",
        "crosses_change",
    ]
    assert "label_numeral" in header
    row = dict(zip(header, lines[1].split("\t"), strict=True))
    assert row["label_numeral"] == "I"
    assert row["midi"] == "60"


def test_unroll_stops_at_fine_after_ds() -> None:
    rows = [
        {"mc": 1, "next": "2", "repeats": ""},
        {"mc": 2, "next": "3", "repeats": ""},
        {"mc": 3, "next": "1", "repeats": ""},
    ]
    assert unroll(rows) == [1, 2, 3, 1, 2, 3]
    assert unroll(rows, fine=2, ds_from=3) == [1, 2, 3, 1, 2]
