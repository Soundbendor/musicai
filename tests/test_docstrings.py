"""Documentation policy: every public class, method and function has a runnable example.

Simple properties only need a summary line (numpydoc's own validation checks the rest of
the format when the docs build).
"""

import enum
import inspect

import pytest

import musicai.evo
import musicai.evo.donnelly2011
import musicai.evo.gp
import musicai.evo.pymoo
import musicai.evo.qd
import musicai.evo.revisited
import musicai.fitness
import musicai.fitness.donnelly2011
import musicai.fitness.form
import musicai.fitness.revisited
import musicai.io
import musicai.score
import musicai.theory

MODULES = [
    musicai.theory,
    musicai.score,
    musicai.io,
    musicai.fitness,
    musicai.fitness.donnelly2011,
    musicai.fitness.form,
    musicai.fitness.revisited,
    musicai.evo,
    musicai.evo.donnelly2011,
    musicai.evo.gp,
    musicai.evo.pymoo,
    musicai.evo.qd,
    musicai.evo.revisited,
]
PUBLIC = [getattr(m, n) for m in MODULES for n in m.__all__]
CLASSES = [o for o in PUBLIC if inspect.isclass(o)]


def _methods(cls: type) -> list[tuple[str, object]]:
    out: list[tuple[str, object]] = []
    for name, attr in vars(cls).items():
        if name.startswith("_"):
            continue
        func = attr.__func__ if isinstance(attr, classmethod | staticmethod) else attr
        if inspect.isfunction(func):
            out.append((f"{cls.__name__}.{name}", func))
    return out


METHODS = [m for cls in CLASSES if not issubclass(cls, enum.Enum) for m in _methods(cls)]
METHODS += [m for cls in CLASSES if issubclass(cls, enum.Enum) for m in _methods(cls)]


FUNCTIONS = [o for o in PUBLIC if inspect.isfunction(o)]


@pytest.mark.parametrize("func", FUNCTIONS, ids=lambda f: f.__name__)
def test_functions_have_examples(func: object) -> None:
    doc = inspect.getdoc(func)
    assert doc is not None
    assert "Examples\n" in doc


@pytest.mark.parametrize("cls", CLASSES, ids=lambda c: c.__name__)
def test_classes_have_examples(cls: type) -> None:
    assert cls.__doc__ is not None
    assert "Examples\n" in inspect.cleandoc(cls.__doc__)


@pytest.mark.parametrize(("name", "func"), METHODS, ids=[n for n, _ in METHODS])
def test_methods_have_examples(name: str, func: object) -> None:
    doc = inspect.getdoc(func)
    assert doc is not None, f"{name} has no docstring"
    assert "Examples\n" in doc, f"{name} has no Examples section"


@pytest.mark.parametrize("cls", CLASSES, ids=lambda c: c.__name__)
def test_properties_have_summaries(cls: type) -> None:
    for name, attr in vars(cls).items():
        if isinstance(attr, property) and not name.startswith("_"):
            assert attr.__doc__, f"{cls.__name__}.{name} has no docstring"
