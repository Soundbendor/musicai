"""Regenerate the static score figures used in the user guide.

Run from the repository root with the ``io`` and ``render`` extras installed::

    python docs/scripts/make_figures.py
"""

from pathlib import Path

from musicai.io import load_chorale

STATIC = Path(__file__).resolve().parents[1] / "_static"


def main() -> None:
    """Write the opening of chorale 1 (BWV 269) as SVG."""
    opening = load_chorale(1).bars(0, 4)
    (STATIC / "bwv269-opening.svg").write_text(opening.to_svg(pageWidth=1500)[0], encoding="utf-8")


if __name__ == "__main__":
    main()
