"""Score the library's :func:`musicai.analysis.local_keys` on the held-out chorales.

python experiments/romanalysis/eval_keys.py
"""

from __future__ import annotations

import json

import numpy as np
from keyfind import CACHE, Piece, score

from musicai.analysis import local_keys
from musicai.fitness.context import Context
from musicai.io import load_chorale


def main() -> None:
    """Compare per quarter note with the analysts' keys."""
    records = [json.loads(line) for line in CACHE.read_text().splitlines()]
    pieces, paths = [], []
    for record in records:
        if not record["test"]:
            continue
        piece = Piece.from_record(record)
        song = load_chorale(record["name"])
        keys = local_keys(song)
        path = np.zeros(len(piece.gold), dtype=int)
        onsets = [row[0] for row in record["rows"]]
        found = {
            float(v.offset.quarter_length): int(k.tonic.pitch_class) + 12 * (k.mode.name == "MINOR")
            for v, k in zip(Context(song).verticalities, keys, strict=True)
        }
        for step in range(len(path)):
            onset = max((t for t in onsets if t <= step), default=onsets[0])
            path[step] = found[onset]
        pieces.append(piece)
        paths.append(path)
    print(len(pieces), score(pieces, paths))


if __name__ == "__main__":
    main()
