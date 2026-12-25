# Experiments

Scripts behind the results quoted in the documentation. They are not part of the installed package and are not
covered by the test suite. Each script's module docstring says what it does and how to run it. Most need the `io`
extra and the Bach chorales that ship with music21. Scripts that read other corpora take the corpus folder from an
environment variable named in the script.

Each folder's `results/` holds the summary tables (`summary.md` and small JSON files). The per-run outputs
(`results/runs/`, scores, fitted models) are written by the scripts and are not tracked.

| Folder | What it does |
|---|---|
| `reproduce_2011/` | Runs the genetic algorithm of Donnelly and Sheppard (2011) with the paper's settings. |
| `revisited/` | Compares the revisited GA with the 2011 GA on one yardstick. |
| `bach_calibration/` | Scores every Bach chorale with the default chorale rules, to calibrate the rules. |
| `chorale_harmonizer/` | Harmonizes Bach chorale sopranos with a note-level genome and the chorale rules. |
| `style_fitness/` | Fits n-gram style models on Bach and uses them as fitness for the harmonizer. |
| `pareto/` | NSGA-II fronts of rule violations against style surprisal. |
| `map_elites/` | MAP-Elites archives of harmonizations by harmonic rhythm and motion. |
| `progression_fixes/` | A Bach prior and a cadence rule for the chords-first genome. |
| `judge/` | Held-out judges (a small transformer and an n-gram model) and reruns of the main searches scored by them. |
| `representation/` | The same pipeline on a fresh split with twenty test chorales and ten seeds, with paired tests. |
| `harmonizers/` | Comparison with a rule-based baseline and two retrained neural harmonizers. |
| `romanalysis/` | Fitting and scoring of the key and chord analysis in `musicai.analysis`. |
| `teaching/` | Draft checkers for species counterpoint and figured bass, with the source texts they follow. |
