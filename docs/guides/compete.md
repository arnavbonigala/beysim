# Build a tournament deck

The **Compete** workspace ({{Mod+5}}) checks decks against real World Beyblade Organization rules, rates the field and builds the deck with the best chance to win a full match.

## Pick a ruleset

Choose one under **Ruleset**: WBO Metal Fight Standard, Limited or 4D; WBO Burst Standard, GT, Limited or Classic; WBO Beyblade X; or a house format. **Custom** opens the editor for your own points per finish, match length, deck size, bans and allowed systems. See [Compete](#compete) for every format.

## Check a deck

Add three beys under **My deck**. Each slot shows a live badge naming every banned part, banned combination and repeated part. **Validate** checks the whole deck.

```
$ python3 beysim.py legal lightning-l-drago-100hf-bb-43 storm-pegasus-105rf-bb-28 earth-eagle-145wd-bb-47 --ruleset wbo
```

## Rate the field

Under **Meta**, pick a **Pool** (the top of the catalog, the whole legal catalog, your deck or beys you pick), the battles per pair and a budget, then **Run meta**. You get Bradley-Terry ratings with 95% intervals, an S to D tier list, a win-rate heatmap and each bey's counters. Results are cached, so a rerun only simulates new matchups. See [Meta ratings](#compete-meta).

![Meta ratings and win-rate heatmap](img/compete.jpg)

## Build the deck

**Build decks** ranks legal 3-bey decks by the chance to win a full match against the field. It is computed exactly over every score state for the ruleset's battle type: 3on3 deck order, Pick 3 Choose 1, or Counter Battle with a rematch or counter after each loss. Rank by the expected result or by the worst case against counter-picks. **Use** puts a deck in your slots.

## Play a match

**Play match** runs a complete match in the physics engine: deck order, points by finish, replayed draws, first to 3 or 5 and best of three sets, with a battle-by-battle log.

```
$ python3 beysim.py meta --pool top30 -n 4 --budget 400
$ python3 beysim.py deck --ruleset wbo --pool top12
$ python3 beysim.py match A1,A2,A3 B1,B2,B3
```
