# Your first bey

This walkthrough takes a stock bey from the catalog, changes it, battles it against another bey and checks whether it can be printed. It takes about ten minutes.

## Start beysim

Double-click `beysim.command` on a Mac or `beysim.bat` on Windows. The first launch installs the Python packages it needs, which takes a few minutes. After that the app opens straight away. See [Installation](#install) if it does not start.

Your workspace opens with a few sample beys in the [Outliner](#design-outliner) on the left: Striker, a design made of imported STL parts, and a set of stock beys.

![The Design workspace with Striker open](img/design.jpg)

## Pick a stock bey

1. Choose **File › New Bey** ({{Mod+N}}).
2. Set **Start from** to **A stock bey from the catalog**, set **System** to **Metal Saga** and type `storm pegasus` into **Search**.
3. Pick **Storm Pegasus 105RF** under **Stock bey** and choose **Create**.

The bey opens with its five parts in stack order, bottom to top: tip, track, wheel, ring and face. Every part has its published weight, so the status bar at the bottom already reads 36.2 g, 43.4 mm across.

## Change a part

Click the **track** in the outliner. [Properties](#design-properties) on the right shows its settings. To swap in a different stock track, choose **Swap stock** under the parts list, set **Part type** to **Track**, pick **C145** and choose **Swap in**. The bey rebuilds and saves on its own.

You can also change any number directly: pick the **wheel** and set **r out** to `19.5`. Every edit saves after a short pause, and {{Mod+Z}} undoes it.

## Battle it

1. Switch to the **Simulate** workspace ({{Mod+2}}).
2. In [Battle Setup](#sim-battle), set the second slot to **Stock Defense**.
3. Set **Battles** to `8` and **Accuracy** to **Fast**, then press **Run battles** ({{Mod+Enter}}).

Eight battles run in parallel. [Results](#sim-hits) lists wins, points and finishes per bey, and every battle with its winner. Click a battle to replay it in 3D and scrub the [Timeline](#sim-timeline). [Graphs](#sim-graphs) plot spin, tilt, height, speed, distance from center and energy over time.

![A battle replay with the timeline, spin and tilt graphs and results](img/battle.jpg)

The same battle from a terminal:

```
$ python3 beysim.py battle storm-pegasus-105rf stock-defense -n 8 --quality fast
battle 1: Stock Defense wins (Storm Pegasus 105RF toppled) at 10.06s, 0 hits
battle 2: Stock Defense wins (Storm Pegasus 105RF spin-out) at 2.09s, 0 hits
...
Storm Pegasus 105RF: 0 wins (0%), 0 points
Stock Defense: 8 wins (100%), 8 points  [toppled 6, spin-out 2]
draws 0, average 7.26s and 2.2 hits, peak impact 98.2 N
```

## Check it

Switch to **Make** ({{Mod+4}}) and press **Run checks** ({{Mod+K}}). The [Rules](#make-rules) table lists mass, diameter and height against the class limits. [Printability](#make-print) lists the thinnest wall, overhang area and sealed voids per part for its print process. [Durability](#make-durability) gives the contact pressure and bending stress at a 60 N hit with a safety factor per part.

## Next steps

- [Import parts from your CAD tool](#guide-cad) and battle your own designs.
- [Tune a design with the optimizer](#guide-optimize).
- [Prepare a part for metal printing](#guide-make).
