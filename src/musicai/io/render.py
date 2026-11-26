"""Engraving with Verovio (optional dependency ``verovio``, ``pip install musicai[render]``)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from musicai.score.score import Score

__all__ = ["to_svg"]

_DEFAULTS: dict[str, Any] = {
    "adjustPageHeight": True,
    "pageWidth": 2100,
    "scale": 40,
    "footer": "none",
    "header": "none",
}


def to_svg(score: Score, **options: Any) -> list[str]:
    """Engrave a score as SVG with Verovio, through MusicXML.

    Parameters
    ----------
    score : Score
        The score.
    **options
        Verovio toolkit options, overriding MusicAI's defaults (no header or footer,
        page height fitted to the music).

    Returns
    -------
    list of str
        One SVG document per page.

    Raises
    ------
    ImportError
        If verovio is not installed.
    RuntimeError
        If Verovio cannot read the exported MusicXML.

    Examples
    --------
    >>> from musicai.score import Score
    >>> pages = to_svg(Score(["C4q D4q E4h"]))   # doctest: +SKIP
    >>> pages[0].startswith("<?xml")              # doctest: +SKIP
    True
    """
    try:
        import verovio  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - depends on the environment
        msg = "verovio is needed for rendering; install it with `pip install musicai[render]`"
        raise ImportError(msg) from exc
    verovio.enableLog(verovio.LOG_OFF)
    # The package sets its font path for the importing thread only; a toolkit made in
    # another thread (a web server's worker, say) would find no fonts. Set it each time.
    tk = verovio.toolkit(False)
    tk.setResourcePath(str(Path(verovio.__file__).parent / "data"))
    tk.setOptions({**_DEFAULTS, **options})
    if not tk.loadData(score.to_musicxml()):
        msg = "Verovio could not load the MusicXML export"
        raise RuntimeError(msg)
    return [tk.renderToSVG(i) for i in range(1, tk.getPageCount() + 1)]
