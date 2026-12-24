# The 2011 GA, revisited

The composer of {doc}`donnelly2011` with three changes: operators credited by the
improvement their children make, a fitness with voice-leading and form rules added, and a
fixed budget of generations. See {doc}`/user_guide/revisiting_2011` for the experiment.

## Form rules (`musicai.fitness.form`)

```{eval-rst}
.. automodule:: musicai.fitness.form
   :no-members:

.. currentmodule:: musicai.fitness.form

.. autosummary::
   :toctree: generated

   TargetLength
   EndTogether
   FinalDownbeat
```

## Fitness (`musicai.fitness.revisited`)

```{eval-rst}
.. automodule:: musicai.fitness.revisited
   :no-members:

.. currentmodule:: musicai.fitness.revisited

.. autosummary::
   :toctree: generated

   revisited_rules
   HarmonicCadence
   AdjacentCrossing
```

## Genetic algorithm (`musicai.evo.revisited`)

```{eval-rst}
.. automodule:: musicai.evo.revisited
   :no-members:

.. currentmodule:: musicai.evo.revisited

.. autosummary::
   :toctree: generated

   run
   Config
   Result
   Generation
   match_probabilities
```
