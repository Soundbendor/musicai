"""Regenerate the static score figures used in the user guide.

Run from the repository root with the ``io`` and ``render`` extras installed::

    python docs/scripts/make_figures.py
"""

from pathlib import Path

from musicai.evo import FixedRhythmVoices, GAConfig, GeneticAlgorithm
from musicai.fitness import chorale_rules
from musicai.io import load_chorale

STATIC = Path(__file__).resolve().parents[1] / "_static"


def main() -> None:
    """Write the opening of chorale 1 (BWV 269) as SVG, and an evolved harmonization of it."""
    bach = load_chorale(1)
    opening = bach.bars(0, 4)
    (STATIC / "bwv269-opening.svg").write_text(opening.to_svg(pageWidth=1500)[0], encoding="utf-8")
    genome = FixedRhythmVoices(bach)
    ga = GeneticAlgorithm(
        genome,
        chorale_rules(aggregate="penalty"),
        GAConfig(population=100, generations=300),
        seed=0,
    )
    evolved = ga.run().best.with_metadata(title="BWV 269 soprano, evolved lower voices")
    svg = evolved.bars(0, 4).to_svg(pageWidth=1500)[0]
    (STATIC / "bwv269-evolved.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
