"""Tests for OpenWeather integration, caching, rule-based risk, and ML Joblib loading."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import joblib
import numpy as np
import pytest
import requests
from sklearn.dummy import DummyClassifier

from backend.config.settings import load_settings
from backend.intelligence.cold_wave_risk import assess_cold_wave_risk
from backend.intelligence.ml_predictor import ColdWaveMLPredictor
from backend.services.weather_service import get_weather_risk


def test_rule_based_cold_wave_risk_levels():
    critical = assess_cold_wave_risk(temperature_c=-3.0, wind_speed_ms=10.0, humidity_pct=85.0, weather_condition="snow")
    assert critical["risk_level"] == "CRITICAL"

    low = assess_cold_wave_risk(temperature_c=20.0, wind_speed_ms=1.0, humidity_pct=40.0, weather_condition="clear sky")
    assert low["risk_level"] == "LOW"


def test_ml_predictor_falls_back_when_model_missing(tmp_path):
    predictor = ColdWaveMLPredictor(model_path=tmp_path / "missing.joblib")
    res = predictor.predict({"temperature_c": 1.0, "wind_speed_ms": 6.0, "humidity_pct": 80.0})
    assert res["model_source"] == "RULE_BASED_BASELINE"
    assert res["risk_level"] in {"HIGH", "CRITICAL"}


def test_ml_predictor_loads_valid_joblib_model(tmp_path):
    model_path = tmp_path / "cold_risk_model.joblib"
    X_dummy = np.array([[0.0, 5.0, 80.0, -4.0], [20.0, 1.0, 40.0, 20.0]])
    y_dummy = np.array([3, 3])
    clf = DummyClassifier(strategy="most_frequent")
    clf.fit(X_dummy, y_dummy)
    joblib.dump(clf, model_path)

    predictor = ColdWaveMLPredictor(model_path=model_path)
    res = predictor.predict({"temperature_c": 2.0, "wind_speed_ms": 5.0, "humidity_pct": 75.0})
    assert res["model_source"] == "ML_JOBLIB_MODEL"
    assert res["risk_level"] == "CRITICAL"
    assert res["confidence"] == 1.0


def test_weather_service_caches_and_handles_failure(db_session):
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "OPENWEATHER_API_KEY": "fake-test-key",
            "WEATHER_CACHE_TTL_SECONDS": "600",
        }
    )
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "name": "TestCity",
        "main": {"temp": 2.5, "humidity": 82},
        "wind": {"speed": 6.0},
        "weather": [{"description": "dense fog"}],
        "dt": 1700000000,
    }

    with patch("backend.services.weather_service.requests.get", return_value=mock_resp) as mock_get:
        first = get_weather_risk(28.61, 77.21, settings=cfg, session=db_session)
        assert first["observation"]["data_source"] == "OBSERVED"
        assert mock_get.call_count == 1

        # Second call hits DB cache
        second = get_weather_risk(28.61, 77.21, settings=cfg, session=db_session)
        assert second["observation"]["data_source"] == "CACHED"
        assert mock_get.call_count == 1

    # Failure with no cache raises RuntimeError unless simulated fallback requested
    with patch(
        "backend.services.weather_service.requests.get",
        side_effect=requests.ConnectionError("network down"),
    ):
        with pytest.raises(RuntimeError):
            get_weather_risk(10.0, 70.0, allow_simulated_fallback=False, settings=cfg, session=db_session)

        sim = get_weather_risk(10.0, 70.0, allow_simulated_fallback=True, settings=cfg, session=db_session)
        assert sim["observation"]["data_source"] == "SIMULATED"
        assert "warning" in sim
