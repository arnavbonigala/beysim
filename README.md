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
- Version history on every save, named snapshots, one-step restore, a diff of any two versions with the change in mass, diameter, height, wobble speed and Iz, and one click to battle the current design against any earlier version.
- A live link to your CAD tool's export folder: every save in Fusion, Onshape or SolidWorks re-imports that part as a new version, runs the rule and fit checks, and battles the previous version.
- Imported colors and textures kept from GLB, OBJ, 3MF, PLY and STEP files, shown with the Original look display style.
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
- **Flat tip friction** depends on how much of the flat really touches the floor. Calibrate it: time a few real beys with a stopwatch, enter the times in the Calibrate panel, and beysim fits its friction model to your stadium and launcher.


## Calibrate from sound and video

Film a real launch and beysim tunes its physics to match it.

- **Spin from sound.** Drop in a phone recording (wav, m4a, mp3, aac, or a video's audio). beysim follows the spin tone through the whole spin and plots rpm over time, with the launch rpm, the spin time and a fitted spin-loss curve. Tell it how many sound pulses one turn makes (blades or attack-ring points that rub), or give a rough launch rpm and it works that out.
- **Paths from video.** Film the stadium from straight above. beysim finds the stadium edge (or you drag the circle onto it), tracks one or two beys, and draws their paths over the video. You get positions in millimetres, speed, distance from center, collision times, ring-outs and when each bey stopped moving.
- **Fit.** beysim simulates the same beys with the same launch and tunes tip friction, air drag, stadium grip and bounciness until the simulated spin decay, spin time, radius over time and hit count match the clip. Apply saves the tip friction to your calibration, grip and bounciness to a stadium named `calibrated`, and drag to each bey.

- **Real matches.** Log real results as wins by finish (ring-out, burst, spin, xtreme) for two beys in a stadium. Compare simulates every logged matchup and shows the real win rate with its 95% interval next to the simulated one, so you see exactly where the sim disagrees. Fit tunes tip friction, stadium grip and bounciness to make the real results most likely.

Open it from the Calibrate panel, or use the command line:

```
python3 beysim.py rpm-from-audio launch.m4a --contacts 3
python3 beysim.py track-video clash.mp4 --radius-mm 200
python3 beysim.py fit-media stock-attack --audio launch.m4a --video clash.mp4 --apply
python3 beysim.py matches add stock-attack stock-stamina ring-out=3 / spin=2 --stadium classic
python3 beysim.py matches compare
python3 beysim.py matches fit --fit tip_scale,grip --apply
```

Reading media files needs PyAV (`pip install av`), which the launcher installs. If a bey rests in one spot for most of the clip, track with `--background start` and start filming before the launch.

## Moving parts and tip wear

**Free-spinning parts.** Give any part `joint = "free_spin"` (a plastic bushing) or `joint = "bearing"` (ball bearings) and it becomes its own body on a hinge about the spin axis, with its own mass and inertia. Hits on a free ring spin the ring, and the body keeps its spin. A bearing tip stops on the floor while the body spins on, so floor friction barely drains it. Tune the bushing with `joint = { type = "free_spin", damping = 1e-8, friction = 2e-5 }` (N·m·s/rad and N·m). Stock bearing and free-spin parts (B:D, ES, EWD, EDS, AS, ED145, WA130, F230, Scythe's PC frame, Diablo's frame) get these joints automatically.

**Mode changes mid-battle.** Add `triggers = [{ when = "rpm_below", value = 3000, mode = "flat" }]` and the bey swaps to that mode during the battle. `when` is `rpm_below`, `rpm_above`, `time`, `impact_above` (N) or `spin_ratio_below` (share of launch spin). Every mode's geometry is built up front and switched on the fly, so a tip can grow taller, a frame can flip to absorb mode, or a wide tip can take over. Each switch lands in the result as a mode event with its time and reason, ready for the battle timeline.

**Spin steal.** Every battle reports how much spin each bey gained or lost per contact (`spin_transfer`), so you can see a free ring shrug off an opposite-spin grind or a rubber wheel drain an opponent.

**Tip wear.** Tips wear by Archard's law: worn volume = k × force × sliding distance / hardness. Every run records the sliding distance and normal force each tip sees, including the spinning contact patch. Wear (Make, then Tip Wear, or `beysim wear BEY --battles 20`) plays a tournament, cuts the tip down battle by battle, and re-runs stamina at each worn state: sharp tips flatten, flat tips lose height, rubber loses grip. Charts show worn volume, tip shape and stamina against battle number, and Create worn copy saves the worn bey as a new design. Material wear rates and hardness live in the library with their sources.

## Stress analysis and manufacturing

**FEA.** beysim meshes each part into quadratic tetrahedra and solves linear elasticity on it. The part is clamped where it seats on the shaft and against its neighbors in the stack. The load is the hardest hit from a battle, placed at the real contact point and direction from the simulation, plus the centrifugal pull at your launch rpm. You get peak von Mises stress, safety factor against the material's yield, displacement, the five worst hot spots and a fatigue life in battles, worked out from every hit in the battle with Goodman, a Basquin S-N curve and Miner's rule. Fatigue constants carry their source. The solver matches beam theory and the spinning-ring hoop stress within a few percent in the test suite, and a part solves in a few seconds. The stress map paints straight onto the model in the app. The numbers are estimates: print porosity, layer bonding and residual stress stay out of the model, so treat a thin margin as a reason to test.

**Print planning.** Pick a process and beysim plans every part for it:

- Shrink compensation per process with separate X/Y and Z factors and their sources. Binder-jet steel shrinks about 18% across the bed and 20% up the build; BASF Ultrafuse 316L wants 120% X/Y and 126% Z; Markforged Metal X, MIM feedstock, LPBF, resin, FDM and SLS each have their own.
- Orientation search over 160+ directions plus the flat faces of the hull, scored on overhang area, support volume, build height, plate contact and whether supports would land on the tip's contact surface or the attack faces.
- Column supports under every overhang, as a mesh you can preview and print.
- Machining stock on the shaft bore, the tip contact and the flat mating faces, with a shop list: ream the bore to H7, turn and polish the tip, face the mating surfaces flat.

Export writes one zip with a folder per part: the compensated, oriented print STL, the supports, a build 3MF with both, the finished STL, and a traveler in JSON and Markdown with the process, shrink factors, orientation, support volume, machining steps and FEA safety factors.

```
python3 beysim.py --json battle my-bey stock-attack -n 8 > battle.json
python3 beysim.py fea my-bey --battle-job battle.json
python3 beysim.py fea my-bey --part wheel --force 120 --rpm 9000
python3 beysim.py orient my-bey --process lpbf
python3 beysim.py manufacture my-bey --process binder_jet -o my-bey-binder-jet.zip
```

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

## CAD modeling

Any part can carry a feature history, the same way a Fusion 360 timeline works. Features run top to bottom on top of the part's template or imported file (or from nothing), and the result feeds mass, physics, collision pieces and print export like any other part.

- **Sketches** on the XY, XZ or YZ plane at any offset: lines, arcs, circles, rectangles, regular polygons and points, with construction geometry.
- **Constraints**: coincident, horizontal, vertical, parallel, perpendicular, tangent, equal, distance, radius, diameter, angle, fix, concentric, point on curve and symmetric. A least-squares solver places the geometry and reports the degrees of freedom left, constraints that repeat others, and constraints that conflict.
- **Features**: extrude (distance, symmetric, through all, draft taper), revolve, cut (extrude or revolve), hole, fillet and chamfer (top, bottom, all, outer or concave edges, or edges inside a height or radius band), shell, circular pattern, mirror, and booleans with another part or an imported STL or STEP file. Cutting a slot into an imported wheel takes two features.
- **Variables everywhere**: every number takes `=expressions`, so `distance = "=H"` rebuilds the part when `H` changes.
- **Timeline controls** in the app: add, reorder, suppress, edit and delete features, drag the rollback marker to see the part at any step, and read errors on the feature that caused them.
- **Tessellation tolerance** per part (`tolerance`, default 0.01 mm chord error).

The kernel is manifold3d, an exact mesh boolean engine that installs on every platform and Python version beysim supports.

**Fit checks.** `interference` measures the overlap volume and the minimum clearance between every pair of parts, with the location of each, and flags overlaps and gaps tighter than your print tolerance (0.15 mm by default). Parts that sit face to face in the stack report as contact.

**STEP export.** `step` writes an AP214 STEP file with one named solid per part, or a single part. Every part exports as a faceted solid with coplanar triangles merged into planar faces, which Fusion 360, SolidWorks, Onshape and FreeCAD open as solid bodies. Imported STL parts export the same way.

```
python3 beysim.py step my-bey -o my-bey.step
python3 beysim.py step my-bey --part wheel
python3 beysim.py interference my-bey --tolerance 0.2
```

## Competitive play

The Compete workspace turns the catalog into a tournament lab built on real World Beyblade Organization rules.

- **Rulesets**: WBO Metal Fight Standard, Limited and 4D, taken from the current WBO Metal Fight Rulebook. Every ban carries its reason, source and date, and the few that only the WBO wiki confirms are marked unverified. Burst has WBO Standard, GT, Limited and Classic with part legality per format, and X has the WBO Beyblade X format with Xtreme finishes. House formats cover No 4D, Takara Tomy only and Hasbro only for Metal and Burst, 2 point knock outs and an Open format for your own designs. Write your own in the custom ruleset editor: points per finish, match length, sets, battle type, deck size, duplicate rule, banned parts, beys and combinations, allowed series, systems and releases, stadium and launcher notes.
- **Legality**: each deck slot shows a live badge. beysim names every banned part, banned combination and repeated part, and knows that Hasbro retools like Cosmic (Hasbro) are different parts from their 4D originals, the way the WBO rules them.
- **Meta**: a round robin over any pool (the whole legal catalog, the top N, tags such as `attack` or `Metal Fury`, or your own list) within a battle budget. You get a win-rate heatmap, finish breakdowns, Bradley-Terry Elo ratings with 95% intervals, an S to D tier list and the best counters for every bey. Results are cached per bey and engine version, so a rerun only simulates new matchups.
- **Deck builder**: ranks legal 3-bey decks by the chance to win a full match against the field, computed exactly over every score state for the ruleset's battle type: 3on3 deck order, Pick 3 Choose 1, or the WBO Counter Battle with rematch or counter after each loss. Pick the best expected result or the safest one against counter-picks.
- **Match simulator**: plays a complete match in the physics engine with the real flow of the rules: deck order, points by finish, replayed draws, first to 3 or 5, and best of three sets, with a battle-by-battle log.

```
python3 beysim.py rulesets
python3 beysim.py legal lightning-l-drago-100hf-bb-43 storm-pegasus-105rf-bb-28 earth-eagle-145wd-bb-47 --ruleset wbo
python3 beysim.py meta --pool top30 -n 4 --budget 400
python3 beysim.py deck --ruleset wbo --pool top12
python3 beysim.py match lightning-l-drago-100hf-bb-43,storm-pegasus-105rf-bb-28,earth-eagle-145wd-bb-47 burn-phoenix-90wf,dark-wolf-df145fs-bb-29,flame-sagittario-c145s-bb-35
```

## For engineers

| You use | Do this |
|---|---|
| Fusion 360, Onshape, SolidWorks, FreeCAD | Export each part as STL or STEP in assembly position, spin axis on Z. Set "File up axis" to Y for SolidWorks' default. |
| Your CAD's FEA | beysim's durability check flags weak edges and blade roots in seconds. Confirm final strength numbers in FEA. |
| A print vendor | Send the STEP files from CAD plus beysim's REPORT.md. |
| KiCad | The Core electronics are their own project. Model the Core as a part (`core` template) so its mass counts. |

## Preferences, crash recovery, help and the console

**Preferences** cover display units, theme, menu bar style, the 3D view (antialiasing, shadows, pixel ratio, background, grid), mouse navigation presets for beysim, Blender, Fusion 360 and SolidWorks, every keyboard shortcut with conflict detection, default sim quality, time limit, stadium and launcher, worker processes, print tolerance, default process and material, and recovery settings. They apply live, live in `prefs.json`, and validate against a schema with types, ranges and descriptions. Jobs that leave quality, time or stadium unset take the defaults, and the worker count sizes the simulation pool.

**Crash recovery** keeps a journal of every saved config, unsaved drafts from the app and a record of every running job in `.journal/`, with a session lock and heartbeat. If beysim closes without a clean shutdown, the next start lists edits newer than the bey file, drafts and interrupted jobs, and restores or reruns what you pick. Server and client errors go to `logs/beysim.log` with rotation.

**Help** is built in: a searchable browser covering every workspace, panel and tool, with links between topics and buttons that open the panel being described.

**The scripting console** runs Python inside beysim with `api`, `engine`, `np`, `bey(id)`, `beys()`, `run(kind, ...)` and `show(id)` ready. It keeps variables between commands, completes names with Tab, captures output and tracebacks, and stops runaway code at a time limit. Save scripts to `scripts/` and run them from the sidebar. The console only runs while the server listens on this computer and every request carries the session token; a preference unlocks other addresses for people who need that.

```
python3 beysim.py prefs
python3 beysim.py prefs set sim.quality fast
python3 beysim.py recover
python3 beysim.py recover restore
python3 beysim.py logs -n 50
```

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
python3 beysim.py versions azrael battle -n 8
python3 beysim.py link azrael ~/CAD/exports
python3 beysim.py compare azrael stock-attack stock-stamina
python3 beysim.py report azrael -o azrael.html
python3 beysim.py pack azrael -o azrael.bey
```

`python3 beysim.py api properties '{"bid": "azrael"}'` prints the full mass properties, and `api part_profile` prints a part's outline.

To give an AI agent beysim, run `claude mcp add beysim -- python3 /path/to/beysim.py mcp`, or see [AGENTS.md](AGENTS.md).

## Tests

```
python3 -m unittest tests.test_beysim tests.test_basics tests.test_cad
```

The suite covers part geometry, loading, the rules and printability checks, the physics (spin decay, jump height against ballistics, triggers, free and locked parts, ring-outs, topples, battle royale), stadium physics (bowls pull beys to center, tornado ridges hold attack beys on their line, tilted tables shift the rest point downhill, dimples hold stamina beys, drawn profiles match the equivalent bowl, grip zones), saved stadiums, variables and expressions, mass properties, collision pieces, profile round trips, shift, recorded channels and impact fields, all 277 catalog beys and their modes, durability verdicts, counterweight balancing, version history, comparisons, design reports, .bey packages and their safety checks, workspace operations, importing, the MCP protocol and tools, the HTTP server and its routes, the CLI, and in `test_basics` the recovery journal and stale-lock detection, preference validation and job defaults, the console (state, output, exceptions, timeouts, loopback refusal), scripts and log rotation, and in `test_cad` the constraint solver in Python and JavaScript, feature volumes against analytic values, slot cuts into imported STL and STEP parts, expression rebuilds, STEP round trips and interference.

Catalog data comes from the Beyblade fandom wiki; see `catalog/raw`. three.js is MIT licensed (`gui/vendor/THREE_LICENSE`).
