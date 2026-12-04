# Run battles and read the results

A battle drops 2 to 6 beys into a stadium and runs the physics until one wins or time runs out. This guide covers setting one up, reading the numbers and choosing settings that match your question.

## Set up a battle

Open the **Simulate** workspace ({{Mod+2}}). In [Battle Setup](#sim-battle):

1. Pick a bey for each slot. **Add a bey** adds up to six.
2. Set each bey's launch: rpm, style, tilt, spin direction, a launcher and pull, and a mode. Leave a field empty to use the bey's own default.
3. Pick a **Stadium**. **Adjust the stadium** changes grip, depth and other fields for this run only. To save a stadium, use the [Stadium Designer](#sim-stadium).
4. Set **Battles**, the **Time limit** and **At the time limit** (most spin left wins, or a draw).
5. Pick **Accuracy**: **Fast** for exploring, **Normal** or **Fine** for numbers you report.

Press **Run battles** ({{Mod+Enter}}). Battles run in parallel on every core but one.

## Read the results

[Results](#sim-hits) lists battle count, draws, mean battle time, mean hits and the peak and median hit force, then each bey's wins, points and finishes. Below that, every battle is listed with its winner, finish and time.

- **Click a battle** to load its replay. Trails, velocity vectors, spin axes and hit markers are toggles in the 3D view's top bar.
- **The timeline** marks every hit and finish. {{Space}} plays and pauses, {{J}} {{K}} {{L}} shuttle, {{Left}} and {{Right}} step a frame.
- **Graphs** plot spin, tilt, height, speed, distance from center and kinetic energy, sampled every 0.05 s.
- **The hits table** lists each impact with its peak force in newtons, the time, the distance from center and the height. Click a hit to jump to it.

**File › Export** saves the battle data as CSV or JSON, or the replay as a video.

## How many battles to run

Each battle uses its own random seed, the way real launches differ. A win rate from 8 battles has a wide margin: 6 wins out of 8 is anywhere from 41% to 93% at 95% confidence. For a number you want to compare, run 30 or more, or use [Robustness](#analyze-robustness), which samples launches from a person profile and reports the win rate with its interval.

## Launch like a person

A **person profile** is a launcher, a pull (weak, normal, strong or a force in newtons), a technique (flat, bank, sliding or angled), a consistency from 0 to 1 and a grip. Each battle draws its rpm, tilt, sideways speed, aim and starting spot from that person. See [Launchers and launch control](#sim-launchers).

## From a terminal

```
$ python3 beysim.py battle striker stock-attack -n 8 --rpm 6500,7900 --stadium bb10
$ python3 beysim.py stamina striker stock-stamina -n 4
$ python3 beysim.py tournament striker stock-balance stock-attack stock-defense
$ python3 beysim.py robustness striker --opponent stock-defense --launcher string_launcher --technique sliding --consistency 0.5 -n 40
```

Add `--json` to any command for the full result, including every recorded channel.

## Related

- [Stadium designer](#sim-stadium)
- [Burst beys](#design-burst) and [Beyblade X beys](#design-x) for burst finishes and Xtreme Dash
- [How accurate it is](#accuracy)
