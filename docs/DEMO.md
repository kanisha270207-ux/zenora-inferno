# Demonstration guide

About ten minutes for everything, or three for Blazewatch alone.

## Before

- Start the app once on the presentation laptop. Any email and password signs in with the role you pick, and the same email brings back your saved work.
- In INFERNO LAB, run the default experiment so a finished one is ready.
- Check that the background map loads on the venue's network. Everything else works offline.

## Blazewatch first, 3 minutes

Lead with this if time is short.

1. Open **Blazewatch**, **Reference fire**, 7 h, **Burning**. "This is our reconstruction. The sensors never show this."
2. Choose **Compare**. Dark red is correct, lavender is missed, peach is over-called. The errors sit at the edges.
3. Open **Doubtful readings**. Hundreds of false hot spots were outvoted by the evidence around them.
4. Point at **Sensor health**. DRONE B drifted high for hours. Nobody told the system.
5. Switch to **Fire 1**, step through 3 h to 11 h on **New in 60 min**.
6. In **Unit deployment**, compare the three plans, then open one dispatch for its reasons.
7. Close on **Accuracy** Believing the latest reading scores 0.15 for the next hour. We score 0.55.

## The rest of the platform

1. **Sign-in, 30 s.** The scene behind the form is a stored simulation, replayed. Sign in.
2. **Fire map, 1 min.** Real California fires. Drag **Smallest fire** up to isolate the giants: Rim, Rush and Cedar.
3. **AI Prediction Centre, 1 min.** Region, 2 August 2015, **Predict risk**. The black dots are cells where a fire was really recorded that week. Point at **Risk bands**: in testing, 26% of Very high cells had a fire, against 0.5% of Low.
4. **INFERNO ENGINE, 1 min.** Run with no response. Raise the wind and run again. Press **Verify**.
5. **Strategy Optimisation, 1 min.** **Compare on one fire**, and say it aloud: one fire proves nothing, which is what the lab is for.
6. **INFERNO LAB, 1 min.** Open the finished experiment. One dot per seed, paired differences, and a plain statement when there is no clear difference.
7. **Containment Intelligence, 1 min.** Play the replay, open a decision, show the alternatives.
8. **Copilot, 30 s.** Ask why the optimiser sent resources there. Follow its evidence link. Then type "There is smoke near my house": it stops talking about simulations and gives emergency numbers.

## Questions to expect

| Question | Answer |
|---|---|
| Did you use future data? | No. Packets are filtered by arrival time first, and a test corrupts every later packet to prove it. |
| Why only 0.55 for the next hour? | Which cells burn is partly chance. Even starting from the true fire, the same measure reaches about 0.9, so most of the gap is the missing information. |
| Did you tune on CAL01? | We learned sensor behaviour from it. The spread law comes only from the history file. |
| Is the containment realistic? | The units' speed, capacity and cooldown are yours. What they do on arrival is our assumption, because the files do not say. |
| Is the optimiser really better? | On 40 unseen synthetic landscapes: 13% less burned than nearest-fire dispatch and 31% less travel. Against simple risk ranking, only 2% less burned but 35% less travel. |
| Is it optimal? | Only for its one-step goal. We do not claim the smallest burned area. |
| Is the AI any good? | ROC-AUC 0.855 on later years. A simple seasonal average gets 0.845, and we show that in the app. |
| Is the simulator validated? | No. Its direction of response is tested; its speed and size are not calibrated. |
| Why not Indian data? | Upload is ready for FIRMS or Forest Survey of India files. We did not have access while building. |
