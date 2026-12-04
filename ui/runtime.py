"""Locate bundled Tcl/Tk scripts through resolved Windows Python junctions."""
import os
from pathlib import Path
import sys


def configure_tk() -> None:
    # uv's version-independent Python junction can confuse Tcl's own path lookup.
    # Use only scripts belonging to this interpreter, never another installation.
    base = Path(sys.base_prefix).resolve() / "tcl"
    for variable, directory, filename in (
        ("TCL_LIBRARY", "tcl8.6", "init.tcl"),
        ("TK_LIBRARY", "tk8.6", "tk.tcl"),
    ):
        candidate = base / directory
        if not os.environ.get(variable) and (candidate / filename).is_file():
            os.environ[variable] = str(candidate)
