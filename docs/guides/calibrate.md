# Calibrate against real beys

beysim's physics comes from geometry and published weights, and two inputs carry real uncertainty: the shapes of stock parts and how much of a flat tip touches the floor. Calibration measures your own beys and fits the simulation to them. Every later simulation uses the fit.

Open **Simulate › Calibrate…**. The panel has four kinds of measurement, from quickest to richest.

## Stopwatch spin times

The fastest start. Launch a bey, time it until it stops, and enter the bey, the launch rpm and the seconds under **Spin times from a stopwatch**. Three or four beys with different tips work best. **Fit spin times** tries a range of flat and point tip friction scales and keeps the pair with the lowest error across your times.

```
$ python3 beysim.py calibrate stock-attack:7000:31.5 stock-stamina:7000:140
```

## Spin from sound

Record a launch with your phone held near the stadium and drop the file under **Spin from sound**. beysim follows the spin tone through the whole spin and plots rpm over time, with the launch rpm, the spin time and a fitted spin-loss curve. Give the number of sound pulses one turn makes (the blades or attack-ring points that rub), or a rough launch rpm and it works that out.

```
$ python3 beysim.py rpm-from-audio launch.m4a --contacts 3
```

## Paths from video

Film the stadium from straight above and drop the clip under **Paths from video**. beysim finds the stadium edge (or you drag the circle onto it) and tracks one or two beys: positions in millimetres, speed, distance from center, collisions, ring-outs and when each bey stopped. If a bey rests in one spot for most of the clip, start filming before the launch.

## Fit the physics

With a recording, a video or both, **Fit** simulates the same beys with the same launch and tunes tip friction, air drag, stadium grip and bounciness until the simulated spin decay, spin time, radius over time and hit count match. **Apply** saves the result: tip friction to your calibration, grip and bounciness to a stadium named `calibrated`, and drag to each bey.

```
$ python3 beysim.py fit-media stock-attack --audio launch.m4a --video clash.mp4 --apply
```

## Real match results

Under **Real matches**, log a series between two beys: the stadium, wins per side by finish (ring-out, burst, spin, xtreme), draws and optionally each side's launch rpm. **Log match** saves it.

- **Compare with sim** simulates every logged matchup and lists the real win rate with its 95% interval, the simulated win rate, the difference and both finish mixes.
- **Fit to matches** tries a grid of tip friction, stadium grip and bounciness values and keeps the one that makes your real results most likely. The table lists every candidate with its loss.
- **Apply** saves the fit. Grip and bounciness go into a stadium named after the match stadium plus `-matches`.

```
$ python3 beysim.py matches add stock-attack stock-stamina ring-out=3 / spin=2 --stadium classic
$ python3 beysim.py matches compare
$ python3 beysim.py matches fit --fit tip_scale,grip --apply
```

**Reset calibration** brings back the defaults. See [Calibrate](#analyze-calibrate) and [Spin from sound and paths from video](#analyze-media) for the full reference.
