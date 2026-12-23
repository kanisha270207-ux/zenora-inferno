# Model evaluation report

Generated from the models trained by `python -m app.cli seed`.

## Model: California fire history v1

**Data:** California weekly fire history by 0.5° cell, 2004-2015 (processed)

**Checksum of training data:** `81eda4f01788ddef…`

### Test design

Later dates held out. Trained on 91,728 rows (3,834 fires); tested on 30,772 rows from 2012-12-26 on (974 fires). The decision threshold and risk bands were set on data from 2011-03-09 to the start of the test period.

### Results on later dates

| Model | ROC-AUC | PR-AUC | Precision | Recall | F1 | Brier |
|---|---|---|---|---|---|---|
| Random Forest | 0.855 | 0.191 | 0.243 | 0.334 | 0.281 | 0.0278 |
| Logistic regression | 0.829 | 0.182 | 0.177 | 0.496 | 0.261 | 0.0283 |
| Usual rate for the place and season | 0.845 | 0.178 | 0.203 | 0.382 | 0.265 | 0.0813 |
| Constant base rate | 0.500 | 0.032 | 0.000 | 0.000 | 0.000 | 0.0307 |

**Random Forest against “Usual rate for the place and season”:** ROC-AUC +0.010 (95% interval +0.004 to +0.018), PR-AUC +0.013 (+0.002 to +0.023). Intervals resample whole dates.

### Random Forest confusion matrix

| | Predicted no fire | Predicted fire |
|---|---|---|
| No fire | 28,787 | 1,011 |
| Fire | 649 | 325 |

### Unseen places

ROC-AUC 0.879, PR-AUC 0.262 (1 degree blocks held out in turn, training period only).

### Risk bands

| Band | Test rows | Share with a recorded fire |
|---|---|---|
| Low | 17,164 | 0.47% |
| Moderate | 8,807 | 2.90% |
| High | 3,748 | 9.82% |
| Very high | 1,053 | 25.74% |

### Feature importance

Drop in ROC-AUC when a feature is shuffled in the test period.

| Feature | Mean | SD |
|---|---|---|
| Usual fires this season | 0.1361 | 0.0078 |
| Fires here, last 52 weeks | 0.0183 | 0.0018 |
| Fires statewide, last 4 weeks | 0.0105 | 0.0017 |
| Fires here, last 4 weeks | 0.0083 | 0.0011 |
| Time of year (cosine) | 0.0019 | 0.0017 |
| Time of year (sine) | -0.0009 | 0.0005 |

### Limitations

- A score is an estimate from patterns in past data, not a forecast that a fire will happen. 974 fires in 30,772 later rows were used to test it.
- This model has no weather or vegetation inputs. It learns only from where and when fires were reported before.
- Reporting differs between agencies and years, so gaps in the record can look like low risk.
- In the unseen-places test, each place still brings its own past fire record. It does not show how the model does where no records exist.
- The Random Forest is only slightly better than the simpler “Usual rate for the place and season” baseline (ROC-AUC 0.855 against 0.845, a gain of +0.010 with a 95% interval from +0.004 to +0.018).

## Model: Synthetic landscape risk v1

**Data:** Synthetic ignition dataset, seed 7 (synthetic)

**Checksum of training data:** `3274b686fddfb833…`

### Test design

Later dates held out. Trained on 8,998 rows (652 fires); tested on 3,002 rows from 2023-07-02 on (170 fires). The decision threshold and risk bands were set on data from 2022-08-05 to the start of the test period.

### Results on later dates

| Model | ROC-AUC | PR-AUC | Precision | Recall | F1 | Brier |
|---|---|---|---|---|---|---|
| Random Forest | 0.818 | 0.191 | 0.201 | 0.365 | 0.259 | 0.0491 |
| Logistic regression | 0.829 | 0.214 | 0.182 | 0.512 | 0.268 | 0.0486 |
| Constant base rate | 0.500 | 0.057 | 0.000 | 0.000 | 0.000 | 0.0537 |

**Random Forest against “Logistic regression”:** ROC-AUC -0.012 (95% interval -0.022 to -0.001), PR-AUC -0.023 (-0.049 to +0.000). Intervals resample whole dates.

### Random Forest confusion matrix

| | Predicted no fire | Predicted fire |
|---|---|---|
| No fire | 2,585 | 247 |
| Fire | 108 | 62 |

### Risk bands

| Band | Test rows | Share with a recorded fire |
|---|---|---|
| Low | 1,790 | 1.23% |
| Moderate | 786 | 9.29% |
| High | 312 | 13.78% |
| Very high | 114 | 28.07% |

### Feature importance

Drop in ROC-AUC when a feature is shuffled in the test period.

| Feature | Mean | SD |
|---|---|---|
| Fuel moisture | 0.0519 | 0.0078 |
| Vegetation: Moist forest | 0.0164 | 0.0030 |
| Relative humidity | 0.0149 | 0.0059 |
| Rainfall | 0.0134 | 0.0037 |
| Vegetation density | 0.0063 | 0.0013 |
| Vegetation: Grassland | 0.0060 | 0.0024 |
| Time of year (sine) | 0.0049 | 0.0036 |
| Slope | 0.0047 | 0.0006 |
| Wind speed | 0.0040 | 0.0035 |
| Vegetation: Dry forest | 0.0011 | 0.0007 |
| Elevation | 0.0002 | 0.0012 |
| Vegetation: Cropland | -0.0004 | 0.0002 |
| Vegetation: Shrubland | -0.0005 | 0.0003 |
| Time of year (cosine) | -0.0006 | 0.0015 |
| Temperature | -0.0027 | 0.0013 |

### Limitations

- Trained on synthetic data. Its metrics show how well the model recovers the rules used to generate that data. They say nothing about real fires.
- A score is an estimate from patterns in past data, not a forecast that a fire will happen. 170 fires in 3,002 later rows were used to test it.
- The Random Forest is no better than the simpler “Logistic regression” baseline (ROC-AUC 0.818 against 0.829, a gain of -0.012 with a 95% interval from -0.022 to -0.001).
