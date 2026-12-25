"""Fit the chord model on chorales plus Lieder and score each kind of music.

python experiments/romanalysis/mixed.py [--epochs N] [--save PATH] [--lieder-only]
"""

from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path

from chordfind import extract, score, show, train

from musicai._analysis.chordweights import WEIGHTS

LIEDER = Path(__file__).parent / "logs" / "lieder.pkl"


def main() -> None:
    """Fit on both, report on held-out chorales and Lieder."""
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--epochs", type=int, default=8)
    args.add_argument("--save", type=Path)
    args.add_argument("--lieder-only", action="store_true")
    opts = args.parse_args()
    chorales = extract()
    lieder = pickle.loads(LIEDER.read_bytes())
    held_l = [p for p in lieder if p["test"]]
    held_c = [p for p in chorales if p["test"]]
    # Keep out music whose composer or song cycle is in the held-out DCML corpora.
    shared = (
        "Winterreise",
        "Schumann,_Clara",
        "Dvo",
        "Grieg",
        "Tchaikovsky",
        "Bach,_Johann_Christian",
    )
    dev = [p for p in lieder if not p["test"] and not any(w in p["name"] for w in shared)]
    if not opts.lieder_only:
        dev += [p for p in chorales if not p["test"]]
    print(f"{len(dev)} dev pieces, {len(held_l)} held-out Lieder, {len(held_c)} held-out chorales")
    show("Lieder rules", score(held_l, None))
    show("Lieder chorale-fitted", score(held_l, WEIGHTS))
    weights = train(dev, opts.epochs)
    show("Lieder model", score(held_l, weights))
    show("chorale model", score(held_c, weights))
    if opts.save:
        opts.save.write_text(json.dumps(weights, sort_keys=True))


if __name__ == "__main__":
    main()
