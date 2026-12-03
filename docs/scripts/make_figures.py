"""Regenerate the static figures used in the user guide.

Run from the repository root with the ``io`` and ``render`` extras and matplotlib
installed::

    python docs/scripts/make_figures.py            # everything
    python docs/scripts/make_figures.py 2011       # only the 2011 reproduction
    python docs/scripts/make_figures.py revisited  # only the revisited GA (from its results)
    python docs/scripts/make_figures.py gallery    # only the M4 gallery (from its results)
"""

import json
import sys
from pathlib import Path

from musicai.evo import FixedRhythmVoices, GAConfig, GeneticAlgorithm
from musicai.evo.donnelly2011 import OPERATORS, Config, run
from musicai.fitness import chorale_rules
from musicai.fitness.donnelly2011 import donnelly2011_rules
from musicai.io import load_chorale
from musicai.score import Part, Score, Voice

STATIC = Path(__file__).resolve().parents[1] / "_static"
EXPERIMENTS = Path(__file__).resolve().parents[2] / "experiments"
RESULTS = EXPERIMENTS / "revisited" / "results"


# Categorical slots 1-4 of the default chart palette (validated together), the ink and
# grid colors, and the chart surface.
SERIES = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100")
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"


def _axes(ax, title: str, ylabel: str) -> None:
    ax.set_facecolor(SURFACE)
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    ax.set_xlabel("Generation", color=MUTED)
    ax.set_ylabel(ylabel, color=MUTED)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.tick_params(colors=MUTED, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)


def _label(ax, x: float, y: float, text: str, color: str) -> None:
    ax.plot([x], [y], "o", color=color, markersize=6)
    ax.annotate(text, (x, y), xytext=(6, 0), textcoords="offset points", va="center",
                color=INK, fontsize=9)  # fmt: skip


def reproduction_2011() -> None:
    """Write a run of the 2011 GA (seed 0, empty rules score 0) as two charts and a score."""
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("svg")
    import matplotlib.pyplot as plt  # noqa: PLC0415
    from matplotlib.ticker import MaxNLocator  # noqa: PLC0415

    mpl.rcParams["svg.fonttype"] = "none"
    result = run(Config(), fitness=donnelly2011_rules(empty=0), seed=0)
    gens = [g.generation for g in result.history]
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 3.6), facecolor=SURFACE)
    _axes(left, "Fitness (out of 3)", "Fitness")
    for k, (name, values) in enumerate(
        (("best", [g.best for g in result.history]), ("mean", [g.mean for g in result.history]))
    ):
        left.plot(gens, values, color=SERIES[k], linewidth=2, label=name)
        _label(left, gens[-1], values[-1], f"{name} {values[-1]:.2f}", SERIES[k])
    left.set_xlim(0, gens[-1] * 1.25)
    _axes(right, "Operator probability (population mean)", "Probability")
    for k, op in enumerate(OPERATORS):
        values = [g.operators[k] for g in result.history]
        right.plot(gens, values, color=SERIES[k], linewidth=2, label=op)
    right.set_ylim(0, 1)
    right.set_xlim(0, gens[-1])
    left.legend(frameon=False, fontsize=8, loc="lower right", labelcolor=INK)
    right.legend(frameon=False, fontsize=8, loc="upper right", ncols=2, labelcolor=INK)
    for ax in (left, right):
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    fig.tight_layout()
    fig.savefig(STATIC / "reproduce-2011-run.svg", facecolor=SURFACE)
    best = result.best.with_metadata(title="Evolved from one chord (2011 GA, seed 0)")
    svg = best.to_svg(pageWidth=1500)[0]
    (STATIC / "reproduce-2011-best.svg").write_text(svg, encoding="utf-8")
    print(f"seed 0: {result.generations} generations, best {result.fitness:.3f}")


def revisited_figures() -> None:
    """Write seed 0 of the revisited experiment: fitness, operator credit, and two scores."""
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("svg")
    import matplotlib.pyplot as plt  # noqa: PLC0415
    from matplotlib.ticker import MaxNLocator  # noqa: PLC0415

    mpl.rcParams["svg.fonttype"] = "none"
    runs = json.loads((RESULTS / "runs.json").read_text())
    pick = {r["config"]: r for r in runs if r["seed"] == 0}
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 3.6), facecolor=SURFACE)
    _axes(left, "Fitness (out of 5), revisited GA", "Fitness")
    curve = pick["revisited"]["curve"]
    gens = list(range(len(curve)))
    for k, name in enumerate(("best", "mean")):
        values = [row[k] for row in curve]
        left.plot(gens, values, color=SERIES[k], linewidth=2, label=name)
    left.set_ylim(0, 5)
    left.legend(frameon=False, fontsize=8, loc="lower right", labelcolor=INK)
    _axes(right, "Operator probability, with credit", "Probability")
    curve = pick["revisited + credit"]["curve"]
    for k, op in enumerate(OPERATORS):
        right.plot(gens, [row[2 + k] for row in curve], color=SERIES[k], linewidth=2, label=op)
    right.set_ylim(0, 1)
    right.legend(frameon=False, fontsize=8, loc="upper right", ncols=2, labelcolor=INK)
    for ax in (left, right):
        ax.set_xlim(0, gens[-1])
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    fig.tight_layout()
    fig.savefig(STATIC / "revisited-run.svg", facecolor=SURFACE)
    names = ("Soprano", "Alto", "Tenor", "Bass")
    for config, tag in (("revisited", "revisited"), ("2011", "revisited-2011")):
        parts = [Part(Voice(p), name=n) for p, n in zip(pick[config]["parts"], names, strict=True)]
        title = f"Seed 0, {'revisited GA' if config == 'revisited' else '2011 GA'}"
        score = Score(parts, meter="4/4", key="C major").with_metadata(title=title)
        (STATIC / f"{tag}-best.svg").write_text(score.to_svg(pageWidth=1500)[0], encoding="utf-8")
    print("revisited figures written")


def main() -> None:
    """Write every figure, or only those named on the command line."""
    if sys.argv[1:] == ["2011"]:
        reproduction_2011()
        return
    if sys.argv[1:] == ["revisited"]:
        revisited_figures()
        return
    if sys.argv[1:] == ["gallery"]:
        gallery_figures()
        return
    chorale_figures()
    reproduction_2011()
    revisited_figures()
    gallery_figures()


GALLERY = {
    # file stem: (results file, title)
    "gallery-rules": ("style_fitness/results/scores/bwv269_rules", "GA, chorale rules"),
    "gallery-style": ("style_fitness/results/scores/bwv269_style", "GA, rules + style"),
    "gallery-prog-rules": (
        "style_fitness/results/scores/bwv269_prog-rules",
        "Chords first, chorale rules",
    ),
    "gallery-prog-style": (
        "style_fitness/results/scores/bwv269_prog-style",
        "Chords first, rules + style",
    ),
    "gallery-slow": (
        "map_elites/results/scores/bwv269_progression_slow-harmony",
        "MAP-Elites, slowest harmony",
    ),
    "gallery-fast": (
        "map_elites/results/scores/bwv269_progression_fast-harmony",
        "MAP-Elites, fastest harmony",
    ),
}


def gallery_figures() -> None:
    """Engrave the opening of each M4 harmonization of BWV 269 (seed 0) from saved results."""
    from music21 import converter  # noqa: PLC0415

    from musicai.io import from_music21  # noqa: PLC0415

    bach = load_chorale(1)
    for stem, (path, title) in GALLERY.items():
        saved = from_music21(converter.parse(str(EXPERIMENTS / f"{path}.musicxml")))
        score = Score(saved.parts, meter=bach.meter_map, key=bach.key_map)
        excerpt = score.bars(0, 4).with_metadata(title=f"BWV 269: {title}")
        (STATIC / f"{stem}.svg").write_text(excerpt.to_svg(pageWidth=1500)[0], encoding="utf-8")
    pareto_figure()
    print("gallery figures written")


def pareto_figure() -> None:
    """Plot the seed-0 Pareto fronts for BWV 269 beside the single-objective GAs and Bach."""
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("svg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    mpl.rcParams["svg.fonttype"] = "none"

    def bits(row: dict) -> float:
        return sum(row["xent"].values()) / len(row["xent"])

    fronts = {}
    for f in sorted((EXPERIMENTS / "pareto/results/runs").glob("*.json")):
        r = json.loads(f.read_text())
        if r["chorale"] == "bach/bwv269" and r["seed"] == 0:
            fronts[r["genome"]] = r["front"]
    ga = {}
    for f in sorted((EXPERIMENTS / "style_fitness/results/runs").glob("*.json")):
        r = json.loads(f.read_text())
        if r["chorale"] == "bach/bwv269" and r["seed"] == 0:
            ga[r["config"]] = (r["violations"], bits(r))
    fit = json.loads((EXPERIMENTS / "style_fitness/results/fit.json").read_text())
    (bach,) = [b for b in fit["bach"] if b["chorale"] == "bach/bwv269"]
    fig, ax = plt.subplots(figsize=(7, 4), facecolor=SURFACE)
    _axes(ax, "BWV 269: Pareto fronts and single-objective runs (seed 0)", "Bits per token")
    ax.set_xlabel("Chorale-rule violations", color=MUTED)
    labels = {"fixed": "NSGA-II, note by note", "progression": "NSGA-II, chords first"}
    for k, (kind, front) in enumerate(sorted(fronts.items())):
        xs, ys = zip(*front, strict=True)
        ax.step(xs, ys, where="post", color=SERIES[k], linewidth=2, label=labels[kind])
        ax.plot(xs, ys, "o", color=SERIES[k], markersize=5)
    names = {"rules": "GA rules", "style": "GA style", "prog-rules": "GA chords-first rules",
             "prog-style": "GA chords-first style"}  # fmt: skip
    for config, (v, b) in ga.items():
        ax.plot([v], [b], "s", color=MUTED, markersize=5)
        ax.annotate(names[config], (v, b), xytext=(6, 0), textcoords="offset points",
                    va="center", color=INK, fontsize=8)  # fmt: skip
    _label(ax, bach["violations"], bits(bach), "Bach", SERIES[2])
    ax.legend(frameon=False, fontsize=8, loc="upper right", labelcolor=INK)
    fig.tight_layout()
    fig.savefig(STATIC / "gallery-pareto.svg", facecolor=SURFACE)


def chorale_figures() -> None:
    """Write the opening of chorale 1 (BWV 269) as SVG, and an evolved harmonization of it."""
    bach = load_chorale(1)
    opening = bach.bars(0, 4)
    (STATIC / "bwv269-opening.svg").write_text(opening.to_svg(pageWidth=1500)[0], encoding="utf-8")
    genome = FixedRhythmVoices(bach)
    ga = GeneticAlgorithm(
        genome,
        chorale_rules(aggregate="penalty", interior_cadences=False),
        GAConfig(population=100, generations=300),
        seed=0,
    )
    evolved = ga.run().best.with_metadata(title="BWV 269 soprano, evolved lower voices")
    svg = evolved.bars(0, 4).to_svg(pageWidth=1500)[0]
    (STATIC / "bwv269-evolved.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
