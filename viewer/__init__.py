"""Readings for the website. The same code runs in scripts/build_demo.py and in the browser.

The rules are in docs/display_rules.md and measure.py. They are for this website only: the model v7
uses the measurements in ctg/. measure.py, hour.py and open_file.py also run in Pyodide, so they
must not import pandas, wfdb or scikit-learn. header.py is for the build only.
Research only, not for clinical use.
"""
