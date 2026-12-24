"""Documentation policy: every public class, method and function has a runnable example.

Simple properties only need a summary line (numpydoc's own validation checks the rest of
the format when the docs build).
"""

import enum
import importlib
import inspect
import pkgutil
from collections.abc import Sequence
from types import ModuleType

import pytest

import musicai


def _public_modules() -> list[ModuleType]:
    """Every public module that declares ``__all__``, found by walking the package.

    Walking (instead of a hand-written list) means a new module is checked as soon as it exists.
    """
    names = [m.name for m in pkgutil.walk_packages(musicai.__path__, "musicai.")]
    public = [n for n in names if not any(part.startswith("_") for part in n.split("."))]
    modules = [importlib.import_module(n) for n in public]
    return [m for m in modules if hasattr(m, "__all__")]


def _unique(objects: Sequence[object]) -> list[object]:
    """Drop repeats: a name re-exported by a parent package is checked once."""
    seen: set[int] = set()
    out: list[object] = []
    for o in objects:
        if id(o) not in seen:
            seen.add(id(o))
            out.append(o)
    return out


MODULES = _public_modules()

# Audit 4 (A4-P5): modules this test did not reach before it walked the package. Each name
# below still lacks an Examples section. Remove a name when its example is written (the
# marks are not strict, so a fixed entry passes; do not add new names here).
KNOWN_GAPS = frozenset(
    {
        "musicai.analysis.Harmony",
        "musicai.analysis.analyze",
        "musicai.analysis.local_keys",
        "musicai.examples.Elite",
        "musicai.examples.bach_style",
        "musicai.examples.from_dict",
        "musicai.io.ariatokens.TokenNote",
        "musicai.io.ariatokens.match_notes",
        "musicai.io.ariatokens.tokenize_notes",
        "musicai.io.dcml.AttachedNote",
        "musicai.io.dcml.read_score_marks",
        "musicai.io.dcml.unroll",
        "musicai.io.dcml_export.frames",
        "musicai.io.dcml_export.midi_schedule",
        "musicai.io.dcml_export.midi_times",
        "musicai.io.dcml_export.ramp_tempo_map",
        "musicai.io.dcml_export.read_text_spans",
        "musicai.io.dcml_export.seconds",
        "musicai.io.dcml_export.read_tempo_map",
        "musicai.io.dcml_export.read_tremolos",
        "musicai.io.dcml_export.render_audio",
        "musicai.io.dcml_export.seconds_map",
        "musicai.io.dcml_export.spans",
        "musicai.io.dcml_export.tempo_for_piece",
        "musicai.io.dcml_export.tie_heads",
        "musicai.io.dcml_export.timed_notes",
        "musicai.io.dcml_export.write_manifest",
        "musicai.io.dcml_export.write_midi",
        "musicai.io.dcml_export.write_tsv",
    }
)


def _params(objects: Sequence[object]) -> list[object]:
    """Parametrize ``objects``, marking the known gaps as expected failures."""
    out: list[object] = []
    for o in objects:
        name = f"{o.__module__}.{o.__qualname__}"  # type: ignore[attr-defined]
        gap = pytest.mark.xfail(reason="A4-P5: no Examples section yet", strict=False)
        out.append(pytest.param(o, id=o.__name__, marks=gap if name in KNOWN_GAPS else ()))  # type: ignore[attr-defined]
    return out


PUBLIC = _unique([getattr(m, n) for m in MODULES for n in m.__all__])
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


@pytest.mark.parametrize("func", _params(FUNCTIONS))
def test_functions_have_examples(func: object) -> None:
    doc = inspect.getdoc(func)
    assert doc is not None
    assert "Examples\n" in doc


@pytest.mark.parametrize("cls", _params(CLASSES))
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
