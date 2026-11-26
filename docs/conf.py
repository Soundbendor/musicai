"""Sphinx configuration for the MusicAI documentation."""

import enum

import musicai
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
    for name in musicai.theory.__all__
    if isinstance(obj := getattr(musicai.theory, name), type)
    and (issubclass(obj, enum.Enum) or getattr(obj, "_is_protocol", False))
}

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
