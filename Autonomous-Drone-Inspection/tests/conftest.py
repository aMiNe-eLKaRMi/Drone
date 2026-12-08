"""Shared test setup (A-19 / RI-12): plots are written to files, never to a
display, so the suite runs headless without MPLBACKEND set by hand."""
import os

os.environ.setdefault('MPLBACKEND', 'Agg')
