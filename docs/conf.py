"""Sphinx configuration for SentinelFlow documentation."""

project = "SentinelFlow"
copyright = "2024, TechCorp Security Operations"  # noqa: A001
author = "TechCorp Security Operations"
release = "1.0.0"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
]

templates_path = [".templates"]
exclude_patterns: list[str] = []

html_theme = "sphinx_rtd_theme"
html_static_path = [".static"]
