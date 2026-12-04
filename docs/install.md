# Installation

beysim runs on macOS and Windows with Python 3.11 or newer. Linux works from a terminal.

## Get Python

Install Python 3.11 or newer from [python.org](https://www.python.org/downloads/). On Windows, tick **Add python.exe to PATH** in the installer.

## Get beysim

Download the code from GitHub as a ZIP and unzip it, or clone it:

```
$ git clone https://github.com/arnavbonigala/beysim.git
```

## Start it

| System | Do this |
| --- | --- |
| macOS | Double-click `beysim.command` |
| Windows | Double-click `beysim.bat` |
| Any | `python3 beysim.py gui` from a terminal |

The first launch creates a virtual environment in `venv/` and installs the packages beysim needs (MuJoCo, NumPy, SciPy, trimesh, manifold3d, PyAV and a few more). That takes a few minutes. Every launch after that opens the app straight away in its own window.

To install the packages yourself:

```
$ python3 -m venv venv
$ venv/bin/pip install -r requirements.txt pywebview
$ venv/bin/python beysim.py gui
```

Without `pywebview`, beysim opens in your default browser.

## Your workspace

Designs, saved stadiums, preferences, calibration and logs live in `~/beysim`. Set `BEYSIM_HOME` to keep them somewhere else. See [File formats and folders](#formats) for the layout.

## If it does not start

Run `python3 beysim.py gui` in a terminal to see the error, and check `python3 --version` reports 3.11 or newer. See [Troubleshooting](#troubleshooting).

## Next

Follow [Your first bey](#guide-first) for a ten minute walkthrough.
