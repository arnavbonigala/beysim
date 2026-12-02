# beysim for agents

Three interfaces share one workspace (`$BEYSIM_HOME/beys`, default `~/beysim/beys`), so anything you make shows up in the app.

## MCP (best for chat agents)

```
claude mcp add beysim -- python3 /path/to/beysim/beysim.py mcp
```

or in a config file:

```json
{"mcpServers": {"beysim": {"command": "python3", "args": ["/path/to/beysim/beysim.py", "mcp"]}}}
```

Use the venv's Python if beysim was set up with the launcher (`venv/bin/python` or `venv\Scripts\python.exe`).

| Tool | Use |
|---|---|
| `list_beys`, `get_bey`, `library` | See what exists: beys, part templates and their parameters, materials, processes, rulesets, stadiums |
| `catalog_beys`, `catalog_parts` | Search the 277 Metal Saga stock beys and their tips, tracks, wheels and rings |
| `create_bey`, `create_from_catalog`, `save_bey`, `swap_part`, `delete_bey` | Make and edit beys |
| `search_designs`, `design_files`, `import_design` | Printables search and import, links, local files |
| `check_bey` | Rules, balance, wobble speed, printability |
| `bey_properties` | Full mass properties per part and in total: mass, volume, density, center of mass, inertia tensor, principal moments and axes, radii of gyration, wobble rpm |
| `run_battle`, `run_stamina`, `run_tournament`, `run_sweep`, `run_combos`, `run_calibrate`, `run_optimize`, `run_robustness` | Simulations. Each waits up to `wait` seconds (default 300), then returns a job id for `get_job` |
| `export_bey` | Print files |
| `durability_check` | Impact strength per outer part at a hit force: contact pressure, blade-root bending, safety factor, ok/warn/fail with a fix |
| `balance_bey`, `apply_balance` | Counterweights to add or holes to drill that cancel imbalance and axis tilt; apply adds the counterweights as real parts |
| `list_versions`, `restore_version`, `diff_versions` | Version history kept on every save, named snapshots, restore, and config plus stat diffs |
| `compare_beys` | Side-by-side stats for 2 or more beys with a winner per metric |
| `list_launchers` | Metal Saga launchers, grips, pulls and techniques for launch profiles |
| `design_report` | Writes a self-contained HTML design report to `$BEYSIM_HOME/reports/` and returns `{path}` |
| `pack_bey`, `unpack_bey` | Write a `.bey` share package to `$BEYSIM_HOME/packages/` (returns `{path}`), or open one as a new bey (returns `{id, name, summary, manifest}`) |

Simulations cost about 1 to 3 seconds of compute per simulated second per bey. Use `quality: "fast"`, small `n` and short `time` while exploring.

## Optimizer

`run_optimize` (or job kind `optimize`, or `api.optimize(p)`) searches numeric knobs for the best design.

| Param | Meaning |
|---|---|
| `bey` | Bey to optimize |
| `knobs` | `[{"path", "min", "max", "step"?, "integer"?}]` or strings like `"variables.R=17:22"`. Any dotted path in the bey config; every container on the path must exist |
| `goal` | `stamina` (spin seconds, projected past the time limit along the rpm decay), `win_rate` (against `opponents`) or `weighted`: `weight * stamina / time + (1 - weight) * win_rate` |
| `opponents`, `weight` | Opponent beys (ids or launch objects) and the stamina share (default 0.5) |
| `budget` | Most candidates to simulate (default 24). Rejected candidates do not count |
| `n`, `time`, `battle_time`, `quality`, `stadium`, `launch`, `seed` | Runs per candidate per test (default 2), stamina limit (60 s), battle limit (`min(time, 30)`), `fast`, and settings shared by every candidate |
| `rules`, `limits` | Ruleset to enforce, plus hard limits: `max_` or `min_` with `mass`, `diameter`, `height`, `wobble_rpm` |
| `batch` | Candidates per round (default 4 to 8) |
| `save_as` | Save the best design as a new bey with this name |

The result has `rows` (best first: `rank`, `knobs`, `score`, `std`, `stamina_time`, `projected_time`, `win_rate`, `win_rate_by_opponent`, `mass`, `diameter`, `height`, `wobble_rpm`, `legal`, `reasons`, `origin`, `cfg`), `history` (`[{eval, score, best}]`), `sensitivity` (Spearman correlation of each knob with the score), `best` (`knobs`, `score`, `std`, `stderr`, `cfg`), `baseline`, `evaluated`, `rejected`, `sims` and `saved`. `api.apply_candidate(bey, cfg, name)` saves any row's `cfg` as a new bey.

```
python3 beysim.py optimize my-bey --knob variables.R=17:22 --knob parts.tip.mass=0.5:2 --goal stamina --budget 40 --quality fast
```

## Launchers and robustness

`list_launchers` (`api.launchers()`, `GET /api/launchers`, `beysim.py launchers`) returns `{launchers, grips, pulls, techniques, profile}`. Each launcher has `label`, `kind` (`ripcord` or `string`), `spins`, `length` (m), `radius` (spool or pinion, m), `gear`, `efficiency`, `max_rpm`, `inertia` (kg m²), `grips` and `source`. Grips have `force` and `scatter` multipliers; pulls have `force` (N) and `speed` (m/s); techniques have `label`, `info` and the `[mean, sd]` of `tilt` (deg), `speed` (m/s), `aim` (deg), `radius` (share of stadium radius), plus an `rpm` factor. `profile` holds the defaults. Launcher names, spin directions and roles follow the Beyblade Wiki; lengths, gearing, efficiency and rpm ceilings are estimates tuned to typical 8,000 to 12,000 rpm launches, so calibrate against a real stopwatch when it matters.

Any launch accepts `"launcher": "<name>"` or `"profile": {"launcher", "pull", "technique", "consistency", "grip"}`. The engine turns it into concrete `rpm`, `tilt`, `speed`, `aim`, `radius` and `spin` per run, seeded by `(seed, bey index)`, so every candidate in a sweep or optimize run faces the same launches. Explicit launch keys win over sampled ones. Pull is `weak`, `normal`, `strong`, a force in N, or `{force, speed}`. Launch rpm is a soft minimum of the hand-speed limit `gear * pull_speed / radius`, the energy limit `sqrt(2 * efficiency * force * grip_force * length / (Iz + launcher_inertia))` and `max_rpm`. A right-only launcher refuses a left-spin bey.

`run_robustness` (job kind `robustness`, `api.robustness(p)`) takes `bey`, `opponent` (omit for solo stamina), `launcher`, `pull`, `technique`, `consistency`, `grip` or a whole `profile`, `opponent_profile` (defaults to the same person), `n` (default 40), `bins` (default 5), `time`, `quality`, `stadium` and `seed`. It returns:

| Key | Meaning |
|---|---|
| `mode` | `battle` or `stamina` |
| `win_rate`, `ci`, `wins`, `draws`, `losses`, `finishes`, `final_rpm` | Battle only. Draws count half. `ci` is the 95% Wilson interval. `final_rpm` holds percentiles |
| `spin_time` | Stamina only: `p5`, `p25`, `p50`, `p75`, `p95`, `mean` in seconds |
| `sensitivity` | `[{variable, effect, bins: [{lo, hi, n, value}]}]` for `rpm`, `tilt`, `speed`, `aim`, strongest first. `effect` is the correlation with the outcome; `bins` are quartiles with the mean outcome |
| `window` | `{x: "rpm", y: "tilt", rpm_edges, tilt_edges, value, count, inside, threshold, metric}`. `value[tilt_bin][rpm_bin]` is the win rate (or mean spin time), `null` when empty; `inside` marks cells above `threshold` (0.5, or the median spin time) |
| `samples` | `[{rpm, tilt, speed, aim, outcome}]` per run |
| `profile`, `bey`, `opponent`, `n`, `params` | What ran |

```
python3 beysim.py robustness stock-attack --opponent stock-defense --launcher string_launcher --technique bank --pull strong -n 40
```

## Durability, balance, versions and compare

All four live in `api.py`, with the math in `analysis.py`.

**`durability(bid, force=None, job=None, k=None)`** rates every part that reaches the outer edge (85 percent of the bey's radius or more; the tip is skipped). The hit force is `force` when given, else the hardest hit this bey took in a finished battle job (`job` is a job id or a result dict, `k` picks one battle), else 60 N, a typical Metal Saga peak. Two stresses per part:

- Contact pressure: Hertz line contact between the outermost edge and a steel opponent. The edge's plan-view radius comes from the mesh around the outermost point, and half the edge height takes the hit. Peak pressure grows with the square root of the force. The allowable is 1.6 × yield, where the metal starts to dent.
- Bending: the outermost feature (blade, wing, bump) as a cantilever. beysim finds the radius where the part stops being a full ring, cuts the root section there with a boolean, and loads the weakest root at the tip. Stress grows linearly with the force.

The lower safety factor governs. Ductile parts fail below 1.0 and warn below 1.5; brittle ones (PLA, SLA resin, ceramic) fail below 1.5 and warn below 3. Materials carry `yield_mpa` and `brittle` in `library()`.

Returns `force`, `force_source` (`reference`, `given`, or the battle it came from), `verdict` (worst part), `msg`, `note` (what the estimate leaves out), `parts` and, with a job, `battles`. Each part row: `name`, `material`, `yield_mpa`, `brittle`, `metal`, `edge_radius` mm, `contact_length` mm, `lever`, `root_width`, `root_height` mm (when it has a protruding feature), `contact_mpa`, `bending_mpa`, `sf_contact`, `sf_bending`, `safety_factor`, `governs` (`contact` or `bending`), `verdict` (`ok`, `warn`, `fail`, or `unknown` for an open mesh) and `msg`, for example "The blades roots see about 136 MPa at a 60 N hit; PLA yields at 50 MPa, so expect chips and cracks. Thicken the blade root (now about 2.0 mm wide and 2.0 mm tall) or use stainless steel." Each `battles` row: `k`, `peak` N, `verdict`, `safety_factor`, `worst_part`. `check` includes the same result under `durability` and adds a Durability section to its report.

**`balance(bid)`** returns `imbalance_gmm`, `com_offset_um`, `axis_tilt` (degrees), `msg` (the problem and the best fix), `note` and `suggestions`. Corrections go on the host part: the rigid, closed, non-tip part with the largest radius. Each suggestion has `index`, `kind` (`add` for tungsten counterweights, `drill` for holes in the host's own material), `planes` (1 fixes the center of mass on the face nearest it; 2 uses the host's top and bottom faces and also cancels the axis tilt), `host`, `items`, `residual` (`imbalance_gmm`, `axis_tilt` predicted after the fix) and `msg`, such as "Drill a 2.0 mm hole 1.83 mm deep into the bottom of the wheel at r = 16.0 mm, angle 58° (removes 0.045 g)." Item fields: `mass_g`, `r` mm from the spin axis, `angle` (degrees counterclockwise from +X, seen from above), `z` mm, `side` (`top` or `bottom`), `dia` mm, and `height` (counterweight) or `depth` (hole) in mm. A bey under 0.005 g·mm and 0.05° gets no suggestions.

**`apply_balance(bid, index=None)`** adds the counterweights of an `add` suggestion (the best one when `index` is left out) as `balance_1`, `balance_2`, ... parts using the `counterweight` template (`r`, `angle`, `z`, `dia`, `height`, tungsten, exact `mass`, process `bought`), snapshots the old config and saves. Returns `applied` (the suggestion), `parts`, `before` and `after` (`imbalance_gmm`, `axis_tilt`). Drill suggestions are shop instructions and raise an error here.

**Versions.** Every `save_bey`, `swap_part`, `apply_balance` and `restore_version` first copies the current `bey.toml` into `<bey folder>/.versions/<id>.toml`, skipping a copy identical to the newest one and keeping the newest 200. Version ids look like `20261201-171738-404`.

- `versions(bid)`: newest first, each `{id, time, note, summary: {mass, diameter}}`.
- `version(bid, vid)`: the same plus `cfg`.
- `snapshot(bid, note='')`: saves the current config under a note, such as "before blade change", and returns its entry. If the newest version already matches, it renames that one.
- `restore_version(bid, vid)`: snapshots the current config, then restores. Returns the bey (as `get_bey`) plus `restored`.
- `diff_versions(bid, a=None, b='current')`: `a` defaults to the newest version. Returns `a`, `b`, `changes` (each `{path, kind: added|removed|changed, old, new}` with dotted config paths like `parts.wheel.params.r_out`), `stats` (`mass`, `diameter`, `height`, `wobble_rpm`, `Iz`, each `{a, b, delta}`) and `errors` for a side that fails to load.

**`compare(ids)`** takes a list or a comma-separated string of 2 or more ids. Returns `beys` (each `id`, `name`, `mass`, `diameter`, `height`, `com_height`, `Iz`, `Iperp`, `ratio`, `wobble_rpm`, `imbalance_gmm`, `axis_tilt`, `tip` as `{part, material, type: flat|point, size_mm}` and `materials` per part), `metrics` (each `key`, `label`, `unit`, `better` (`higher`, `lower` or null), `winner` id or null on a tie, `values` per id and `note`) and `wins` (metric wins per id).

```
python3 beysim.py durability my-bey --force 80
python3 beysim.py balance my-bey
python3 beysim.py balance my-bey --apply 1
python3 beysim.py versions my-bey snapshot before blade change
python3 beysim.py versions my-bey diff
python3 beysim.py versions my-bey restore 20261201-171738-404
python3 beysim.py compare my-bey stock-attack stock-stamina
```

## Reports and .bey packages

`api.report(bid, opts)` returns the design report as one HTML string with inline CSS and inline SVG, no scripts and no external requests. `opts` takes `jobs` (finished job ids, or job result dicts such as the JSON a CLI `--json battle` prints), `images` (`{caption: "data:image/png;base64,..."}`, PNG, JPEG or WebP under 8 MB each, shown on the cover) and `rules` (ruleset override). Sections: cover, drawing (orthographic top and side silhouettes), parts, mass properties, rules and balance, durability, printability, version history, notes. Jobs of kind `battle`, `stamina`, `robustness` and `optimize` each add a section; other kinds are skipped. A battle job also sets the durability force to its hardest hit on this bey. `api.report_file(bid, opts, out=None)` writes the file and returns its path. An unknown job id raises `KeyError`, an unfinished job or a bad image raises `ValueError`.

`api.pack(bid, thumbnail=None)` returns the bytes of a `.bey` zip: `manifest.json`, `bey.toml`, every part file referenced by `parts` or `modes`, and `thumbnail.png` when `thumbnail` is PNG bytes or a PNG data URL. Version history stays out. The manifest holds `format` (1), `beysim`, `created`, `name`, `id`, `summary` (`mass`, `diameter`, `height`, `wobble_rpm`, `parts`) and `files` (`{path: sha256}`). `api.pack_file(bid, out=None, thumbnail=None)` writes it and returns the path.

`api.unpack(src, name=None)` takes bytes or a path and returns `get_bey` of a new bey with a fresh id, plus `manifest`. It never overwrites. It raises `ValueError` for anything off: no manifest, a newer format, files that differ from the manifest list, checksum mismatches, absolute paths, drive letters, backslashes, `..`, extensions outside `toml json stl 3mf step stp obj glb gltf ply off png`, more than 256 files, any file over 150 MB, more than 512 MB unpacked, a package over 256 MB, part files that `bey.toml` needs but the package lacks, and designs that fail to load. `api.import_paths([path])` and `import_design` detect a `.bey` (any zip with `manifest.json`) and unpack it, with `import_info.package` set to true.

| Tool | API | HTTP | CLI |
|---|---|---|---|
| `design_report` `{bey, jobs?, out?}` | `report(bid, opts)`, `report_file(bid, opts, out)` | `POST /api/beys/<id>/report` `{jobs?, images?, rules?}` returns `text/html` with `Content-Disposition: attachment; filename="<id>-report.html"` | `report BEY [--job FILE_OR_ID ...] [-o FILE]` |
| `pack_bey` `{bey, out?}` | `pack(bid, thumbnail)`, `pack_file(bid, out, thumbnail)` | `GET /api/beys/<id>/pack`, or `POST` with `{thumbnail: dataURL}`; returns `application/zip`, `filename="<id>.bey"` | `pack BEY [-o FILE] [--thumbnail PNG]` |
| `unpack_bey` `{path, name?}` | `unpack(src, name)` | `POST /api/unpack?name=` with the raw file as the body; returns the new bey | `unpack FILE [--name NAME]` |

The CLI runs jobs in its own process, so `--job` takes a JSON file saved from `--json battle`, `stamina`, `robustness` or `optimize`.

## Stadiums

A stadium is a name or a spec, accepted by every simulation tool. Names cover the built-ins (`classic`, `attack`, `stamina`, `flat`, `grippy`, `bb10`, `bb46`, `rip_grind`, `lightning_force`) and every saved stadium. A spec is `{"preset": name, ...overrides}` with these fields: `shape` (`bowl`, `cone`, `flat`, `profile`), `profile` (`[[r_mm, z_mm], ...]`, r from 0 strictly increasing, PCHIP smoothed; sets `radius` and `depth`), `radius`, `depth`, `wall` (mm), `pockets`, `pocket_width` (deg), `grip`, `ridge` (`{r, height, width}` or a list), `dimple` (`{r, depth}`), `bumps` (`{n, r, height, width, phase}` or a list), `slope_tilt` (`{deg, dir}`, tilts gravity toward `dir`), `grip_zones` (`[{r0, r1, grip}]`, applied to each tip by its current radius, outside every zone the stadium `grip` applies). Built-in real stadiums carry `label` and `source`.

| Tool | API | HTTP | CLI | Returns |
|---|---|---|---|---|
| `list_stadiums` | `list_stadiums()` | `GET /api/stadiums` | `stadium list` | `[{name, builtin, label, source, spec}]` |
| `save_stadium` | `save_stadium(name, spec)` | `POST /api/stadiums` `{name, spec}` | `stadium save NAME SPEC` | `{name, spec}`, stored resolved in `$BEYSIM_HOME/stadiums/NAME.json` |
| `stadium_profile` | `stadium_profile(stadium, grid=64, samples=121)` | `GET /api/stadiums/<name>/profile?grid=&samples=`, `POST /api/stadium/preview` `{spec, grid, samples}` | `stadium show NAME_OR_JSON` | see below |

`stadium_profile` returns what the physics floor is: `spec` (resolved), `radius`, `depth`, `wall`, `top` (mm), `section` (`[[r, z]]` mm from center to rim with ridges and dimple, without bumps), `grid` (`{n, extent, z}`: an n by n height map in mm over x and y from `-extent` to `extent`, rows along y, columns along x, walls and pockets included), `features` (`[{type, ...fields}]` for `ridge`, `dimple`, `bumps`, `grip_zones`, `pockets` with `centers` in degrees, and `slope_tilt`) and `gravity` (m/s² vector). Draw the floor in stadium coordinates and tilt it by `slope_tilt` for display; replay positions share those coordinates. Names are 1 to 40 letters, digits, `-` or `_` and cannot shadow a built-in. Bad specs raise a clear error (HTTP 400).

## CLI

Every command takes `--json`. `python3 beysim.py api <function> '<json args>'` calls any function in `api.py` directly, for example:

```
python3 beysim.py api create_bey '{"name": "Probe", "preset": "stock-stamina"}'
python3 beysim.py api battle '{"p": {"beys": ["probe", "azrael"], "n": 4, "time": 30, "quality": "fast"}}'
python3 beysim.py api properties '{"bid": "probe"}'
python3 beysim.py api part_profile '{"bid": "probe", "part": "wheel"}'
```

## HTTP

The app's server exposes the same data. Send the `X-Token` header the page is served with.

| Route | Returns |
|---|---|
| `GET /api/beys/<id>/properties` | The `bey_properties` table |
| `GET /api/beys/<id>/collision.glb` | What the physics engine collides with: the convex pieces of every part plus the tip's contact sphere |
| `GET /api/beys/<id>/profile/<part>` | `{points, base}`: the part's cross-section as `[r, z]` pairs in mm, and its height before stacking |
| `GET /api/beys/<id>/durability?force=&job=&k=` | `durability` result |
| `GET /api/beys/<id>/balance` | `balance` result |
| `POST /api/beys/<id>/balance` `{index}` | `apply_balance` result |
| `GET /api/beys/<id>/versions` | `versions` list |
| `POST /api/beys/<id>/versions` `{note}` | `snapshot` entry |
| `GET /api/beys/<id>/versions/<vid>` | `version` with `cfg` |
| `POST /api/beys/<id>/versions/<vid>/restore` | `restore_version` result |
| `GET /api/beys/<id>/diff?a=<vid>&b=<vid or current>` | `diff_versions` result |
| `GET /api/compare?ids=a,b,c` | `compare` result |
| `GET /api/launchers` | `launchers` catalog |
| `POST /api/beys/<id>/report` `{jobs, images, rules}` | Design report HTML (attachment) |
| `GET /api/beys/<id>/pack` | `.bey` package (attachment) |
| `POST /api/unpack?name=` raw body | New bey from a `.bey` package |
| `POST /api/jobs` `{kind: "robustness", params}` | Starts a robustness job; poll `GET /api/jobs/<id>` for `done`, `total` and `result` |

## bey.toml

```toml
name = "My Bey"
spin = "right"            # or left
rules = "team"            # team, metal, open, or { max_diameter = 45, max_mass = 100, max_height = 40 }
stack = ["tip", "track", "wheel", "ring", "face"]   # optional, bottom to top
units = "mm"              # optional for CAD files: mm, cm, m, in (auto-detected otherwise)
up = "z"                  # or y for SolidWorks exports
drag = 1.6                # air drag factor, optional
spinout_rpm = 600         # optional; otherwise from the wobble speed

[variables]
R = 19
H = "=R / 4"

[launch]
style = "attack"          # attack, stamina, defense, random

[parts.tip]
template = "tip"          # or file = "tip.stl"
params = { shape = "sharp" }
material = "pom"          # see library(); or { density = 1.2, friction = 0.4, E = 2.5 }
mass = 0.7                # grams, optional: fits density to match
role = "tip"              # floor contact; the lowest part is the tip if none is set

[parts.wheel]
template = "wheel"
params = { style = "smooth", r_out = "=R + 1", height = "=H" }
shift = [0, 0, 0.5]       # mm, applied last; the part keeps its place in the stack

[parts.ring]
template = "ring"
profile = "0,0 21,0 21,3 18,4 0,4"   # r,z pairs in mm; replaces the shape with this revolve
profile_base = 0          # z of the profile's origin before stacking

[parts.claw]
template = "blades"
params = { count = 1, r = 6, length = 5 }
attach = "track"          # place at the bottom of another part
offset = [0, 0, 3]        # mm, after stacking or attaching
rotate = [0, 0, 30]       # degrees
center = true             # center on the spin axis (for parts laid out on a print bed)
joint = { type = "slide", axis = [1, 0, 0], throw = 4 }       # or hinge with pivot = [x, y, z]
action = "toggle"         # toggle (moves by throw), lock (free part that locks), impulse (kick)
channel = 5               # Core channel for timed moves
trigger = { while_above_rpm = 1500 }   # or below_rpm, above_rpm, above_tilt, on_hit (N)

[parts.bearing_tip]
joint = { type = "hinge", axis = [0, 0, 1], damping = 2e-7, range = [-60, 60] }   # free part: no action

[moves]
jump = [[0.0, 12]]        # [seconds after the trigger, channel]

[modes]
"attack" = { wheel = { params = { style = "smash" } } }   # false removes a field, e.g. { joint = false }
```

Templates and their parameters come from `library()`. Positions are millimetres, Z up, and Z = 0 is the lowest point of the bey.

### Variables and expressions

Define numbers once under `[variables]` and use them anywhere in `parts`, `modes`, `moves`, `spinout_rpm` and `drag`. Any string that starts with `=` is an expression. Variables can use earlier variables. Expressions allow `+ - * / ** %`, parentheses, variable names, `pi`, and the functions `sqrt`, `sin`, `cos`, `tan` (degrees), `min`, `max`, `abs` and `round`. Anything else, such as an unknown name or another function, is an error that names the expression. The file keeps the expressions; they are evaluated each time the bey loads.

### Profiles and shift

`profile` turns any part into a revolve of the `r,z` outline you give, while the part keeps its template's slot in the stack, its material and its role. `part_profile` (or the profile route) traces the current outline of a part through its spin axis, so you can read a part's shape, edit the points and write them back as `profile` and `profile_base`. A round-shaped part comes back with the same volume and the same position. A part with bumps or blades comes back as the revolve of one slice.

`shift` moves a part by `[x, y, z]` mm after stacking, `attach` and `offset`, and the parts above it stay where the stack put them. `offset` instead takes a part out of the automatic stack.

## Results

`bey_properties` returns `parts` (one row each: `mass` g, `volume` mm³, `density` g/cm³, `com`, `inertia` and `principal` in g·mm², `area`, `bounds`, `faces`, `watertight`) and `total` (`mass`, `com`, `inertia`, `principal`, `axes` as unit vectors, `gyration` mm, `wcrit_rpm`, `wobble_rpm`, `radius`, `height`).

Simulation tools return a short summary per battle. Pass `detail: true` for the full result, whose `series` holds, every 0.05 s and per bey: `rpm`, `tilt` (degrees), `x`, `y`, `z` (mm), `speed` (horizontal, m/s), `r` (mm from the stadium center) and `energy` (total kinetic energy, J). Each entry in `impacts` has `t`, the bey pair `a` and `b`, `peak` force (N), `t_peak` (present when the peak came after first contact), and the contact point `pos` (mm) and `normal` at the peak.

When a battle reaches the time limit, `placing` ranks the beys still spinning by their spin relative to their own wobble-out speed, followed by the eliminated beys in reverse order of elimination.
