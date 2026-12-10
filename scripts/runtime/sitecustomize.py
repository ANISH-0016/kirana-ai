"""Opt-in bootstrap for hosts that block copied venv executables (Windows WDAC)."""
import site
from pathlib import Path
site.addsitedir(str(Path(__file__).resolve().parents[2] / '.venv' / 'Lib' / 'site-packages'))
