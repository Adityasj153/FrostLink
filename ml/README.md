# FrostLink ML Integration (Google Colab)

The backend is designed to consume a Scikit-learn model trained separately in Google Colab.
No fabricated training data or invented model metrics are shipped in this repository.

## Expected model file

```
ml/models/cold_risk_model.joblib
```

## Input feature contract

Feature order must match `FEATURE_ORDER` in `ml/preprocessing.py`:

| Index | Name | Type | Description |
| --- | --- | --- | --- |
| 0 | `temperature_c` | `float` | Ambient temperature in degrees Celsius (required) |
| 1 | `wind_speed_ms` | `float` | Wind speed in metres per second (`>= 0`, defaults to `0.0`) |
| 2 | `humidity_pct` | `float` | Relative humidity in `%` (`0..100`, defaults to `50.0`) |
| 3 | `wind_chill_c` | `float` | Computed WMO wind chill in °C (derived if omitted) |

## Target label mapping

| Integer or string label | Meaning |
| --- | --- |
| `0` or `"LOW"` | Low cold-wave risk |
| `1` or `"MODERATE"` | Moderate cold-wave risk |
| `2` or `"HIGH"` | High cold-wave risk |
| `3` or `"CRITICAL"` | Critical cold-wave risk |

## Exporting from Google Colab

```python
import joblib
from google.colab import files

# After fitting your real Scikit-learn Pipeline / estimator on labelled data:
joblib.dump(model, "cold_risk_model.joblib")
files.download("cold_risk_model.joblib")
```

Copy the downloaded file into `ml/models/cold_risk_model.joblib`. If the file is missing or fails to load, `ColdWaveMLPredictor` automatically falls back to the documented rule-based baseline engine in `backend/intelligence/cold_wave_risk.py`.
