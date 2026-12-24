# Development

## Setting up

```bash
pip install -e ".[dev]"
```

## Checks

Every change must pass the same checks as CI:

```bash
ruff check . && ruff format --check .
mypy
pytest
sphinx-build -W --keep-going -b html docs docs/_build/html
```

`pytest` also runs every docstring example in `src/` and every `>>>` example in `docs/`.
Set `HYPOTHESIS_PROFILE=ci` for the longer property-test run used in CI.

Three tests need local resources and are skipped in CI. The DCML corpus test runs when
`MUSICAI_DCML_DIR` points at a local clone of the corpus. The audio render test runs when
`MUSICAI_SOUNDFONT` and `MUSICAI_FLUIDSYNTH` are set. The token matching test runs when
`ariautils` is installed. Run them by hand after a change to `musicai.io.dcml`,
`musicai.io.dcml_export` or `musicai.io.ariatokens`.

## Conventions

- **Docstrings** follow [numpydoc](https://numpydoc.readthedocs.io/en/latest/format.html). Every
  public object has Parameters, Returns, Raises (where relevant) and at least one runnable
  Examples section.
- **Algebraic laws** are stated in the docs and checked with Hypothesis property tests.
- **Types**: fully annotated, and `mypy --strict` clean.
- **Immutability**: public value types are frozen and hashable.
