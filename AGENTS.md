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
| `list_versions`, `restore_version`, `diff_versions`, `run_revisions` | Version history kept on every save, named snapshots, restore, config plus stat diffs, and battles between two versions |
| `link_folder`, `link_status`, `unlink_folder` | Live link to a CAD export folder: each saved file re-imports its part as a version, runs rule and fit checks and battles the previous version |
| `log_match`, `list_matches`, `delete_match`, `run_match_compare`, `run_match_fit` | Real match log, sim against real comparison, and a fit of tip friction, grip and bounciness to the real results |
| `compare_beys` | Side-by-side stats for 2 or more beys with a winner per metric |
| `list_launchers` | Metal Saga launchers, grips, pulls and techniques for launch profiles |
| `design_report` | Writes a self-contained HTML design report to `$BEYSIM_HOME/reports/` and returns `{path}` |
| `pack_bey`, `unpack_bey` | Write a `.bey` share package to `$BEYSIM_HOME/packages/` (returns `{path}`), or open one as a new bey (returns `{id, name, summary, manifest}`) |
| `get_prefs`, `set_prefs` | Preferences with their schema; set validates types and ranges, `null` resets a key. Sim defaults apply to jobs that leave quality, time or stadium unset |
| `get_logs` | Recent app log lines: server and client errors with tracebacks, failed jobs, crash notices |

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
- `previous_version(bid)`: the newest version whose config differs from the current one.
- Job `revisions` (`run_revisions`): params `bey`, `a` (default `previous_version`), `b` (`current`), `n` (8), `time` (60), `quality` (`fast`), `stadium`. Runs a battle with `b` as bey 0 and `a` as bey 1, named `<bey> (<note or time>)`, and returns the battle result plus `versions: {new, old}`.

**Live link** (`livelink.py`). `link(bid, dir, map=None, n=4)` stores the link in `$BEYSIM_HOME/links.json`; `poll()` checks every linked folder (the GUI server and MCP server poll each second). A mesh file whose modification time changed and is at least 1 s old is imported. Each piece goes to the part named in `map[file name]`, else the part with the piece's name, else the part with the file's stem, else a new part. The mesh is stored as `<part>-<sha1[:8]><ext>` so older versions keep their geometry, and `prune` deletes such files once no version references them. Each change appends an event to `status(bid)['events']`: `files`, `parts` (`{part, file}`), `added`, `version`, `previous`, `check` (`ok`, `mass`, `diameter`, `height`, `failed` rule messages), `fit` (`flagged`, `pairs` not ok) and `job` (a `revisions` job against `previous` when `n` > 0), or `error`. `sync(bid)` imports every file now.

**Real matches** (`matches.py`, stored in `$BEYSIM_HOME/matches.json`). `log_match({a, b, stadium, wins: {a: {finish: k}, b: {...}}, draws, rpm_a, rpm_b, date, note})` with finishes `ring-out`, `burst`, `spin`, `xtreme`. Matches with the same two beys and stadium are pooled in either order. Job `match_compare` (params `ids`, `n` (8), `time` (60), `quality`, `seed`) returns per matchup `rounds`, `real_win_rate` (draws count half), `interval` (95% Wilson), `sim_win_rate`, `difference`, `inside`, `real_finishes`, `sim_finishes` (sim spin-out, toppled and time finishes count as `spin`), plus `loss`: the negative log likelihood per round of the real wins and finishes under the simulated rates with half a count added to each outcome. Job `match_fit` (params as compare plus `fit` from `tip_scale`, `grip`, `restitution` and `budget` (12)) evaluates a log-spaced grid of about `budget` points spanning a factor of e^1.2 either side of the current value and returns `fitted`, `table`, `loss_before`, `loss_after`, `rows_before`, `rows_after`, `apply`, `stadium` and `save_as`; pass `apply`, `stadium` and `save_as` (as `name`) to `media_apply`. Grip and restitution need matches from one stadium.

**`compare(ids)`** takes a list or a comma-separated string of 2 or more ids. Returns `beys` (each `id`, `name`, `mass`, `diameter`, `height`, `com_height`, `Iz`, `Iperp`, `ratio`, `wobble_rpm`, `imbalance_gmm`, `axis_tilt`, `tip` as `{part, material, type: flat|point, size_mm}` and `materials` per part), `metrics` (each `key`, `label`, `unit`, `better` (`higher`, `lower` or null), `winner` id or null on a tie, `values` per id and `note`) and `wins` (metric wins per id).

```
python3 beysim.py durability my-bey --force 80
python3 beysim.py balance my-bey
python3 beysim.py balance my-bey --apply 1
python3 beysim.py versions my-bey snapshot before blade change
python3 beysim.py versions my-bey diff
python3 beysim.py versions my-bey battle -n 8
python3 beysim.py versions my-bey restore 20261201-171738-404
python3 beysim.py link my-bey ~/CAD/exports -n 4 --map wheel_v2.step=wheel
python3 beysim.py matches add my-bey stock-attack ring-out=2 burst=1 / spin=1 --stadium bb10
python3 beysim.py matches compare -n 16
python3 beysim.py matches fit --fit tip_scale,grip --apply
python3 beysim.py compare my-bey stock-attack stock-stamina
```

## FEA and manufacturing

`fea.py` holds the solver and `manufacture.py` the print planning; `api.py` wraps both.

**FEA.** Each part is tetrahedralized with TetGen (run in a child process, so a bad mesh can never take the server down; touching sub-solids are fused first and dense surfaces decimated), promoted to 10-node quadratic tetrahedra, and solved for linear elasticity with SciPy's sparse LU. Units are mm, N and MPa. Boundary conditions: surface nodes within `max(0.3, 0.05 R)` mm of the part's innermost radius (the shaft bore or core) and within 0.3 mm of any other part of the bey (mating faces) are clamped. Loads: centrifugal body force `rho w^2 r` at `rpm`, and the hit spread as a uniform traction over the surface within 1.5 mm of the hit point. With a battle job, the hit is the hardest impact on this bey: its world contact point minus the bey's position at that time gives radius and height, the point snaps to the outermost surface of whichever part reaches that radius at that height, and the contact normal (sign set so it pushes on this bey) rotates with it. Without a job the hit lands at the outermost point of the widest non-tip part, pointing at the axis, at `force` or 60 N. Only the struck part carries the hit; every part carries spin. Quality presets: `fast`, `normal` (default), `fine`; a part solves in roughly 0.5 to 10 s at `normal`.

Fatigue: per-hit von Mises amplitude `s/2` with mean `s/2 + spin stress`, Goodman correction against UTS, an S-N line through `0.9 UTS` at 1e3 cycles and the fatigue strength at the knee (1e6 for steels with an endurance limit, else 1e7 to 5e8 and continuing), and Miner's sum over every hit this bey took in the job divided by the number of battles. Without a job it uses `hits_per_battle` hits at the hit force. Constants per material are in `fea.FATIGUE` with a `source` string; lives above 1e7 battles report `infinite: true`.

**`fea(p)`** (job kind `fea`; whole bey runs one part per pool worker) takes `bey`, `part`, `rpm` (6500), `force`, `job` (battle job id or result dict), `quality`, `hits_per_battle` (20). Returns `bey`, `rpm`, `force`, `force_source`, `hit_part`, `hits_per_battle`, `quality`, `worst`, `safety_factor`, `verdict`, `note`, `parts`. Each part row: `name`, `material`, `yield_mpa`, `E_gpa`, `elements`, `dofs`, `max_mpa` (structural peak outside the hit patch), `spin_mpa` and `hit_mpa` at that point, `contact_max_mpa` (inside the patch; the Hertz estimate in `durability` is the better contact number), `max_at`, `max_disp_mm`, `safety_factor` (capped at 100), `verdict` (same thresholds as durability), `hot_spots` `[{pos, vm_mpa, safety_factor}]`, `hit` `{point, dir, force}` or null, `fatigue` `{uts_mpa, fatigue_mpa, knee_cycles, basquin_a, basquin_b, source, life_battles, infinite, hits_per_battle, method}` or null, and `surface` `{vertices, faces, stress, displacement, safety}`: flat arrays on a decimated copy of the part mesh (up to 6000 faces) in bey coordinates, one value per vertex, ready for a three.js `BufferGeometry` color attribute. A part that fails to mesh gets `verdict: "unknown"` and `msg`. `fea.solve(mesh, E_gpa, nu, density, rpm, fix, forces, quality)` is the raw solver (`fix` is a callable on node coordinates, a node mask, or `"free"` for a minimal rigid-body constraint).

**Manufacturing.** Processes (`manufacture.PROCESSES`, each with `label`, `xy` and `z` linear shrink, `support` angle or null, `sinter`, default `stock` mm and `source`): `binder_jet` (18% / 20%), `bound_fdm` (BASF Ultrafuse 316L, 1/1.2 and 1/1.26), `metal_x` (Markforged 17-4PH), `mim`, `lpbf`, `sla`, `fdm`, `sls`. Compensation scales the oriented part by `1 / (1 - s)` per axis, so `compensated * (1 - s) == nominal`. Without `process`, each part uses its material's process; machined, cast, molded and bought parts come back `printed: false`.

Orientation tries 160 Fibonacci-sphere directions, the 16 largest convex-hull facets and the six axes. Score (lower wins): support volume per part volume, overhang area per total area, build height per diagonal, minus plate contact per area, plus the share of critical faces (tip contact within 0.6 mm of the bottom, or outer side walls past 92% of the radius) that would sit on supports or the plate. Sintered processes without supports weight plate contact and low height instead. Supports are 0.8 mm columns on a grid under every face steeper than the process support angle, running down to the part or the plate; `support_mm3` is the volume of the region they fill. Machining stock moves the bore surface inward, the tip contact down and flat mating faces outward by `stock`.

| Tool | API | HTTP | CLI | Returns |
|---|---|---|---|---|
| `fea_analysis` `{bey, part?, rpm?, force?, job?, quality?, hits_per_battle?, detail?}` | `fea(p)`, job kind `fea` | `POST /api/beys/<id>/fea` (starts a job), or `POST /api/jobs {kind: "fea", params}` | `fea BEY [--part P] [--battle-job FILE] [--force N] [--rpm R] [--quality Q] [--surface]` | the result above; MCP drops `surface` unless `detail` |
| `orient_part` `{bey, part?, process?, top?}` | `orient(bid, part, process, n=160, top=5)` | `GET /api/beys/<id>/orient?part=&process=&n=&top=` | `orient BEY [--part P] [--process X] [--top N]` | `{bey, parts: [{name, process, candidates: [{down, rotation (3x3), score, overhang_mm2, support_mm3, height_mm, plate_mm2, critical_supported_pct}]}]}` |
| `manufacture_plan` `{bey, process?, stock?, part?}` | `manufacture_plan(bid, process, stock, part)` | `GET /api/beys/<id>/manufacture?process=&stock=&part=` | `manufacture BEY [--process X] [--stock MM]` | `{bey, process, processes: {key: label}, parts: [{name, printed, process, process_label, material, shrink: {xy, z, scale_xy, scale_z, source}, stock_mm, orientation, candidates, support_mm3, supports, volume_finished_mm3, volume_printed_mm3, build_mm, machining: [{op: ream\|turn\|face, feature, dia_mm?, area_mm2?, stock_mm, tolerance, note?}]}]}` |
| | `manufacture_preview(bid, part, process, candidate=0, stock)` | `GET /api/beys/<id>/manufacture/preview?part=&process=&candidate=&stock=` | | the part's plan plus `part` and `supports` as `{vertices, faces}` flat arrays in build coordinates (plate at z = 0) |
| `manufacture_pack` `{bey, process?, stock?, fea?, job?, out?}` | `manufacture_pack(bid, process, stock, with_fea=True, quality='fast', job, out)` | `GET /api/beys/<id>/manufacture.zip?process=&stock=&fea=1&job=` (attachment) | `manufacture BEY --process binder_jet -o out.zip [--no-fea] [--battle-job FILE]` | zip bytes, or `{file, parts, bytes}` with `out` (MCP defaults to `$BEYSIM_HOME/manufacture/<bey>-<process>.zip`) |

The zip holds `<part>/<part>_print.stl` (stock added, oriented, compensated, on the plate), `<part>/<part>_supports.stl` (when any), `<part>/<part>_build.3mf` (part and supports), `<part>/<part>_finished.stl` (nominal), `<part>/traveler.json` (the plan plus the part's FEA row without `surface`), `<part>/traveler.md`, and `TRAVELER.md` for the whole bey.

GUI module: `gui/manufacture.js` exports `renderManufacture(el, ctx)` and `stressColors(values, min, max)` (viridis, returns a `Float32Array` of RGB in 0..1 per value). `ctx` needs `call`, `runJob`, `status`, `esc`, `fmt`, `beys`, and `id` (the open bey) or `bey`; it calls `ctx.showOverlayMesh(mesh, colors)` with `mesh = {vertices, faces}` flat arrays and `colors` a per-vertex RGB `Float32Array` or null, for the stress map (bey coordinates) and the orientation preview with supports (build coordinates). Styles live in `gui/manufacture.css`.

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

## Moving parts, mode triggers and tip wear

Part field `joint`: `"free_spin"`, `"bearing"`, or `{type = "free_spin" | "bearing", damping = N·m·s/rad, friction = N·m}` (defaults: free_spin 1e-8 and 2e-5, bearing 1e-9 and 2e-6). The part becomes a hinge body about the spin axis; `friction` maps to MuJoCo `frictionloss`. Ordinary `{type = "hinge" | "slide", ...}` joints work as before.

Top-level `triggers = [{when, value, mode, from?, once?}]`: `when` is `rpm_below`, `rpm_above`, `time` (s), `impact_above` (N), `spin_ratio_below` (fraction of launch rpm); `mode` is a key of `modes` or `"default"`; `from` limits the trigger to one current mode; `once` defaults to true. Geometry for every target mode is compiled into the model and toggled through contact masks.

Every simulation result now carries:
- `mode_events`: `[{t, bey, name, from, to, reason}]`
- `spin_transfer`: `{contacts, per_contact: [Δrpm per bey], total: [Δrpm per bey]}`; each impact also gets `spin_rpm: [Δa, Δb]` over its contact episode
- `contact_work`: per bey, `{tip_part: {slide_m, impulse_Ns, work_J, contact_s, mean_force_N}}` for floor contact (sliding includes the spinning patch)

Wear: V(mm³) = k · W(J) · 1000 / H(MPa), with `wear_k`, `hardness_mpa`, `grip_loss` and `wear_source` on each library material (custom materials can set them). A worn tip saves as part field `worn = mm` (height cut from the bottom) plus a lowered `friction` for rubber.

| Tool | API | HTTP | CLI | Returns |
|---|---|---|---|---|
| `run_wear` `{bey, battles?, checkpoints?, opponent?, job?, n?, time?, launch?, stadium?, quality?}` | `wear(bid, p)`; job kind `wear` | `POST /api/beys/<id>/wear` (starts a job), or `POST /api/jobs {kind: "wear", params}` | `wear BEY --battles 20 [--checkpoints 4] [--opponent B] [--time 60] [--apply] [--name N]` | `{bey, battles, basis, series: {battle, stamina_s, final_rpm, win_rate?, wear_mm3: {tip: []}, height_loss_mm, flat_mm, contact_radius_mm, friction, work_J}, final: {tip: {...}}, effect: {stamina_new_s, stamina_worn_s, stamina_change_pct, final_rpm_new, final_rpm_worn, win_rate_new?, win_rate_worn?}, parts: {tip: {material, wear_k, hardness_mpa, grip_loss, wear_source}}, worn_parts: {tip: {worn, friction?}}}` |
| `apply_wear` `{bey, name?, ...run_wear params}` | `apply_wear(bid, p, name)`; pass `p = {result: <wear result>}` to skip the rerun | `POST /api/beys/<id>/wear/apply` `{result?, name?, ...}` | `wear BEY --apply` | the new bey plus `wear: {battles, final, effect}` |

Per-battle contact work comes from one stamina spin per battle, from battles against `opponent`, or from a finished battle `job`.

## Stadiums

A stadium is a name or a spec, accepted by every simulation tool. Names cover the built-ins (`classic`, `attack`, `stamina`, `flat`, `grippy`, `bb10`, `bb46`, `rip_grind`, `lightning_force`) and every saved stadium. A spec is `{"preset": name, ...overrides}` with these fields: `shape` (`bowl`, `cone`, `flat`, `profile`), `profile` (`[[r_mm, z_mm], ...]`, r from 0 strictly increasing, PCHIP smoothed; sets `radius` and `depth`), `radius`, `depth`, `wall` (mm), `pockets`, `pocket_width` (deg), `grip`, `ridge` (`{r, height, width}` or a list), `dimple` (`{r, depth}`), `bumps` (`{n, r, height, width, phase}` or a list), `slope_tilt` (`{deg, dir}`, tilts gravity toward `dir`), `grip_zones` (`[{r0, r1, grip}]`, applied to each tip by its current radius, outside every zone the stadium `grip` applies). Built-in real stadiums carry `label` and `source`.

| Tool | API | HTTP | CLI | Returns |
|---|---|---|---|---|
| `list_stadiums` | `list_stadiums()` | `GET /api/stadiums` | `stadium list` | `[{name, builtin, label, source, spec}]` |
| `save_stadium` | `save_stadium(name, spec)` | `POST /api/stadiums` `{name, spec}` | `stadium save NAME SPEC` | `{name, spec}`, stored resolved in `$BEYSIM_HOME/stadiums/NAME.json` |
| `stadium_profile` | `stadium_profile(stadium, grid=64, samples=121)` | `GET /api/stadiums/<name>/profile?grid=&samples=`, `POST /api/stadium/preview` `{spec, grid, samples}` | `stadium show NAME_OR_JSON` | see below |

`stadium_profile` returns what the physics floor is: `spec` (resolved), `radius`, `depth`, `wall`, `top` (mm), `section` (`[[r, z]]` mm from center to rim with ridges and dimple, without bumps), `grid` (`{n, extent, z}`: an n by n height map in mm over x and y from `-extent` to `extent`, rows along y, columns along x, walls and pockets included), `features` (`[{type, ...fields}]` for `ridge`, `dimple`, `bumps`, `grip_zones`, `pockets` with `centers` in degrees, and `slope_tilt`) and `gravity` (m/s² vector). Draw the floor in stadium coordinates and tilt it by `slope_tilt` for display; replay positions share those coordinates. Names are 1 to 40 letters, digits, `-` or `_` and cannot shadow a built-in. Bad specs raise a clear error (HTTP 400).

## Calibration from media

`calibrate_media.py` holds the math; `api.py` wraps it as jobs. Media files need PyAV (`av`). Files must be `.wav .m4a .mp3 .aac .flac .ogg` (audio) or `.mp4 .mov .webm .m4v .mkv` (video, whose audio track also works for rpm), up to 512 MB.

| Tool | Job kind / API | CLI | Params |
|---|---|---|---|
| `run_media_rpm` | `media_rpm` | `rpm-from-audio FILE [--contacts N] [--rpm-hint R]` | `path`, `contacts` (sound pulses per turn, default 1), `rpm_hint` (detects contacts), `rpm_min` (300), `rpm_max` (15000), `harmonics` (6) |
| `run_media_track` | `media_track` | `track-video FILE [--circle cx,cy,r_px] [--radius-mm 200] [--seed x,y] [--beys 2] [--background median\|start]` | `path`, `circle` `{cx, cy, r_px, r_mm}` in video pixels (found automatically when left out), `r_mm`, `seeds` `[[x_px, y_px]]`, `n_beys`, `background`, `bey_mm` (22), `max_side` (480), `threshold` |
| `run_media_fit` | `media_fit` | `fit-media BEY [BEY] --audio FILE --video FILE [--fit tip_scale,grip] [--apply]` | `beys`, `rpm_job` (id or one per bey, null for none) or `rpm` (`[{t, rpm}]` or media_rpm results), `track_job` or `track`, `spin_time`, `fit` (`tip_scale`, `drag`, `grip`, `restitution`; default `tip_scale`, plus `grip` with a video), `stadium`, `max_time` (20), `budget` (16), `n` (1), `quality` (`fast`), `seed` |
| `apply_media_fit` | `media_apply(apply, stadium, name='calibrated')`, `POST /api/media/apply {apply, stadium, name}` | `fit-media ... --apply` | `apply` from a fit result |

**media_rpm** returns `t`, `rpm`, `confidence` (0 to 1, same length), `active` (`[i0, i1]` index range of the spin), `launch_time`, `end_time`, `spin_time`, `launch_rpm`, `contacts`, `sample_rate` and `decay`: `{model, a, b, c, launch_rpm, predicted_stop, t, rpm, rms_rpm}` for `d(omega)/dt = -(a + b omega + c omega^2)` with omega in rad/s, `t` in seconds from launch. It uses an STFT (0.25 s window, 50 ms hop), a harmonic sum weighted 1/h with half-harmonic suppression, and a continuity path (Viterbi) over a log-frequency grid.

**media_track** returns `fps`, `frames`, `t`, `size` `[w, h]`, `circle` (`cx`, `cy`, `r_px` in source pixels, `r_mm`, `auto` when found), `collisions` `[{t, a, b}]` and `beys`, each with `x`, `y` (stadium mm, +y up, null before the bey appears), `r` (mm), `speed` (m/s), `observed` (1 when seen, 0 when held), `radius_mm`, `start`, `ring_out`, `still_from` (s or null). Pixel position: `u = cx + x / r_mm * r_px`, `v = cy - y / r_mm * r_px`. Tracking uses background subtraction, blob labeling, Hungarian assignment with a velocity prediction, and a 2-means split when beys touch. The default background is the median of the clip; use `background: "start"` when a bey sits still for most of it.

**media_fit** simulates the matchup at `quality` and minimizes the sum of: rms log error of rpm over the measured curve, squared log error of spin time, mean quantile gap of r/R, and squared log1p gap of collision count. It searches in log space (bounded scalar search for one parameter, bounded Powell for several) with fixed seeds. Times align at the launch (audio) or the first tracked frame (video). Returns `fitted` (`tip_scale` and `drag` are multipliers on the current values, `grip` and `damping` are absolute), `start`, `loss_before`, `loss_after`, `terms_before`, `terms_after`, `series` (`measured`, `before`, `after`: per bey `{t, rpm}`), `radius_quantiles` (`q`, `measured`, `before`, `after`), `apply`, `evaluations`, `sim_time`. `apply` is `{calibration: {flat_scale?, point_scale?}, stadium: {grip?, dampratio?}, beys: {id: {drag}}}`. Applying writes `calibration.json`, saves a stadium (default name `calibrated`) and sets `drag` in each bey. Stadium `dampratio` sets the contact damping ratio (1 by default, lower is bouncier).

Upload media from the GUI with `POST /api/uploads?media=1&name=FILE` (raw body), then pass the returned `path` to the jobs.

## Preferences, recovery, logs and the console

`api.prefs()` returns every preference merged with defaults; `api.set_prefs(patch)` validates against `api.prefs_schema()` (`{sections, prefs: [{key, section, label, type, default, description, choices | min, max}], honored}`) and raises `ValueError` on bad values. Defaults honored server side: `sim.quality` and `sim.time` for battle, stamina, tournament, sweep and robustness jobs; `sim.stadium` for those plus combos and optimize; `sim.launcher` for robustness; `jobs.workers` for the process pool; `journal.max_mb`; `console.timeout`; `console.allow_remote`. Jobs started through `start_job` (app, HTTP, MCP) get them; direct calls such as `api.battle` and the CLI keep their own defaults.

Recovery: `api.recovery()` returns `{crashed, previous, items: [{id, kind: journal|draft|job, time, ...}]}`. `api.recover(items)` restores journal configs, returns draft data under `drafts`, and reruns jobs (`jobs: {old_id: new_id}`); no items means all. `api.discard_recovery(items)` clears them. `api.save_draft(key, data)` stores GUI drafts (`data: null` clears), `api.rerun_job(id)` reruns any job with its saved params, `api.logs(n)` and `api.log_client_error(err)` read and write the log.

The scripting console (`api.console_exec(code, session_id)`, `console_complete`, `console_reset`, `list_scripts`, `get_script`, `save_script`, `delete_script`, `run_script`) is reachable from the CLI `api` command and HTTP. MCP leaves it out on purpose: every function is already a tool, and a code runner would let text inside an imported design steer an agent into running arbitrary code. Over HTTP it refuses unless the server is bound to a loopback address or `console.allow_remote` is on.

## CAD features, sketches, STEP and fit checks

A part with `features = [...]` is built by `cad.py` from its feature history, evaluated in order on top of the part's `template`, `file` or `profile` mesh (or from nothing). A features-only part keeps the coordinates you model it in; add it to `stack` to stack it. `rollback = N` builds only the first N features, `tolerance` sets the chord error in mm (default 0.01), and every number takes `=expressions`. The kernel is manifold3d (exact mesh booleans, every platform). A feature that fails raises `part "<name>" feature <n> "<feature>" (<type>): <reason>` and the bey refuses to load or save.

```toml
[variables]
D = 40
H = 6

[parts.wheel]
material = "steel"

[[parts.wheel.features]]
type = "sketch"
name = "base"
plane = "XY"
entities = [{ id = "c", type = "circle", c = [0, 0], r = 20 }, { id = "h", type = "circle", c = [0, 0], r = 6 }]
constraints = [{ type = "fix", a = "c.c" }, { type = "concentric", a = "c", b = "h" }, { type = "diameter", a = "c", value = "=D" }]

[[parts.wheel.features]]
type = "extrude"
name = "body"
sketch = "base"
distance = "=H"

[[parts.wheel.features]]
type = "fillet"
radius = 1
edges = "top"

[[parts.wheel.features]]
type = "sketch"
name = "slot"
offset = "=H"
entities = [{ id = "r", type = "rect", p = [[-1.5, -25], [1.5, -14]] }]

[[parts.wheel.features]]
type = "cut"
name = "notch"
sketch = "slot"
distance = 2

[[parts.wheel.features]]
type = "pattern"
of = "notch"
n = 3
```

The app saves the same list as one `features = [...]` line of inline tables; both forms load the same.

**Sketch entities** (`id` unique, `construction = true` keeps it out of the profile): `point {p}`, `line {p: [[x0, y0], [x1, y1]]}`, `circle {c, r}`, `arc {c, r, a: [deg0, deg1]}` counterclockwise, `rect {p: [corner, corner]}` axis aligned, `polygon {c, r, n, rot}` regular with circumradius `r`. Lines and arcs that meet end to end form closed outlines; nested outlines become holes.

**References**: an entity id, `<line>.p0|p1`, `<circle|arc|polygon>.c`, `<arc>.start|end`, `<rect>.p0..p3` corners and `.e0..e3` edges, `<polygon>.vK|eK`, plus `origin`, `x_axis`, `y_axis`.

**Constraints** `{type, a, b?, value?}`: `coincident` (two points, or a point and a curve), `horizontal`/`vertical` (a line or two points), `parallel`, `perpendicular`, `angle` (two lines, degrees from a to b), `tangent` (line and circle, or two circles), `equal` (two lines or two circles), `distance` (a line's length, two points, a point and a line, two parallel lines; `axis = "x"|"y"` for a signed horizontal or vertical distance), `radius`, `diameter`, `fix` (a point, optionally `at = [x, y]`, or a whole entity), `concentric`, `point_on`, `symmetric` (points `a`, `b` about line `about`). `solve` comes back as `{dof, status: ok|under|over|inconsistent, message, residual, redundant: [constraint index], equations, unknowns}`.

**Features**

| type | fields |
|---|---|
| `sketch` | `name`, `plane` (`XY`, `XZ` with u = X and v = Z, `YZ`), `offset` along the plane normal, `entities`, `constraints` |
| `extrude` | `sketch`, `distance`, `symmetric`, `reverse`, `through`, `taper` (draft degrees, scales the profile about its center), `op` (`join`, `cut`, `intersect`) |
| `revolve` | `sketch` (u = radius, v = height), `angle` (360), `start`, `op`. Revolves about Z |
| `cut` | `sketch`, `mode` (`extrude` or `revolve`), `distance`, `through`, `symmetric`, `reverse`, `angle`. An extrude cut picks the direction that removes material unless `reverse` is set |
| `hole` | `at` `[[x, y], ...]` or `sketch` (its circle centers or points), `d`, `depth` (through when left out), `from` (`top` or `bottom`) |
| `fillet`, `chamfer` | `radius` or `distance`, `edges`: `top`, `bottom`, `top_bottom` (exact rolling-ball rounds where the walls near the edge are vertical), `all`, `outer` (convex edges, morphological opening), `concave` (inside corners), `{z = [z0, z1]}` or `{r = [r0, r1]}` (convex edges inside that band) |
| `shell` | `thickness`, `open` (`top`, `bottom`, `none`) |
| `pattern` | `of` (an earlier extrude, revolve, cut, hole, boolean or pattern; `body` for the whole part; default the last one), `n` copies in total, `angle` (360 spreads evenly, otherwise first to last) |
| `mirror` | `of` as above, `plane` (`YZ`, `XZ`, `XY`) |
| `boolean` | `op` (`cut`, `union`, `intersect`), `part` (another part of this bey, in its own coordinates before stacking) or `file` (STL, STEP, 3MF, OBJ inside the bey folder; `units` optional), then `scale`, `rotate` [deg], `shift` [mm] |

Every feature takes `name` and `suppress = true`.

| Tool | API | HTTP | CLI | Returns |
|---|---|---|---|---|
| `cad_solve` | `cad_solve(sketch, variables=None)` | `POST /api/cad/solve` `{sketch, variables}` | `api cad_solve` | the sketch with solved coordinates and `solve` |
| `cad_build` | `cad_build(bid, part, features=None, rollback=None, faces=60000)` | `POST /api/beys/<id>/cad` `{part, features?, rollback?, faces?}` | `api cad_build` | `{part, features: [{index, name, type, ok, volume, ms, sketch?} or {ok: false, error} or {suppressed}], error, volume, watertight, bounds, mesh: {vertices, faces}}` in assembly position. Building stops at the failing feature and returns the solid up to it. MCP leaves out `mesh` |
| `export_step` | `export_step(bid, part=None, out=None)`, `step_data(bid, part)` for bytes | `GET /api/beys/<id>/model.step?part=` (attachment) | `step BEY [-o FILE] [--part P]` | `{path, bytes, parts, open_meshes}`. Default path `<bey>/print/<id>.step` |
| `interference` | `interference(bid, tolerance=0.15)` | `GET /api/beys/<id>/interference?tolerance=` | `interference BEY [--tolerance MM]` | `{bey, tolerance, ok, flagged, pairs: [{a, b, status, overlap_volume, clearance, location, bounds?}]}` |

STEP files are AP214 with one product and one named `FACETED_BREP` per part under an assembly, millimetres, planar faces built from coplanar triangles. `interference` checks every pair whose boxes come within `4 * tolerance + 1` mm: `overlap` when the boolean intersection exceeds 1e-4 mm³ (`location` is its centroid), else the minimum gap from manifold3d with `location` at the closest sampled point pair, rated `contact` (under 0.001 mm, parts seated face to face), `tight` (under the tolerance) or `ok`. Open meshes skip the boolean and use sampled distances.

GUI modules: `gui/features.js` exports `renderFeatureTree(el, ctx)` and `gui/sketch2.js` exports `openConstraintSketch(el, {sketch, onApply, onCancel, title, variables})` plus `solve(sketch, variables)`, the same solver in JavaScript. Styles live in `gui/cad.css`.

## Competitive play

All logic lives in `compete.py`; `api.py` exposes it. Bey refs everywhere are a workspace bey id, a catalog id or name (`catalog:<id>` forces the catalog), or a combo `{"wheel", "ring", "track", "tip"}` of stock part names.

| Tool | API | HTTP | CLI |
|---|---|---|---|
| `list_rulesets` `{id?}` | `rulesets()`, `ruleset(id)` | `GET /api/rulesets`, `GET /api/rulesets/<id>` | `rulesets [ID]` |
| `save_ruleset` `{spec}` | `save_ruleset(spec)`, `delete_ruleset(id)` | `POST /api/rulesets`, `POST /api/rulesets/validate`, `DELETE /api/rulesets/<id>` | |
| `check_legality` `{deck, ruleset?}` | `legality(deck, ruleset)` | `POST /api/legality` `{deck, ruleset}` | `legal BEY... --ruleset wbo` |
| `run_meta` | `meta(p)`, job kind `meta` | `POST /api/jobs` `{kind: "meta", params}` | `meta --pool top30 -n 4 --budget 400` |
| `build_deck` | `deck_build(p)`, job kind `deck` | `POST /api/jobs` `{kind: "deck", params}` | `deck --ruleset wbo [--meta FILE]` |
| `simulate_match` | `match(p)`, job kind `match` | `POST /api/jobs` `{kind: "match", params}` | `match A1,A2,A3 B1,B2,B3` |

**Rulesets.** Built-ins: `wbo` (Metal Fight Standard), `wbo-limited`, `wbo-4d`, `wbo-2pt-ko` (the WBBA 2 point knock out optional rule), `no-4d`, `takara-only`, `hasbro-only`, `wbo-burst`, `wbo-burst-gt`, `wbo-burst-limited`, `wbo-burst-classic`, `burst-takara-only`, `burst-hasbro-only`, `wbo-x` and `open` (custom designs allowed, no bans, no duplicate rule). Custom rulesets are stored in `$BEYSIM_HOME/rulesets/<id>.json`. Fields: `id` (lowercase letters, digits, `-`, `_`), `label`, `points` (`over`, `spin`, `separation`, 0 to 5), `match` (`to` 1 to 15, `sets` to win 1 to 5), `battle` (`3on3`, `1on1`, `p3c1`, `counter`), `deck_size` (1 to 5; `1on1` needs 1), `duplicates` (`parts`: no part twice except Faces; `wheels_bottoms`: the WBO Alternative Deck Construction; `none`), `banned_parts` (`[{kind: wheel|ring|track|tip|face, name, reason?, source?, as_of?, verified?}]`), `banned_beys`, `banned_combos` (`[{parts: [2 or more part refs], reason?}]`), `allowed_series`, `allowed_systems` (`Metal System`, `Hybrid Wheel System`, `4D System`), `releases` (`takara`, `hasbro`), `allow_custom`, `class` (`team`, `metal`, `open` or limits, checked on custom designs), `stadium`, `launcher` (`{spin_match, allowed, note}`), `time` (battle limit in seconds), `notes`, `source`, `as_of`, `verified`. Unknown fields and bad values raise `ValueError` naming each problem. Ban names match the catalog through its aliases (Hell is Hades, Basalt is Twisted, Big Bang is Cosmic), and Hasbro retools stay separate parts.

Sources: the WBO Metal Fight Rulebook (docs.google.com/document/d/18nVKBjw8dXsS_bZHwWW_4Q8wAF049DhqPt-DeHb_yr8) for formats, match types, points, deck rules and every ban list, read 2026-12-01; the Beyblade Wiki WBO ban list pages for ban dates. The Limited bans on the three Perseus (Destroyer) rings come only from the wiki and carry `verified: false`. Engine finishes map to WBO finishes: ring-out is an Over finish, spin-out and toppling are Spin finishes, and a battle that reaches the time limit counts as a Spin finish for the bey with more spin left. Draws are replayed.

**`legality(deck, ruleset)`** returns `ok`, `ruleset` (`id`, `label`, `source`, `as_of`, `verified`), `beys` (each `ref`, `id`, `name`, `source` catalog|design|combo, `parts` {kind: name}, `ok`, `violations` [{rule: banned_part|banned_combo|banned_bey|custom|series|system|release|class, kind?, part?, reason, source?, verified?}]), `deck_violations` ([{rule: deck_size|duplicate, kind?, part?, beys?, reason}]) and `count`. Workspace beys made from the catalog or with swapped stock parts are recognized part by part; anything else is a custom part.

**`meta(p)`** params: `ruleset`, `pool` (`"all"` default, `"top30"`, a list or comma string of refs, or `{top, tags, ids, designs}`; tags match type, series, system, release or source; top N ranks by the last saved ratings for the ruleset, then by mass), `designs` (add workspace beys), `n` (battles per pair, sides alternate, default 2), `budget` (most new battles, default 200; cached pairs first, then a round-robin schedule that covers every bey before repeating), `time` (default the ruleset's 30 s), `quality` (`fast`), `stadium` (default the ruleset's, `bb10` for WBO), `seed`. Games are cached in `$BEYSIM_HOME/meta/` keyed by both bey config hashes, stadium, time, quality, seed and the engine version (a hash of `engine.py` and the calibration). Returns `ids`, `names`, `matrix` (row win rate against column, draws half, `null` without games), `games`, `ratings` (best first: `id`, `name`, `elo`, `lo`, `hi` (95%), `se`, `games`, `win_rate`, `tier`, `rank`, `type`, `source`), `tiers` (`[{tier: S..D, beys: [{id, name, elo}]}]`, from 1D k-means on Elo), `counters` ({id: up to 3 `{id, name, win_rate, games}` that beat it}), `finishes` (per bey `wins`, `losses` by `over`, `spin`, `separation`, plus `draws`), `pairs` (`{a, b, games, draws, wins: {a: {over, spin, separation}, b}}`), `cache` (`hits`, `sims`, `pairs_sampled`, `pairs_total`), `excluded` (illegal refs with reasons), `settings` and `ruleset`. Ratings also save to `$BEYSIM_HOME/meta/ratings-<ruleset>.json`.

**`deck_build(p)`** takes the meta params plus `meta` (a finished meta job id or result; otherwise it runs one), `include` (refs that must be in every deck, such as your designs; they must be in the pool), `field` (`{id: weight}`, default weights `10^(elo/400)`), `candidates` (top beys by expected score, default 10), `field_decks` (opponent decks, default 6), `objective` (`expected` or `maximin`) and `top` (default 10). Missing matchups fall back to the Elo prediction. Each pairing's match win probability comes from a dynamic program over (points A, points B, position) with the ruleset's point values per finish; 3on3 solves the secret deck-order game between all 6 orders as a zero-sum matrix game, P3C1 the secret pick, and Counter Battle a minimax over rematch or counter after every loss. Sets combine as a best-of series. Returns `rows` (`beys` [{id, name, score}], `expected`, `worst`, `points_per_game`, `strategy` [{choice, prob}] (the mixed order or pick against the field), `vs` [{deck, p}], `hardest`, `legal`), `field`, `bey_scores`, `decks_evaluated`, `objective` and `ruleset`. The DP lives in `seq_prob(sa, sb, to, O)`, `counter_model`, `solve_game(M)` and `sets_prob(p, sets)` for reuse.

**`match(p)`** params: `a`, `b` (lists or comma strings of refs), `ruleset`, `battle`, `to`, `sets` (overrides), `time`, `quality`, `stadium`, `seed`, `meta` (job id: adds `odds` and drives P3C1 and Counter choices from the solved strategy), `max_battles` (default 30), `force` (play illegal decks). Returns `winner` (`a`, `b` or null), `sets`, `score`, `battles`, `log` ([{battle, set, a: {id, name}, b, winner, result: over|spin|separation|draw, engine_finish, points: {a, b}, score: {a, b}, time, hits, set_won?}]), `odds`, `a`, `b`, `legality` and `ruleset`.

GUI module: `gui/compete.js` exports `renderCompete(el, ctx)` for the Compete workspace: ruleset picker, summary with sourced bans, custom ruleset editor, deck slots with live legality badges, meta run with tier board and heatmap, deck builder and match log. Styles live in `gui/compete.css`.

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
| `GET /api/beys/<id>/link` | Live link `status` |
| `POST /api/beys/<id>/link` `{dir, map, n}` | `link` |
| `DELETE /api/beys/<id>/link` | `unlink` |
| `POST /api/beys/<id>/link/sync` | `sync`: import every file now, returns the event |
| `GET /api/matches`, `POST /api/matches`, `DELETE /api/matches/<id>` | Real match log |
| `GET /api/compare?ids=a,b,c` | `compare` result |
| `GET /api/launchers` | `launchers` catalog |
| `POST /api/beys/<id>/report` `{jobs, images, rules}` | Design report HTML (attachment) |
| `GET /api/beys/<id>/pack` | `.bey` package (attachment) |
| `POST /api/unpack?name=` raw body | New bey from a `.bey` package |
| `POST /api/jobs` `{kind: "robustness", params}` | Starts a robustness job; poll `GET /api/jobs/<id>` for `done`, `total` and `result` |
| `GET /api/prefs`, `PUT /api/prefs` `{key: value}`, `GET /api/prefs/schema`, `POST /api/prefs/reset` `{section}` | Preferences |
| `GET /api/recovery`, `POST /api/recovery/recover` `{items}`, `POST /api/recovery/discard` `{items}` | Crash recovery |
| `GET /api/drafts`, `PUT /api/drafts/<key>` `{data}`, `DELETE /api/drafts/<key>` | GUI drafts for recovery |
| `POST /api/jobs/<id>/rerun` | Rerun a finished or interrupted job with the same params |
| `GET /api/logs?n=`, `POST /api/client-error` `{message, source, line, col, stack}` | Log lines, client error logging |
| `POST /api/console/exec` `{code, session}` | `{result, stdout, stderr, output, error, exception, timed_out, truncated, events, seconds}`; 403 off loopback |
| `POST /api/console/complete` `{text, session}`, `POST /api/console/reset` `{session}` | Completions, fresh namespace |
| `GET /api/scripts`, `GET\|PUT\|DELETE /api/scripts/<name>`, `POST /api/scripts/<name>/run` `{session}` | Saved console scripts |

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
template = "tip"          # or file = "tip.stl"; imports with colors or textures are stored as .glb and served with them in model.glb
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
