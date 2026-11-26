# Development

## Design documents

The design lives in the repository root:

- [PROPOSAL.md](https://github.com/Soundbendor/musicai/blob/main/PROPOSAL.md): the full design
- [DECISIONS.md](https://github.com/Soundbendor/musicai/blob/main/DECISIONS.md): the log of
  settled decisions, which takes precedence over the proposal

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

## Conventions

- **Docstrings** follow [numpydoc](https://numpydoc.readthedocs.io/en/latest/format.html). Every
  public object has Parameters, Returns, Raises (where relevant) and at least one runnable
  Examples section.
- **Algebraic laws** are stated in the docs and checked with Hypothesis property tests.
- **Types**: fully annotated, and `mypy --strict` clean.
- **Immutability**: public value types are frozen and hashable.
