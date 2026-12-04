# Tune a design with the optimizer

The optimizer searches the numbers you choose for the design that scores best on a goal, while every candidate stays legal. This guide tunes a wheel's radius and a tip's mass for stamina.

## Drive the design with variables

Variables make the best knobs. On **Properties › Variables**, add `R = 19`. Then set the wheel's **r out** to `=R` and its **height** to `=R / 4`. Changing R now reshapes the wheel. See [Variables and expressions](#design-variables).

## Set up the search

Open **Analyze** ({{Mod+3}}) and pick the **Optimize** tab.

1. **Bey**: the design to tune.
2. **Maximize**: **Stamina (spin time)**, **Win rate against opponents**, or **Both, weighted**. For win rate, pick one or more **Opponents**.
3. **Knobs**: choose **Add knob** for each number. A knob is a path and a range, such as `variables.R` from 17 to 22, or `parts.tip.mass` from 0.5 to 2 with a step of 0.25.
4. **Limits**: **Max mass** and **Max diameter** on top of the bey's class rules. Candidates that break a limit are rejected before any simulation runs.
5. **Designs to simulate**: the budget. 30 to 60 is a good start for two knobs.

Press **Run**. A Latin hypercube batch covers the whole range first, then each round samples around the best design so far and narrows in. Every candidate runs with the same seeds, so differences in score come from the design.

## Read the result

The chart shows the best score after each evaluation. The table ranks every candidate with its knob values, spin time, win rate, mass, diameter and legality. **Sensitivity** shows how strongly each knob moved the score. **Save as bey** saves any candidate as a new design.

With the stamina goal, a bey still spinning at the time limit scores its projected spin time along its rpm decay down to its wobble speed, so long spinners still rank apart.

## From a terminal

```
$ python3 beysim.py optimize my-bey --knob variables.R=17:22 --knob parts.tip.mass=0.5:2:0.25 \
    --goal stamina --budget 40 --quality fast --limit max_diameter=44 --save-as "My Bey Tuned"
$ python3 beysim.py optimize my-bey --knob variables.R=17:22 --goal weighted \
    --opponent stock-attack --opponent stock-defense --weight 0.3
```

## Other searches

- [Combo finder](#analyze-combos) tries every combination of the parts you pick per slot.
- [Sweep a setting](#analyze-sweep) varies one number across a list of values.
- **Solve** on the Variables tab finds the value of one variable that gives a target mass, diameter, inertia or wobble speed.
