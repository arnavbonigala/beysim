# Prepare a part for metal printing

The **Make** workspace ({{Mod+4}}) takes a design from simulation to a print vendor. This guide runs the checks, solves stress in the parts that take hits, balances the bey and exports a manufacturing package.

## Run the checks

Press **Run checks** ({{Mod+K}}). The **Make** panel lists:

- [Rules](#make-rules): mass, diameter with moving parts at full travel, height and the class limits, pass or fail.
- [Printability](#make-print): per part, the thinnest wall, the process minimum and recommended wall, overhang area, sealed voids and whether the mesh is watertight.
- [Durability](#make-durability): contact pressure at the hitting edge and bending at blade roots for a 60 N hit, or the hardest hit from your battles, with a safety factor against the material's yield.

## Solve stress with FEA

Open the **Manufacturing** panel. Under **Stress analysis (FEA)**, set the spin and optionally a hit force or a finished battle job, then press **Run FEA**. Each part is meshed into quadratic tetrahedra, clamped where it seats, and loaded with the hit at its real contact point plus the centrifugal pull at your launch rpm.

![Von Mises stress painted on Striker's maraging steel blades, with peak stress, yield and safety factor per part](img/fea.jpg)

The table lists peak von Mises stress, yield, safety factor and fatigue life in battles per part. **Show** paints a part by stress, displacement or safety factor in the 3D view. See [FEA and manufacturing](#make-fea) for the model and its limits.

```
$ python3 beysim.py --json battle my-bey stock-attack -n 8 > battle.json
$ python3 beysim.py fea my-bey --battle-job battle.json
```

## Balance it

[Balance](#make-balance) reports the imbalance and the principal axis tilt, and lists computed corrections: a tungsten counterweight or a drilled hole, on one plane or two, with its mass, radius, angle, height and the residual it leaves. **Apply** adds a counterweight as a real part and saves a version you can undo.

## Plan the print

Pick a **Process**. beysim applies that process's shrink compensation, searches 160+ orientations per part, places column supports under every overhang and adds machining stock on the bore, the tip contact and the mating faces. The **Print orientation** table ranks orientations by build height, overhang, support volume and plate contact.

## Export

**Export zip** writes one folder per part: the compensated, oriented print STL, the supports, a build 3MF with both, the finished STL, and a traveler in JSON and Markdown with the process, shrink factors, orientation, machining steps and FEA safety factors. Send it with a [design report](#make-report).

```
$ python3 beysim.py manufacture my-bey --process binder_jet -o my-bey.zip
$ python3 beysim.py report my-bey --job battle.json -o my-bey.html
$ python3 beysim.py step my-bey -o my-bey.step
```
