# Import parts from your CAD

beysim takes parts from Fusion 360, Onshape, SolidWorks, FreeCAD or any tool that exports STL, 3MF, STEP, OBJ, GLB or PLY. This guide covers a one-off import and the live link that re-imports every time you save.

## Export from your CAD tool

- Export each part **in assembly position** with the **spin axis on Z**. beysim keeps the positions, so the parts stack the way you modeled them.
- SolidWorks uses Y up by default. Set **File up axis** to Y on import, or rotate the assembly before export.
- Units are detected from the size of the model, so millimetres and inches both work.
- A single file holding a whole assembly is fine: each body becomes its own part.
- GLB, OBJ, 3MF, PLY and STEP keep their colors and textures. Pick **Original look** in the display style menu (or press {{W}}) to see them.

## Import

Drag the files onto the window, or choose **File › Open or Import** ({{Mod+O}}).

- With no bey open, the files become a new bey.
- With a bey open, they are added to it as new parts.
- A `.bey` share file always opens as a new bey.

Each imported part shows a **CAD** badge in the outliner. Give each part a material in [Properties](#design-properties) so its mass is right, or type its measured mass into **Mass override**. Mark the part that touches the floor as the tip with **Floor contact**.

Check the stack in the 3D view. If a part sits in the wrong place, press {{G}} and drag it, or type an offset. Moves are stored as a shift, so the part keeps its place in the automatic stack.

From a terminal:

```
$ python3 beysim.py import wheel.step tip.stl --name "My Bey"
$ python3 beysim.py import https://www.printables.com/model/77930
```

## Keep it in sync with a live link

The live link watches the folder your CAD tool exports to. Every time you save a file there, beysim:

1. Keeps the current design as a version.
2. Re-imports that file into the part with the same name. A new file name adds a new part.
3. Runs the rule and fit checks.
4. Battles the new version against the previous one and lists the result in the History tab.

Open **Properties › History**, paste the export folder into **Live link** and choose **Link folder**. Set **Battles per change** to `0` to skip the battles. Files saved while beysim is closed are picked up the next time it starts, and **Import all now** re-imports every file in the folder.

```
$ python3 beysim.py link my-bey ~/CAD/exports -n 4
watching ~/CAD/exports for my-bey; press Ctrl+C to stop
```

Every re-import keeps its own mesh file, so older versions keep their geometry and you can [battle any version against the current one](#history).

## Model parts inside beysim

For parts that are easier to describe with numbers, use the [Feature Tree](#design-cad): sketches with constraints, extrude, revolve, fillet, patterns and booleans, all driven by [variables](#design-variables). Feature parts export as STEP for your CAD tool and print vendor.

![The Feature Tree with a sketch, revolve, extrude, circular pattern and fillet building a bladed wheel](img/cad.jpg)

## Related

- [CAD import reference](#design-import)
- [Feature history CAD](#design-cad)
- [History and versions](#history)
