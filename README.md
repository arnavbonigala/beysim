# beysim

Design beyblades, test them in a physics simulation, and export files ready for metal 3D printing. beysim covers everything from stock Metal Saga beys to fully custom builds with moving parts, and it runs on Mac and Windows.

## Start it

| | |
|---|---|
| Mac | Double-click `beysim.command` |
| Windows | Double-click `beysim.bat` |

The first launch sets up Python packages, which takes a few minutes. You need Python 3.11 or newer from python.org. After that it opens straight into the app. Your beys live in `~/beysim/beys` (set `BEYSIM_HOME` to move it).

From a terminal: `python3 beysim.py gui`.

## What you can do

**Build a bey any way you like**
- Start from any of the 277 stock beys in the Metal Saga catalog (Metal Fusion, Metal Masters, Metal Fury, 4D, Hasbro releases). Every part uses its published weight.
- Swap any stock tip, track, fusion or 4D wheel, or energy ring into any bey.
- Make parts from the library and shape them with numbers: tips (six contact shapes or a profile you draw), tracks with wings, wheels (smooth, smash, upper, bumps), blades and spikes at any angle, rings, faces, discs, and any revolved profile.
- Drive a design from named variables: set `R = 19` once and write `r_out = "=R + 1"`, `height = "=R / 4"` anywhere. Expressions take arithmetic, `sqrt`, `sin`, `cos`, `tan` (degrees), `min`, `max`, `abs`, `round` and `pi`.
- Edit any part's cross-section as a profile. beysim traces the outline through the spin axis, you move the points, and the part becomes that revolve while keeping its place in the stack.
- Nudge any part with `shift` without taking it out of the automatic stack.
- Import your own CAD parts from Fusion 360, Onshape, SolidWorks or FreeCAD as STL, 3MF, STEP, OBJ or GLB. A whole assembly splits into parts automatically.
- Search Printables from inside the app and import community designs in one click, with author and license kept. Files from Thingiverse, Cults3D or MakerWorld import by dragging in the download.

**Give parts mechanisms**
- Free spinning or sliding parts: bearing tips, free wings, floating disks.
- Parts that move on command over the Core's 16 channels: tip height, extending blades, swing-out claws.
- Lockable parts and jumps.
- Automatic triggers: once spin drops below a speed (Final Drive), while spin stays above a speed (centrifugal claws, Jade's balls, Variares), once tilt passes an angle, or on every hard hit.
- Modes set before launch, like flipping a 4D frame.

**Check it**
- Mass, diameter with every moving part at full travel, height, and class rules (team, stock-style, open or your own limits).
- Balance: center of mass offset and principal axis tilt.
- The rpm where it wobbles out.
- Full mass properties per part and in total: mass, volume, density, center of mass, inertia tensor, principal moments and axes, radii of gyration.
- A collision view showing exactly what the physics engine touches: each part's convex pieces and the tip's contact sphere.
- Printability per part for the process you choose: thinnest wall, best print orientation and support area, and sealed voids that would trap powder.
- Durability per part: contact pressure at the hitting edge and bending at blade roots for a 60 N hit or the hardest hit from your battles, a safety factor against the material's yield, and a plain verdict with a fix, such as a thicker root or a stronger material.
- Balance correction: exactly where to add a tungsten counterweight or drill a hole, in one plane for the center of mass or two planes to cancel axis tilt too. One click adds the counterweights as real parts.
- Version history on every save, named snapshots, one-step restore, and a diff of any two versions with the change in mass, diameter, height, wobble speed and Iz.
- Side-by-side comparison of any beys, with the winner on each metric.

**Test it**
- Battles between 2 and 6 beys, with replays you can scrub, live rpm charts, finish types and impact forces in newtons.
- Recorded per bey every 0.05 s: rpm, tilt, position, horizontal speed, distance from the center and kinetic energy. Every impact records its peak force, when it peaked, and where it hit with the contact normal.
- Battles that reach the time limit are placed by spin left relative to each bey's own wobble-out speed.
- Stamina tests, round-robin tournaments, sweeps of any setting, and a combo finder that tries every combination of parts you pick and ranks them.
- Stadiums: bowl, cone, flat or any cross-section you draw, with tornado ridges, a center dimple, floor bumps, a tilted table, exit pockets, grip zones and floor stiffness. Presets include the BB-10 Attack Type, BB-46 Standard Type, Rip Grind and Lightning Force stadiums.
- Launch control per bey: rpm, style, tilt, spin direction, mode, and timed moves.

**Make it**
- Export one STL per part, oriented for printing, plus a report and the bey file.

## Optimizer

Pick the numbers you want tuned and a goal, and beysim searches the designs for you.

- **Knobs**: any number in the bey file, with a range. Variables are the natural choice (`variables.R=17:22`), and any dotted path works too, such as `parts.tip.mass` or `parts.wheel.params.r_out`. Add a step or mark a knob as whole numbers.
- **Goals**: longest spin (`stamina`), highest win rate against one or more opponents (`win_rate`), or a mix of both (`weighted`).
- **Limits**: every candidate must pass the bey's class rules, plus any limits you add on mass, diameter, height or wobble speed. Candidates that break a limit are rejected before any simulation runs, so they cost almost nothing.
- **Search**: a Latin hypercube batch covers the whole range first, then each round samples around the best design so far and narrows in as it stops improving. Every candidate runs with the same seeds, so differences in score come from the design.
- **Results**: candidates ranked by score with their knob values, spin time, win rate, mass, diameter and legality; the best score after each evaluation; how strongly each knob moves the score; and the best design, ready to save as a new bey.

With the stamina goal, a bey still spinning at the time limit scores its projected spin time, extending the run along its rpm decay down to its wobble speed, so long spinners still rank apart.

```
python3 beysim.py optimize my-bey --knob variables.R=17:22 --knob parts.tip.mass=0.5:2:0.25 --goal stamina --budget 40 --quality fast --limit max_diameter=44 --save-as "My Bey Tuned"
python3 beysim.py optimize my-bey --knob variables.R=17:22 --goal weighted --opponent stock-attack --opponent stock-defense --weight 0.3
```

## Launchers and launch variance

Real launches are never identical. beysim models the Metal Saga launchers (Light Launcher, Light Launcher 2, the Hasbro ripcord, the String Launcher and Beylauncher LR, plus the Launcher Grip and Angle Compass) and the person pulling them.

- **Launch rpm** comes from the pull. Hand speed through the gearing, pull energy (force times ripcord length, minus losses) and the launcher's ceiling all cap it. Pull energy spins up the bey and the launcher's own gears, so a heavy wheel with a large spin inertia launches slower from the same pull.
- **A person** is a launcher, a pull (`weak`, `normal`, `strong` or a force in newtons), a technique (`flat`, `bank` for a banking shoot, `sliding` for a sliding shoot, `angled` for a power launch), a consistency from 0 (first launch ever) to 1 (tournament blader) and a grip. Each run draws its rpm, tilt, sideways speed, aim and starting spot from that person. Runs with the same seed draw the same launches for every candidate, so comparisons stay fair.
- **Robustness** runs a bey over many sampled launches, against an opponent or solo. You get the win rate with a 95% confidence interval, spin time percentiles, which launch variable moves the result most, and a launch window: a grid of rpm against tilt showing where the bey wins.

Use `"launcher": "string_launcher"` or `"profile": {...}` in any launch. Numbers you set yourself, such as `rpm`, override the sampled ones.

```
python3 beysim.py launchers
python3 beysim.py robustness stock-attack --opponent stock-defense --launcher string_launcher --technique sliding --consistency 0.5 -n 40
```

## Stadium designer

Every stadium is a spec, and the physics floor is built from it exactly. Start from a preset with `"preset"` and change any field:

| Field | Meaning |
|---|---|
| `shape` | `bowl`, `cone`, `flat` or `profile` |
| `profile` | `[[r_mm, z_mm], ...]` from the center (r = 0) to the rim, smoothed with monotone cubic interpolation. Sets `radius` and `depth` |
| `radius`, `depth`, `wall` | Floor radius, rim height and wall height above the rim, mm |
| `pockets`, `pocket_width` | Number of exits in the wall and the angle each spans, degrees |
| `ridge` | `{r, height, width}` raised ring, or a list of them. This is the tornado ridge attack types ride along |
| `dimple` | `{r, depth}` center cup that holds stamina types in the middle |
| `bumps` | `{n, r, height, width, phase}` n domes spaced around radius r, or a list of rings, for rough floors |
| `slope_tilt` | `{deg, dir}` a tilted table: gravity leans `deg` degrees toward direction `dir` (0 = +x, 90 = +y) |
| `grip`, `grip_zones` | Floor grip multiplier, plus `[{r0, r1, grip}]` rings with their own grip |

The real stadium presets carry a `source` field with the measurements they come from. Save your own and use its name anywhere a stadium goes:

```
python3 beysim.py stadium list
python3 beysim.py stadium show bb10
python3 beysim.py stadium save my-arena '{"preset": "bb10", "dimple": {"r": 25, "depth": 3}, "slope_tilt": {"deg": 1, "dir": 90}}'
python3 beysim.py battle azrael stock-attack --stadium my-arena
```

Saved stadiums live as JSON in `~/beysim/stadiums/` (or `$BEYSIM_HOME/stadiums/`).

## How accurate is it

Mass and inertia come from the exact geometry and weights. Contact uses rigid-body physics (MuJoCo) at a 50 to 100 µs step. Each part collides as a set of convex pieces cut by angle, height and radius, which stays within 15 percent of the true volume for every library part. Point tips use contact mechanics for spin friction, and air drag uses the laminar spinning disc model.

Two things are approximate:
- **Stock part shapes** are built from each part's type and dimensions, not scans. Weights are the published ones.
- **Flat tip friction** depends on how much of the flat really touches the floor. Calibrate it: time a few real beys with a stopwatch, enter the times in Lab, then Calibrate, and beysim fits its friction model to your stadium and launcher.

Burst mechanics are not modeled yet.

## Design reports and sharing

A design report is one HTML file you can email, post in a team channel, or print to PDF from any browser. It opens with a cover (name, spin, class rules pass or fail, key stats) and a top and side drawing taken from the part meshes, then covers the parts table, full mass properties with the inertia tensor, rules and balance, durability verdicts, printability per part and the latest saved versions. Pass finished jobs and it adds battle win rates with the hardest hits, stamina percentiles with spin decay, robustness win rate with its confidence interval and launch window heatmap, and optimizer results with a convergence chart. Everything is inline, so it works offline and prints cleanly on A4 or Letter.

A `.bey` file packs a whole design into one share file: `bey.toml`, every part file it uses, a thumbnail if you add one, and a manifest with checksums. Opening one always creates a new bey next to your own, so nothing gets overwritten. Dropping a `.bey` into the normal import works too. Packages are checked before anything touches disk: unsafe paths, unknown file types, oversized or bomb-style zips, and files that fail their checksum are all refused.

```
python3 beysim.py report azrael -o azrael.html
python3 beysim.py --json battle azrael stock-attack -n 8 > battle.json
python3 beysim.py report azrael --job battle.json -o azrael.html
python3 beysim.py pack azrael -o azrael.bey
python3 beysim.py unpack azrael.bey
```

## For engineers

| You use | Do this |
|---|---|
| Fusion 360, Onshape, SolidWorks, FreeCAD | Export each part as STL or STEP in assembly position, spin axis on Z. Set "File up axis" to Y for SolidWorks' default. |
| Your CAD's FEA | beysim's durability check flags weak edges and blade roots in seconds. Confirm final strength numbers in FEA. |
| A print vendor | Send the STEP files from CAD plus beysim's REPORT.md. |
| KiCad | The Core electronics are their own project. Model the Core as a part (`core` template) so its mass counts. |

## Command line and agents

Every feature works from the command line, and `--json` makes any command print JSON:

```
python3 beysim.py list
python3 beysim.py catalog "storm pegasus"
python3 beysim.py new --catalog storm-pegasus-105rf-bb-28
python3 beysim.py swap storm-pegasus-105rf track C145
python3 beysim.py check azrael
python3 beysim.py battle azrael stock-attack -n 8 --rpm 6500,7900 --stadium attack
python3 beysim.py stamina azrael stock-stamina
python3 beysim.py tournament azrael striker stock-attack stock-defense
python3 beysim.py sweep azrael striker --path beys.0.rpm --values 5000,7000,9000
python3 beysim.py calibrate stock-attack:7000:31.5 stock-stamina:7000:140
python3 beysim.py import https://www.printables.com/model/77930
python3 beysim.py export azrael
python3 beysim.py durability azrael
python3 beysim.py balance azrael --apply
python3 beysim.py versions azrael diff
python3 beysim.py compare azrael stock-attack stock-stamina
python3 beysim.py report azrael -o azrael.html
python3 beysim.py pack azrael -o azrael.bey
```

`python3 beysim.py api properties '{"bid": "azrael"}'` prints the full mass properties, and `api part_profile` prints a part's outline.

To give an AI agent beysim, run `claude mcp add beysim -- python3 /path/to/beysim.py mcp`, or see [AGENTS.md](AGENTS.md).

## Tests

```
python3 -m unittest tests.test_beysim
```

The suite covers part geometry, loading, the rules and printability checks, the physics (spin decay, jump height against ballistics, triggers, free and locked parts, ring-outs, topples, battle royale), stadium physics (bowls pull beys to center, tornado ridges hold attack beys on their line, tilted tables shift the rest point downhill, dimples hold stamina beys, drawn profiles match the equivalent bowl, grip zones), saved stadiums, variables and expressions, mass properties, collision pieces, profile round trips, shift, recorded channels and impact fields, all 277 catalog beys and their modes, durability verdicts, counterweight balancing, version history, comparisons, design reports, .bey packages and their safety checks, workspace operations, importing, the MCP protocol and tools, the HTTP server and its routes, and the CLI.

Catalog data comes from the Beyblade fandom wiki; see `catalog/raw`. three.js is MIT licensed (`gui/vendor/THREE_LICENSE`).
