"""Sphinx configuration for the MusicAI documentation."""

import musicai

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
nitpicky = True

autosummary_generate = True
autodoc_typehints = "none"  # numpydoc renders types from the docstrings
numpydoc_show_class_members = False
numpydoc_xref_param_type = True
# "all" plus names = run all checks except those named
numpydoc_validation_checks = {"all", "GL01", "SA01", "ES01"}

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
