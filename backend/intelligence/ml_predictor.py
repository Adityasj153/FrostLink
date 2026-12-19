"""Optional Scikit-learn / Joblib ML predictor with safe rule-based fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np

from backend.config.logging_config import get_logger
from backend.config.settings import get_settings
from backend.intelligence.cold_wave_risk import assess_cold_wave_risk, compute_wind_chill_c

logger = get_logger("intelligence.ml_predictor")

# Canonical feature contract shared with Google Colab training notebook.
FEATURE_ORDER: tuple[str, ...] = (
    "temperature_c",
    "wind_speed_ms",
    "humidity_pct",
    "wind_chill_c",
)

LABEL_MAP = {
    0: "LOW",
    1: "MODERATE",
    2: "HIGH",
    3: "CRITICAL",
    "LOW": "LOW",
    "MODERATE": "MODERATE",
    "HIGH": "HIGH",
    "CRITICAL": "CRITICAL",
}


def preprocess_features(payload: dict[str, Any]) -> np.ndarray:
    """Validate feature names, handle missing optional values, and return shape (1, 4) array."""
    if "temperature_c" not in payload or payload["temperature_c"] is None:
        raise ValueError("Missing required feature 'temperature_c'.")

    temp_c = float(payload["temperature_c"])
    wind_ms = 0.0 if payload.get("wind_speed_ms") is None else float(payload["wind_speed_ms"])
    humidity = 50.0 if payload.get("humidity_pct") is None else float(payload["humidity_pct"])

    if wind_ms < 0:
        raise ValueError("Feature 'wind_speed_ms' cannot be negative.")
    if not (0.0 <= humidity <= 100.0):
        raise ValueError("Feature 'humidity_pct' must be in [0, 100].")

    wind_chill = (
        compute_wind_chill_c(temp_c, wind_ms)
        if payload.get("wind_chill_c") is None
        else float(payload["wind_chill_c"])
    )

    vector = np.array([[temp_c, wind_ms, humidity, wind_chill]], dtype=np.float64)
    if np.isnan(vector).any() or np.isinf(vector).any():
        raise ValueError("Input features contain NaN or infinite values.")
    return vector


class ColdWaveMLPredictor:
    """Loads a Colab-exported Joblib model when available; otherwise falls back safely."""

    def __init__(self, model_path: str | Path | None = None) -> None:
        cfg = get_settings()
        self.model_path = Path(model_path) if model_path is not None else cfg.resolved_model_path
        self._model: Any = None
        self._load_error: str | None = None
        self._loaded = False

    def load_model(self) -> bool:
        """Attempt to load the Joblib model from disk. Never fabricates a model."""
        if not self.model_path.exists():
            self._model = None
            self._loaded = False
            self._load_error = f"Model file not found at {self.model_path}"
            return False
        try:
            self._model = joblib.load(self.model_path)
            self._loaded = True
            self._load_error = None
            logger.info(
                "Loaded cold-wave ML model",
                extra={"event": "ml.model_loaded", "path": str(self.model_path)},
            )
            return True
        except Exception as exc:
            self._model = None
            self._loaded = False
            self._load_error = str(exc)
            logger.warning(
                "Failed to load ML model; falling back to rule-based engine",
                extra={"event": "ml.model_load_failed", "error": str(exc)},
            )
            return False

    @property
    def is_model_available(self) -> bool:
        return self._loaded and self._model is not None

    def predict(
        self,
        features: dict[str, Any],
        weather_condition: str = "clear",
        data_source: str = "OBSERVED",
    ) -> dict[str, Any]:
        """Predict cold-wave risk level using the loaded ML model or rule-based fallback."""
        X = preprocess_features(features)
        temp_c, wind_ms, humidity, wind_chill = (float(v) for v in X[0])

        if not self._loaded:
            self.load_model()

        if self.is_model_available:
            try:
                raw_pred = self._model.predict(X)[0]
                risk_level = LABEL_MAP.get(raw_pred, LABEL_MAP.get(str(raw_pred).upper(), "MODERATE"))
                confidence: float | None = None
                if hasattr(self._model, "predict_proba"):
                    probs = self._model.predict_proba(X)[0]
                    confidence = round(float(np.max(probs)), 4)

                return {
                    "risk_level": risk_level,
                    "wind_chill_c": round(wind_chill, 2),
                    "model_source": "ML_JOBLIB_MODEL",
                    "model_path": str(self.model_path),
                    "data_source": data_source,
                    "confidence": confidence,
                    "feature_order": list(FEATURE_ORDER),
                }
            except Exception as exc:
                logger.warning(
                    "ML prediction failed; falling back to rule-based engine",
                    extra={"event": "ml.predict_failed", "error": str(exc)},
                )

        fallback = assess_cold_wave_risk(
            temperature_c=temp_c,
            wind_speed_ms=wind_ms,
            humidity_pct=humidity,
            weather_condition=weather_condition,
            data_source=data_source,
        )
        fallback["fallback_reason"] = self._load_error or "ML model unavailable"
        return fallback
