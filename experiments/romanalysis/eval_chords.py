"""Check the library's context chord reading on the held-out chorales (see ``eval_wir``).

python experiments/romanalysis/eval_chords.py
"""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

from chordfind import show, tally
from eval_wir import fill_unread

from musicai._analysis.chordfinding import find_chords
from musicai._analysis.keyfinding import find_keys
from musicai.fitness.context import Context
from musicai.io import load_chorale


def main() -> None:
    """Print one row of agreement figures."""
    t = dict.fromkeys(("n", "root", "pcs", "hit", "pred", "gold", "missed7", "added7"), 0)
    cache = Path(__file__).parent / "logs" / "chorales.jsonl"
    for text in cache.read_text().splitlines():
        record = json.loads(text)
        if not record["test"]:
            continue
        ctx = Context(load_chorale(record["name"]))
        line = []
        for v, chord in zip(ctx.verticalities, find_chords(ctx, find_keys(ctx)), strict=True):
            label = None
            if chord is not None and chord.root is not None:
                root = next(p.midi % 12 for p in chord.pitches if p.pitch_name == chord.root)
                label = (int(root), frozenset(int(p.midi % 12) for p in chord.pitches))
            line.append((v.offset.quarter_length, label))
        line = fill_unread(line)  # as analyze does through rests
        gold = [(Fraction(r[0]), (r[3], frozenset(r[4]))) for r in record["gold"]]
        end = max(gold[-1][0], line[-1][0]) + 1
        tally(t, line, gold, end)
    show("library", t)


if __name__ == "__main__":
    main()
