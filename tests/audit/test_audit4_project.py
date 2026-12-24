"""Fourth audit pass: project-level checks (exports, README examples, versions, tracked text)."""

import doctest
import importlib
import pkgutil
import re
import shutil
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

import musicai
import musicai.evo
import musicai.fitness
import musicai.score
import musicai.theory

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"


def _modules() -> list[ModuleType]:
    names = [m.name for m in pkgutil.walk_packages(musicai.__path__, "musicai.")]
    return [musicai, *(importlib.import_module(n) for n in names)]


MODULES = _modules()
PUBLIC_MODULES = [m for m in MODULES if not any(p.startswith("_") for p in m.__name__.split("."))]
WITH_ALL = [m for m in MODULES if hasattr(m, "__all__")]


def test_every_module_imports() -> None:
    assert len(MODULES) > 40


@pytest.mark.parametrize("module", WITH_ALL, ids=lambda m: m.__name__)
def test_all_names_resolve_and_are_unique(module: ModuleType) -> None:
    names = list(module.__all__)
    assert len(names) == len(set(names))
    missing = [n for n in names if not hasattr(module, n)]
    assert missing == []


@pytest.mark.parametrize("module", WITH_ALL, ids=lambda m: m.__name__)
def test_exported_callables_have_docstrings(module: ModuleType) -> None:
    bare = [
        n
        for n in module.__all__
        if callable(getattr(module, n)) and not (getattr(module, n).__doc__ or "").strip()
    ]
    assert bare == []


@pytest.mark.parametrize("module", PUBLIC_MODULES, ids=lambda m: m.__name__)
def test_public_modules_have_a_docstring(module: ModuleType) -> None:
    assert (module.__doc__ or "").strip()


@pytest.mark.parametrize("module", PUBLIC_MODULES, ids=lambda m: m.__name__)
def test_public_modules_declare_all(module: ModuleType) -> None:
    assert hasattr(module, "__all__")


def test_package_reexports_come_from_their_submodules() -> None:
    # A package's __all__ should not name something its submodules do not export.
    for package in (musicai.theory, musicai.score, musicai.fitness, musicai.evo):
        prefix = package.__name__ + "."
        exported: set[str] = set()
        for m in WITH_ALL:
            if m.__name__.startswith(prefix):
                exported.update(m.__all__)
        stray = sorted(set(package.__all__) - exported)
        assert stray == [], package.__name__


# ---------------------------------------------------------------- README and versions


def _readme_examples() -> str:
    # pytest collects docs/ but not README.md, and a closing code fence right after an
    # expected-output line would be read as output, so the fences are blanked here.
    lines = README.read_text(encoding="utf-8").splitlines()
    return "\n".join("" if line.startswith("```") else line for line in lines)


def test_readme_examples_run() -> None:
    text = _readme_examples()
    test = doctest.DocTestParser().get_doctest(text, {}, "README.md", str(README), 0)
    assert test.examples
    runner = doctest.DocTestRunner(optionflags=doctest.NORMALIZE_WHITESPACE | doctest.ELLIPSIS)
    result = runner.run(test, out=lambda _: None)
    assert result.failed == 0


def test_readme_status_line_names_the_current_version() -> None:
    text = README.read_text(encoding="utf-8")
    match = re.search(
        r"\*\*Status:\*\* preliminary release, in development \(version ([^)]+)\)", text
    )
    assert match is not None
    assert match.group(1) == musicai.__version__


def test_readme_install_line_pins_the_current_version() -> None:
    pins = re.findall(r"musicai@v(\d+\.\d+\.\d+)", README.read_text(encoding="utf-8"))
    assert pins
    assert set(pins) == {musicai.__version__}


def test_changelog_has_the_current_version() -> None:
    changelog = (ROOT / "docs" / "changelog.md").read_text(encoding="utf-8")
    assert re.search(rf"^## {re.escape(musicai.__version__)} ", changelog, flags=re.MULTILINE)


def test_demos_page_pins_the_current_version() -> None:
    pins = re.findall(r"`v(\d+\.\d+\.\d+)` tag", (ROOT / "DEMOS.md").read_text(encoding="utf-8"))
    assert pins
    assert set(pins) == {musicai.__version__}


# ---------------------------------------------------------------- tracked text


def _git_grep(pattern: str, *pathspec: str) -> list[str]:
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout")
    done = subprocess.run(
        [git, "grep", "-l", "-I", "-i", "-E", pattern, "--", *pathspec],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode not in (0, 1):
        pytest.skip("git grep is not usable here")
    return sorted(done.stdout.split())


# The scanned public-domain treatises contain arbitrary words; this file names the patterns.
_NOT_SOURCES = (".", ":!experiments/teaching/sources", ":!tests/audit/test_audit4_project.py")


def test_tracked_files_hold_no_machine_paths() -> None:
    assert _git_grep(r"/nfs/|/home/[a-z]|/Users/", *_NOT_SOURCES) == []


def test_internal_notes_are_not_tracked() -> None:
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout")
    done = subprocess.run([git, "ls-files"], cwd=ROOT, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        pytest.skip("git ls-files is not usable here")
    tracked = done.stdout.split("\n")
    internal = re.compile(
        r"(^|/)(PROPOSAL|DECISIONS|AUDIT|API_REVIEW|PLAN|WAITING-ON-[A-Z]+)\.md$"
        r"|__pycache__|\.pyc$|^logs/|^reference/|\.(sf2|wav)$"
    )
    assert [f for f in tracked if internal.search(f)] == []
