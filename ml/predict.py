"""Public inference entrypoint for FrostLink cold-wave risk ML model."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.intelligence.ml_predictor import ColdWaveMLPredictor

_DEFAULT_PREDICTOR = ColdWaveMLPredictor()


def load_model(model_path: str | Path | None = None) -> ColdWaveMLPredictor:
    """Instantiate and attempt to load a Joblib model from disk."""
    predictor = ColdWaveMLPredictor(model_path=model_path)
    predictor.load_model()
    return predictor


def predict_cold_risk(
    temperature_c: float,
    wind_speed_ms: float = 0.0,
    humidity_pct: float = 50.0,
    weather_condition: str = "clear",
    data_source: str = "OBSERVED",
    predictor: ColdWaveMLPredictor | None = None,
) -> dict[str, Any]:
    """Predict cold-wave risk using the Colab-trained model or rule-based fallback."""
    engine = predictor or _DEFAULT_PREDICTOR
    return engine.predict(
        features={
            "temperature_c": temperature_c,
            "wind_speed_ms": wind_speed_ms,
            "humidity_pct": humidity_pct,
        },
        weather_condition=weather_condition,
        data_source=data_source,
    )
