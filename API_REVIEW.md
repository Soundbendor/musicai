# API review before the first release (2026-12-02)

A pass over every public name (`__all__` of `musicai.theory`, `.score`, `.io`, `.fitness`,
`.evo` and the `evo` submodules: 206 names) looking for what would be awkward to change
after a release. Nothing here is a bug; each item is a proposal for the PI.

**Status (PI, 2026-12-02): all *do* items accepted and done (decision 78).** For the *ask*
items: D1 is documented (rates left as they are, so results reproduce), S4 is documented
as a limit, P1 waits for the release. Items marked
**do** are small and safe, so they are recommended before 0.1.0; **ask** needs a decision;
**keep** was considered and left as is.

## Names

| # | Item | Proposal |
|---|---|---|
| N1 | `musicai.fitness.Function` (tonic, subdominant, dominant) | **do**: rename `HarmonicFunction`; "Function" reads as a callable and collides with `typing` vocabulary. Keep `Function` as a deprecated alias until 0.2. |
| N2 | `musicai.io.chorales()` returns names, `load_chorale()` loads one | **keep**: short and documented; `chorale_names()` would be clearer but the pair reads well. |
| N3 | Genome-specific operators: `OnePoint`/`ProgressionOnePoint`, `Repair`/`ProgressionRepair`, `Mutation`/`ProgressionMutation` | **keep**: parallel names make the pairing obvious; namespacing them would add imports. |
| N4 | `musicai.evo.pymoo.run`, `musicai.evo.deap.run` share the name `run` | **keep**: each module is imported by name (`pymoo.run`), as in the guide. |
| N5 | Interval constants include `n2`, `n3`, `n6`, `n7` (neutral) beside `m2`/`M2` | **keep**: needed for quarter-tone work; documented in the theory guide. |

## Signatures and types

| # | Item | Proposal |
|---|---|---|
| S1 | `ProgressionVoicing(numerals: object = None)` and `NumeralPrior.fit(numerals: object = None)` | **do**: type as `Callable[[Key], Sequence[str]] \| None`; `object` hides the contract from users and type checkers. |
| S2 | `musicai.evo.pymoo.run(mutations: Sequence[Any], crossover: Any, repair: Any)` | **do**: use the same operator types as `GeneticAlgorithm` and `MapElites`. |
| S3 | Search entry points take `FixedRhythmVoices \| ProgressionVoicing`, not the exported `Genome` protocol | **keep** for now: the initializers (`harmonic`, `tonic`) and operators are genome-specific, so a third-party genome also needs its own operators. Document this in the guide; revisit if someone writes a genome. |
| S4 | `deap.run` and `deap.toolbox` accept only `FixedRhythmVoices` | **ask**: extend to `ProgressionVoicing` (small) or document the limit. The DEAP adapter exists for the 2011 reproduction, which uses only the fixed-rhythm genome. |

## Defaults

| # | Item | Proposal |
|---|---|---|
| D1 | `crossover_rate`: `GAConfig` 0.8, `MapElites` 0.5, `pymoo.run` 0.9 | **ask**: unify (0.8) or document why each differs; they were set separately as each method was added. |
| D2 | `generations`: `GAConfig` and `pymoo.run` 200; the GA and NSGA-II experiments use 300 | **keep**: 200 is a fine interactive default; experiments set it explicitly. |
| D3 | `GAConfig.init = "harmonic"`, but the M4 chords-first runs used `"tonic"` | **keep**: harmonic is right with `bach_prior()` (decision 76) and for the fixed-rhythm genome. |
| D4 | `chorale_rules(aggregate="ratio")` | **keep**: ratio stays in [0, 1]; `penalty` is documented and used where violations are counted. |
| D5 | `ProgressionVoicing(prior=None)` | **keep** (decision 76): the genome stays style-neutral; `bach_prior()` is one call away. |

## Packaging

| # | Item | Proposal |
|---|---|---|
| P1 | Version `0.0.1.dev0` | **ask** at release: first public version `0.1.0` (or `0.1.0a1` as a pre-release). **Settled:** 0.8.0, a tagged preliminary release (decision 80). |
| P2 | `musicai/evo/data/bach_prior.json` must ship in the wheel | **do**: it does (checked by building a wheel, 2026-12-02); add a CI step that builds the wheel and checks for it, so a packaging change cannot drop it. |
| P3 | Top-level `musicai` exports only `__version__` | **keep**: subpackages are the documented entry points. |
