"""Sphinx configuration for the MusicAI documentation."""

import enum

import musicai
import musicai.evo
import musicai.fitness
import musicai.score
import musicai.theory

project = "MusicAI"
author = "The MusicAI Developers"
copyright = "2026, The MusicAI Developers"
version = release = musicai.__version__

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "sphinx.ext.mathjax",
    "sphinx.ext.viewcode",
    "numpydoc",
    "myst_parser",
    "sphinx_copybutton",
]

source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
exclude_patterns = ["_build"]
templates_path = ["_templates"]
nitpicky = True

autosummary_generate = True
autodoc_typehints = "none"  # numpydoc renders types from the docstrings
numpydoc_show_class_members = False
numpydoc_xref_param_type = True
numpydoc_xref_ignore = {"of", "or", "optional", "default", "to", "shape"}
numpydoc_xref_aliases = {
    **{name: f"musicai.theory.{name}" for name in musicai.theory.__all__},
    **{name: f"musicai.score.{name}" for name in musicai.score.__all__},
    **{name: f"musicai.fitness.{name}" for name in musicai.fitness.__all__},
    **{name: f"musicai.evo.{name}" for name in musicai.evo.__all__},
    "Path": "pathlib.Path",
    "Fraction": "fractions.Fraction",
    "mapping": "collections.abc.Mapping",
    "sequence": "collections.abc.Sequence",
    "iterable": "collections.abc.Iterable",
}
# "all" plus names = run all checks except those named
# EX01 is replaced by tests/test_docstrings.py, which requires Examples on classes, methods
# and functions but not on simple properties.
numpydoc_validation_checks = {"all", "GL01", "SA01", "ES01", "EX01"}
# Enum members are documented as attributes, and Protocols have no constructor, so neither
# has constructor parameters to document.
numpydoc_validation_exclude = {
    rf"\.{name}$"
    for module in (musicai.theory, musicai.score, musicai.fitness, musicai.evo)
    for name in module.__all__
    if isinstance(obj := getattr(module, name), type)
    and (issubclass(obj, enum.Enum) or getattr(obj, "_is_protocol", False))
} | {
    # Rule and operator identifiers are class constants described on the base class, and
    # each rule's check() inherits the documentation of Rule.check.
    r"\.(name|description|kind)$",
    r"^musicai\.fitness\.(donnelly2011\.|form\.)?(?!Rule\.)\w+\.check$",
    # Each viewpoint's sequences() inherits the documentation of Viewpoint.sequences.
    r"^musicai\.fitness\.(?!Viewpoint\.)\w+\.sequences$",
    r"^musicai\.fitness\.form\.\w+\.(length|hold)$",
    r"^musicai\.fitness\.donnelly2011\.\w+\.(largest|longest|ranges)$",
    r"^musicai\.evo\.(donnelly2011|revisited)\.(Config|Individual|Generation|Result)\.\w+$",
    # Dataclass fields are documented in the class's Parameters section.
    r"^musicai\.(fitness|evo)\.(Violation|RuleResult|MelodicMotion|Report|Token|GAConfig|Result"
    r"|GenerationStats|Individual)\.\w+$",
    # These dataclasses list their fields under Attributes.
    r"^musicai\.analysis\.Harmony(\.\w+)?$",
    r"^musicai\.io\.dcml\.AttachedNote(\.\w+)?$",
    r"^musicai\.io\.ariatokens\.TokenNote(\.\w+)?$",
    # The DCML export helpers do not yet follow the full docstring standard.
    r"^musicai\.io\.dcml_export\.",
}

# music21 and DEAP have no intersphinx inventory, so their types are named but not linked.
nitpick_ignore_regex = [
    ("py:(class|obj)", r"(music21|deap)\..*"),
    # The DCML docstrings name helpers by their module path or as internal functions.
    ("py:(mod|func|obj)", r"(musicai\.io\.dcml(\.(attach|read_table))?|AttachedNote|read_table)"),
]

myst_enable_extensions = ["colon_fence", "deflist", "dollarmath"]
myst_heading_anchors = 3

intersphinx_mapping = {"python": ("https://docs.python.org/3", None)}

html_theme = "pydata_sphinx_theme"
html_title = f"MusicAI {version}"
html_static_path = ["_static"]
html_theme_options = {
    "github_url": "https://github.com/Soundbendor/musicai",
    "navbar_end": ["theme-switcher", "navbar-icon-links"],
    "show_toc_level": 2,
}
