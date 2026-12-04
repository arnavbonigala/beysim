# beysim

[![tests](https://github.com/arnavbonigala/beysim/actions/workflows/tests.yml/badge.svg)](https://github.com/arnavbonigala/beysim/actions/workflows/tests.yml)
[![docs](https://github.com/arnavbonigala/beysim/actions/workflows/docs.yml/badge.svg)](https://arnavbonigala.github.io/beysim/)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

**[Documentation](https://arnavbonigala.github.io/beysim/)** · [Install](https://arnavbonigala.github.io/beysim/install.html) · [Your first bey](https://arnavbonigala.github.io/beysim/guide-first.html) · [CLI reference](https://arnavbonigala.github.io/beysim/ref-cli.html) · [MCP tools](https://arnavbonigala.github.io/beysim/ref-mcp.html)

A design suite for Beyblades. Build a bey from any stock part or your own CAD, battle it in a MuJoCo physics simulation, tune it against real launches, and export files ready for metal 3D printing. Runs on macOS and Windows.

![A battle replay in beysim's Simulate workspace, with the timeline, spin and tilt graphs and a results table](docs/assets/img/battle.jpg)

<p align="center"><i>A battle replay: per-bey rpm, every hit with its force in newtons, and spin and tilt over time.</i></p>

## Highlights

- **Every stock bey**: 277 Metal Saga, 911 Burst and 296 Beyblade X beys with their published weights, gimmicks and modes. [Catalog](https://arnavbonigala.github.io/beysim/design-catalog.html)
- **Your own CAD**: import STL, STEP, 3MF, OBJ and GLB from Fusion 360, Onshape or SolidWorks, with a [live link](https://arnavbonigala.github.io/beysim/guide-cad.html) that re-imports, checks and battles every save.
- **CAD built in**: constrained sketches, extrude, revolve, fillet, patterns and booleans, driven by [variables](https://arnavbonigala.github.io/beysim/design-variables.html). Exports STEP.
- **Physics battles** of 2 to 6 beys with 3D replays, rpm, tilt, energy and every impact recorded. [Battles](https://arnavbonigala.github.io/beysim/guide-battles.html)
- **Burst locks and Xtreme Dash** simulated from the torque at the layer and the bit on the gear rail. [Burst](https://arnavbonigala.github.io/beysim/design-burst.html) · [X](https://arnavbonigala.github.io/beysim/design-x.html)
- **An optimizer** that searches your design's numbers for spin time or win rate while every candidate stays legal. [Optimizer](https://arnavbonigala.github.io/beysim/guide-optimize.html)
- **Calibration** from stopwatch times, a phone recording of the spin, an overhead video or a log of real match results. [Calibrate](https://arnavbonigala.github.io/beysim/guide-calibrate.html)
- **FEA and print planning**: stress and fatigue life per part under a real battle hit, shrink compensation, print orientation, supports and machining. [Make](https://arnavbonigala.github.io/beysim/guide-make.html)
- **Competitive play** on WBO rulesets: deck legality, meta ratings with tier lists, a deck builder and full match simulation. [Compete](https://arnavbonigala.github.io/beysim/guide-compete.html)
- **Agents and scripts**: a 72-tool MCP server, a command line with JSON output, an HTTP API and a Python console. [Agents](https://arnavbonigala.github.io/beysim/guide-agents.html)

## Install

You need [Python 3.11 or newer](https://www.python.org/downloads/).

```
git clone https://github.com/arnavbonigala/beysim.git
```

Then double-click `beysim.command` on macOS or `beysim.bat` on Windows. The first launch installs the packages beysim needs, which takes a few minutes. From a terminal:

```
cd beysim
python3 -m pip install -r requirements.txt
python3 beysim.py gui
```

See the [installation guide](https://arnavbonigala.github.io/beysim/install.html) for details.

## A quick tour

Every feature in the app also works from the command line. Start from a stock bey, swap a part and battle it:

```console
$ python3 beysim.py new --catalog storm-pegasus-105rf-bb-28
created storm-pegasus-105rf

$ python3 beysim.py swap storm-pegasus-105rf track C145
storm-pegasus-105rf: swapped in track C145

$ python3 beysim.py battle storm-pegasus-105rf stock-defense -n 8 --quality fast
battle 1: Stock Defense wins (Storm Pegasus 105RF toppled) at 10.06s, 0 hits
...
Storm Pegasus 105RF: 0 wins (0%), 0 points
Stock Defense: 8 wins (100%), 8 points  [toppled 6, spin-out 2]
draws 0, average 7.26s and 2.2 hits, peak impact 98.2 N
```

Solve stress in its parts and write a manufacturing package for binder-jet steel:

```console
$ python3 beysim.py fea storm-pegasus-105rf --part wheel --rpm 9000
Storm Pegasus 105RF: OK at 9000 rpm, 60 N hit on the wheel (reference)
  OK    wheel: 14.8 MPa peak von Mises, SF 14.21 vs 210 MPa yield, 0.0012 mm max displacement, fatigue life unlimited

$ python3 beysim.py manufacture storm-pegasus-105rf --process binder_jet -o pegasus.zip
wrote pegasus.zip (tip, wheel, ring, face, track, claw_1, claw_2, claw_3)
```

Give an AI agent the whole suite:

```console
$ claude mcp add beysim -- python3 /path/to/beysim/beysim.py mcp
```

Add `--json` to any command for machine-readable output. See the [CLI reference](https://arnavbonigala.github.io/beysim/ref-cli.html) for all 50 commands.

## Documentation

The [documentation](https://arnavbonigala.github.io/beysim/) has a getting started walkthrough, task guides for each workspace, and a full reference for the app, the command line and the MCP tools. The same reference is built into the app under **Help** (F1).

## How accurate is it

Mass and inertia come from exact geometry and published weights. Contact runs in MuJoCo at a 50 to 100 µs step, with each part colliding as convex pieces within 15% of its true volume. Stock part shapes are built from each part's type and dimensions, and flat tip friction depends on how much of the flat touches the floor, so beysim ships [calibration](https://arnavbonigala.github.io/beysim/guide-calibrate.html) that fits both to your own beys. See [How accurate it is](https://arnavbonigala.github.io/beysim/accuracy.html).

## Contributing

Bug reports, measurements from real beys and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the layout of the repository and how to run the tests.

## License

beysim is free software under the [GNU Affero General Public License v3](LICENSE).

Stock part data comes from the [Beyblade Wiki](https://beyblade.fandom.com/) under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). [three.js](https://threejs.org/) is MIT licensed, and Source Sans 3 and Source Code Pro are under the SIL Open Font License. Beyblade is a trademark of Takara Tomy and Hasbro; beysim is an independent project with no affiliation to either.
