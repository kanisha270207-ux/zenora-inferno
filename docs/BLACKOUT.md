# Mission 01: THE BLACKOUT

## Run it

From `backend/`. It needs no internet.

```bash
python -m app.cli blackout                       # all three scenarios, about 4 amplesminutes each on two cores
python -m app.cli blackout --scenario BLIND01 --quick   # about two minutes, fewer s
python -m app.cli blackout --twins               # adds the synthetic twin tests
```

Finished results ship in `reports/blackout`, so the app works straight away.

| File | Contents |
|---|---|
| `blind_forecasts.csv` | 40,960 rows: every cell at every blind checkpoint, with four probabilities |
| `containment_plan.csv` | Every unit's missions, times and treated cells |
| `evaluation.md` | Scores on CAL01, simpler methods, and synthetic twins |

The brief gives no file format for submissions. The columns follow the names in `calibration_truth.csv`: `p_burning_now`, `p_affected_now`, `p_new_affected_3` (30 min), `p_new_affected_6` (60 min).

**Offline:** the command and stored results need no network. So does the web app, sign-in included. Only the first installation and the background map use the internet.

## What the data turned out to contain

| Finding | What the system does |
|---|---|
| Fractions and percentages mixed, km/h and m/s mixed, 186 elevations in feet | Converts to one unit |
| 1,354 repeated thermal packets, 90 repeated terrain rows | Keeps one of each |
| `-999` codes, blanks, impossible values such as 1.35 and -0.35 | Rejects them and counts them on screen |
| Packets arrive up to 12 steps late | Uses a reading as evidence about the step it was measured in, once it has arrived |
| About 6.5% of readings are false hot spots | Models them. One hot reading does not make a fire |
| DRONE_B drifts high for hours, GROUND_A drifts low | Estimates each source's drift from the data at every step |
| `quality_hint` barely separates good readings from false alarms | Ignores it |
| Wind swings suddenly, at a different time in each scenario | Estimates wind separately for each scenario |
| `y` grows northwards, so row 0 is the southern edge | Draws and computes it that way |

## Method

1. **Spread law.** A logistic regression on `historical_transitions.csv` gives the chance that a burning cell ignites a neighbour in ten minutes, from fuel, moisture, slope, wind and distance. CAL01 was used to check it, and it was left untuned because no variation was clearly better.
2. **Reconstruction.** The hidden state is the step at which each cell caught fire and how long it burned (4 to 7 steps). Gibbs sampling draws whole fire histories in proportion to how well they explain both the readings and the spread law. Twelve independent chains track the fire from step 1, adding packets as they arrive.
3. **Forecast.** Each sampled fire is run forward 30 and 60 minutes. The forecast therefore carries the doubt about where the fire is now.
4. **Containment.** Each candidate mission is tested on 48 possible fires. The one that spares the most cells is chosen, then the next, until every useful unit is sent. The finished plan is scored on 400 fires the planner did not see.

Units keep their speed, capacity and cooldown from `resources.csv`. Position and cooldown carry over from one checkpoint to the next.

## Rules kept

- **No peeking.** Packets are filtered by arrival step first. A test corrupts every later packet and checks that nothing changes.
- **CAL01 labels only score.** They are never an input to a reconstruction.

## Honest limits

- CAL01 also taught the system how the sensors behave, so its scores are slightly optimistic.
- The system overestimates CAL01's area at steps 18 and 30 by about 20%. On twin fires the average error is about 2%, which suggests that fire was simply smaller than usual.
- At step 66 it expected fewer new cells than occurred: 307 against 409.
- Wind is assumed to persist for the hour. A swing inside that hour cannot be foreseen.
- **Unit behaviour is our assumption.** The files do not say what a unit does on arrival. Here, treated cells can no longer ignite, burning cells are not extinguished, and travel is in a straight line.
- Choosing missions one at a time is a good rule, not a proof of the best plan.
- The blind plans assume no earlier unit changed the fire, because the supplied observations show an unfought fire.
