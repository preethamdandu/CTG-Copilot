"""Readings for the website. The same code runs in scripts/build_demo.py and in the browser.

Every rule comes from ctg/. This package only arranges the results. hour.py also runs
in Pyodide, so it must not import pandas, wfdb or scikit-learn. header.py is for the build only.
Research only, not for clinical use.
"""
